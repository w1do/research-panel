"""Call log lines: fields, error paths and redaction."""

from __future__ import annotations

import logging
import re
from typing import Any

from starlette.applications import Starlette

from research_panel_mcp import calls
from research_panel_mcp.calls import CALL_LOGGER_NAME, LoggedFastMCP, log_tool_call
from tests.conftest import call_tool, mcp_client, serve, text_of

CALL_ID_RE = re.compile(r"call_id=[0-9a-f]{8}\b")


def _records(caplog: Any, tool: str) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == CALL_LOGGER_NAME and f"tool={tool} " in record.getMessage()
    ]


def _broken_app() -> Starlette:
    mcp = LoggedFastMCP(name="broken", stateless_http=True)

    @mcp.tool()
    async def explode(project_id: int) -> dict[str, Any]:
        """Always fails with an unexpected exception."""
        raise RuntimeError("boom")

    return mcp.streamable_http_app()


async def test_success_call_is_logged(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {"name": "Лог", "queries": ["секретный запрос"]},
        )
        await call_tool(session, "get_project", {"project_id": project["id"]})

    create_records = _records(caplog, "create_project")
    assert len(create_records) == 1
    record = create_records[0]
    message = record.getMessage()
    assert record.levelno == logging.INFO
    assert record.exc_info is None
    assert "outcome=ok" in message
    assert CALL_ID_RE.search(message)
    assert re.search(r"duration_ms=\d+", message)
    assert "queries_len=1" in message
    assert "секретный запрос" not in message
    keys = message.split("arg_keys=", 1)[1]
    assert "queries" in keys
    assert "name" in keys

    project_records = _records(caplog, "get_project")
    assert project_records
    assert f"project_id={project['id']}" in project_records[0].getMessage()


async def test_monitoring_scalars_are_logged_by_value(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.WARNING, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        await session.call_tool(
            "get_monitoring_series",
            {"project_id": 999_999, "days": 7, "limit_domains": 5, "kind": "monitoring"},
        )
        await session.call_tool("set_monitoring", {"project_id": 999_999, "enabled": True})

    series = _records(caplog, "get_monitoring_series")[-1].getMessage()
    assert "project_id=999999" in series
    assert "days=7" in series
    assert "limit_domains=5" in series
    assert "kind=monitoring" in series
    assert "outcome=error" in series
    assert "error_code=not_found" in series

    monitoring = _records(caplog, "set_monitoring")[-1].getMessage()
    assert "enabled=True" in monitoring


async def test_domain_error_is_logged_as_warning(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.WARNING, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_project", {"project_id": 999_999})

    assert result.isError
    records = _records(caplog, "get_project")
    assert len(records) == 1
    record = records[0]
    message = record.getMessage()
    assert record.levelno == logging.WARNING
    assert record.exc_info is None
    assert "outcome=error" in message
    assert "error_code=not_found" in message
    assert "project_id=999999" in message
    assert CALL_ID_RE.search(message)
    assert "Проект не найден" not in message


async def test_unexpected_error_returns_internal_error(caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    with serve(_broken_app()) as url:
        async with mcp_client(url) as session:
            result = await session.call_tool("explode", {"project_id": 1})

    assert result.isError
    text = text_of(result)
    assert "internal: Внутренняя ошибка, call_id=" in text
    assert "boom" not in text

    records = _records(caplog, "explode")
    assert len(records) == 1
    record = records[0]
    assert record.levelno == logging.ERROR
    assert record.exc_info is not None
    message = record.getMessage()
    assert "outcome=error" in message
    assert "error_code=internal" in message
    logged_call_id = CALL_ID_RE.search(message)
    assert logged_call_id is not None
    assert logged_call_id.group(0).split("=", 1)[1] in text


async def test_secret_and_text_arguments_are_not_logged(caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)

    async def handler(
        project_id: int,
        api_key: str,
        query: str,
        urls: list[str],
    ) -> dict[str, Any]:
        return {"ok": True}

    wrapped = log_tool_call(handler)
    await wrapped(
        project_id=7,
        api_key="sk-live-supersecret",
        query="секретный запрос",
        urls=["https://secret.example"],
    )

    records = _records(caplog, "handler")
    assert len(records) == 1
    message = records[0].getMessage()
    assert "sk-live-supersecret" not in message
    assert "секретный запрос" not in message
    assert "secret.example" not in message
    assert "api_key_set=true" in message
    assert f"query_len={len('секретный запрос')}" in message
    assert "urls_len=1" in message
    assert "project_id=7" in message


def test_call_logger_redacts_credentials(caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)

    calls.CALL_LOGGER.info("password=hunter2 token=supersecretvalue")

    assert "hunter2" not in caplog.text
    assert "supersecretvalue" not in caplog.text


def test_logging_level_comes_from_env(monkeypatch: Any) -> None:
    captured: dict[str, str] = {}
    monkeypatch.setattr(calls, "configure_logging", lambda level: captured.setdefault("level", level))
    monkeypatch.setenv("LOG_LEVEL", "debug")

    calls.configure_call_logging()

    assert captured["level"] == "debug"


def test_logging_level_defaults_to_info(monkeypatch: Any) -> None:
    captured: dict[str, str] = {}
    monkeypatch.setattr(calls, "configure_logging", lambda level: captured.setdefault("level", level))
    monkeypatch.delenv("LOG_LEVEL", raising=False)

    calls.configure_call_logging()

    assert captured["level"] == "INFO"
