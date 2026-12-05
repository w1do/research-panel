"""Shared helpers for MCP tool modules."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager

from mcp.server.fastmcp.exceptions import ToolError
from research_panel.core.exceptions import DomainError
from research_panel.schemas.run import RunDetail, RunSummary


def tool_error(error: DomainError) -> ToolError:
    """Render a domain failure as a tool error carrying its code and message."""
    message = f"{error.code}: {error.message}"
    if error.details:
        details = json.dumps(error.details, ensure_ascii=False, default=str)
        message = f"{message} | details: {details}"
    return ToolError(message)


def validation_error(message: str) -> ToolError:
    """Render an input check failure with the standard code prefix."""
    return ToolError(f"validation_failed: {message}")


def run_summary(detail: RunDetail) -> RunSummary:
    """Drop the heavy snapshot sections from a run detail."""
    return RunSummary.model_validate(detail.model_dump(include=set(RunSummary.model_fields)))


@contextmanager
def domain_errors() -> Iterator[None]:
    """Convert a :class:`DomainError` raised inside the block into a :class:`ToolError`."""
    try:
        yield
    except DomainError as error:
        raise tool_error(error) from error
