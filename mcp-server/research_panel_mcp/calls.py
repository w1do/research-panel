"""Call logging for every tool registered on the MCP server.

The wrapper is applied in :class:`LoggedFastMCP`, so any tool added by any
module is logged automatically. Only argument names, sizes and whitelisted
identifiers are written to the log; values of queries, URL lists and secrets
never appear in it.
"""

from __future__ import annotations

import functools
import inspect
import logging
import os
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import AnyFunction
from research_panel.core.exceptions import DomainError
from research_panel.core.logging import RedactionFilter, configure_logging
from research_panel.providers.redaction import is_sensitive

DEFAULT_LOG_LEVEL = "INFO"
INTERNAL_CODE = "internal"
INTERNAL_MESSAGE = "Внутренняя ошибка, call_id={call_id}"
CALL_LOGGER_NAME = "research_panel_mcp.calls"
SAFE_VALUE_ARGUMENTS = frozenset(
    {
        "project_id",
        "run_id",
        "query_id",
        "competitor_id",
        "kind",
        "limit",
        "days",
        "limit_domains",
        "enabled",
        "force_refresh",
        "service",
        "module_id",
        "retention_days",
        "clear_api_key",
        "clear_api_key_v4",
        "api_version",
        "reset_base_url",
        "reset_model",
        "clear_proxy_url",
        "clear_pages_proxy_url",
        "priority",
        "gap_type",
        "intent",
        "min_priority",
        "page_type",
        "min_volume",
        "brief_id",
        "format",
        "wait",
        "timeout_seconds",
        "discovery_id",
        "competitor_autoadd_threshold",
        "competitor_serp_keywords",
        "competitor_min_sources",
        "competitor_portal_pagesinindex",
        "competitor_portal_vis",
        "offset",
        "refresh",
        "dry_run",
        "months",
        "change",
    }
)
CALL_ID_LENGTH = 8

CALL_LOGGER = logging.getLogger(CALL_LOGGER_NAME)
# Defence in depth: the backend filter masks credentials even if one slips in.
CALL_LOGGER.addFilter(RedactionFilter())


def configure_call_logging() -> None:
    """Configure JSON logging with the backend formatter at the ``LOG_LEVEL`` level."""
    configure_logging(os.environ.get("LOG_LEVEL", DEFAULT_LOG_LEVEL))


def log_tool_call[**P, R](handler: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Wrap a tool handler with one log line per call."""
    signature = inspect.signature(handler)
    tool_name = handler.__name__

    @functools.wraps(handler)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        call_id = uuid.uuid4().hex[:CALL_ID_LENGTH]
        started = time.monotonic()
        arguments = _arguments_of(signature, args, kwargs)
        try:
            result = await handler(*args, **kwargs)
        except ToolError as error:
            _log_call(
                tool_name,
                call_id,
                started,
                outcome="error",
                error_code=_tool_error_code(str(error)),
                arguments=arguments,
            )
            raise
        except DomainError as error:
            _log_call(
                tool_name,
                call_id,
                started,
                outcome="error",
                error_code=error.code,
                arguments=arguments,
            )
            raise
        except Exception:
            _log_call(
                tool_name,
                call_id,
                started,
                outcome="error",
                error_code=INTERNAL_CODE,
                arguments=arguments,
                exc_info=True,
            )
            raise ToolError(f"internal: {INTERNAL_MESSAGE.format(call_id=call_id)}") from None
        _log_call(tool_name, call_id, started, outcome="ok", error_code=None, arguments=arguments)
        return result

    return wrapper


class LoggedFastMCP(FastMCP):
    """FastMCP that registers every tool with call logging."""

    def tool(self, *args: Any, **kwargs: Any) -> Callable[[AnyFunction], AnyFunction]:
        register = super().tool(*args, **kwargs)

        def decorator(handler: AnyFunction) -> AnyFunction:
            return register(log_tool_call(handler))

        return decorator


def _log_call(
    tool: str,
    call_id: str,
    started: float,
    *,
    outcome: str,
    error_code: str | None,
    arguments: Mapping[str, Any],
    exc_info: bool = False,
) -> None:
    fields: dict[str, str] = {
        "tool": tool,
        "call_id": call_id,
        "duration_ms": str(_elapsed_ms(started)),
        "outcome": outcome,
    }
    if error_code is not None:
        fields["error_code"] = error_code
    fields.update(_argument_fields(arguments))
    fields["arg_keys"] = ",".join(sorted(arguments))
    message = " ".join(f"{name}={value}" for name, value in fields.items())
    if exc_info:
        CALL_LOGGER.error(message, exc_info=True)
        return
    level = logging.INFO if outcome == "ok" else logging.WARNING
    CALL_LOGGER.log(level, message)


def _arguments_of(
    signature: inspect.Signature,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> Mapping[str, Any]:
    try:
        return signature.bind_partial(*args, **kwargs).arguments
    except TypeError:  # pragma: no cover - the SDK validates arguments before the call
        return kwargs


def _argument_fields(arguments: Mapping[str, Any]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for name, value in arguments.items():
        if name in SAFE_VALUE_ARGUMENTS and _is_scalar(value):
            fields[name] = "null" if value is None else str(value)
        elif is_sensitive(name):
            fields[f"{name}_set"] = "true" if _has_value(value) else "false"
        elif isinstance(value, str | bytes | list | tuple | set | dict):
            fields[f"{name}_len"] = str(len(value))
        else:
            fields[f"{name}_set"] = "true" if value is not None else "false"
    return fields


def _has_value(value: Any) -> bool:
    return value not in (None, "", b"", [], {}, ())


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, int | float | str | bool)


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _tool_error_code(message: str) -> str:
    head, separator, _ = message.partition(":")
    if separator and head and head.islower() and head.replace("_", "").isalnum():
        return head
    return INTERNAL_CODE
