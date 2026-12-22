"""Service and application settings tools."""

from __future__ import annotations

import json
import logging
from typing import Any

from research_panel.providers.base import CheckResult
from research_panel.services import settings as settings_service

from research_panel_mcp import calls
from research_panel_mcp import server as server_module
from research_panel_mcp.calls import CALL_LOGGER_NAME
from tests.conftest import audit_entries, call_tool, mcp_client, text_of

API_KEY = "sk-live-very-secret-123"
PROXY_URL = "http://user:pass@proxy.local:8080"
PAGES_PROXY_URL = "http://user:pass@pages.local:8080"
LLM_BASE_URL = "https://llm.example/v1"
COMPETITOR_BLOCKING_PATTERNS = (
    "нужно от 10",
    "для запуска ресерча нужно",
    "открыть инструменты ресерча",
    "минимум 10",
    "ресерч не запустится",
)


class _FakeCheckProvider:
    """Provider stand-in that never touches the network."""

    def __init__(self, result: CheckResult) -> None:
        self._result = result
        self.closed = False

    async def check_connection(self) -> CheckResult:
        return self._result

    async def aclose(self) -> None:
        self.closed = True


class _FakeLlmProvider:
    """LLM stand-in advertising one model."""

    async def list_models(self) -> list[dict[str, str]]:
        return [{"id": "model-1", "name": "Model One"}]

    async def aclose(self) -> None:
        pass


def _patch_check_provider(monkeypatch: Any, result: CheckResult) -> None:
    provider = _FakeCheckProvider(result)
    monkeypatch.setattr(settings_service, "build_check_provider", lambda service, config, **kwargs: provider)


def _forbid_provider(monkeypatch: Any) -> None:
    def factory(service: Any, config: Any) -> Any:
        raise AssertionError("network check must not run")

    monkeypatch.setattr(settings_service, "build_check_provider", factory)


def _patch_llm(monkeypatch: Any) -> None:
    monkeypatch.setattr(settings_service, "LlmProvider", _FakeLlmProvider)
    monkeypatch.setattr(
        settings_service, "build_check_provider", lambda service, config, **kwargs: _FakeLlmProvider()
    )


def _call_records(caplog: Any, tool: str) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == CALL_LOGGER_NAME and f"tool={tool} " in record.getMessage()
    ]


async def test_list_service_settings_returns_four_services_in_order(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        rows = await call_tool(session, "list_service_settings", {})

    assert [row["service"] for row in rows] == ["serpapi", "keysso", "semrush", "llm"]
    assert [row["title"] for row in rows] == ["SerpAPI", "Keys.so", "SemRush", "LLM (OpenCode Go)"]
    for row in rows:
        assert row["has_key"] is False
        assert row["configured"] is False
        assert row["api_key_masked"] is None
        assert row["proxy_url_masked"] is None
        assert row["warning"]
        assert row["base_url"] == row["default_base_url"]
    llm = rows[3]
    assert llm["model"] == llm["default_model"]
    assert llm["default_model"]


async def test_set_api_key_is_masked_and_not_logged(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        row = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "api_key": API_KEY},
        )

    assert row["has_key"] is True
    assert row["configured"] is True
    assert row["api_key_masked"]
    assert API_KEY not in json.dumps(row)
    records = _call_records(caplog, "update_service_settings")
    assert records
    message = records[-1].getMessage()
    assert "service=serpapi" in message
    assert "api_key_set=true" in message
    assert API_KEY not in caplog.text


async def test_clear_api_key(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        await call_tool(session, "update_service_settings", {"service": "serpapi", "api_key": API_KEY})
        row = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "clear_api_key": True},
        )

    assert row["has_key"] is False
    assert row["configured"] is False
    assert row["api_key_masked"] is None


async def test_set_and_clear_proxy(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        with_proxy = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "proxy_url": PROXY_URL},
        )
        without_proxy = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "clear_proxy_url": True},
        )

    assert with_proxy["has_proxy"] is True
    assert with_proxy["proxy_url_masked"]
    assert PROXY_URL not in json.dumps(with_proxy)
    assert without_proxy["has_proxy"] is False
    assert without_proxy["proxy_url_masked"] is None
    assert PROXY_URL not in caplog.text
    proxy_message = _call_records(caplog, "update_service_settings")[0].getMessage()
    assert f"proxy_url_len={len(PROXY_URL)}" in proxy_message


async def test_reset_base_url_and_model(server_url: str, caplog: Any) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        custom = await call_tool(
            session,
            "update_service_settings",
            {"service": "llm", "base_url": LLM_BASE_URL, "model": "custom-model"},
        )
        reset_base = await call_tool(
            session,
            "update_service_settings",
            {"service": "llm", "reset_base_url": True},
        )
        reset_model = await call_tool(
            session,
            "update_service_settings",
            {"service": "llm", "reset_model": True},
        )

    assert custom["base_url"] == LLM_BASE_URL
    assert custom["model"] == "custom-model"
    assert reset_base["base_url"] == custom["default_base_url"]
    assert reset_base["model"] == "custom-model"
    assert reset_model["model"] == custom["default_model"]
    assert LLM_BASE_URL not in caplog.text
    update_messages = [record.getMessage() for record in _call_records(caplog, "update_service_settings")]
    assert any(f"base_url_len={len(LLM_BASE_URL)}" in message for message in update_messages)


async def test_disable_and_enable_service(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        await call_tool(session, "update_service_settings", {"service": "serpapi", "api_key": API_KEY})
        disabled = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "enabled": False},
        )
        enabled = await call_tool(
            session,
            "update_service_settings",
            {"service": "serpapi", "enabled": True},
        )

    assert disabled["enabled"] is False
    assert disabled["configured"] is False
    assert disabled["warning"] == "Сервис выключен"
    assert enabled["enabled"] is True
    assert enabled["configured"] is True


async def test_model_is_rejected_for_non_llm_service(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "update_service_settings",
            {"service": "serpapi", "model": "custom-model"},
        )

    assert result.isError
    text = text_of(result)
    assert "validation_failed:" in text
    assert "только для LLM" in text


async def test_conflicting_value_and_flag_are_rejected(server_url: str) -> None:
    cases = [
        {"service": "serpapi", "api_key": API_KEY, "clear_api_key": True},
        {"service": "llm", "base_url": LLM_BASE_URL, "reset_base_url": True},
        {"service": "llm", "model": "custom-model", "reset_model": True},
        {"service": "serpapi", "proxy_url": PROXY_URL, "clear_proxy_url": True},
    ]
    async with mcp_client(server_url) as session:
        for arguments in cases:
            result = await session.call_tool("update_service_settings", arguments)
            assert result.isError
            text = text_of(result)
            assert "validation_failed:" in text
            assert "нельзя одновременно" in text


async def test_service_connection_without_key_does_not_touch_network(
    server_url: str,
    monkeypatch: Any,
) -> None:
    _forbid_provider(monkeypatch)
    async with mcp_client(server_url) as session:
        check = await call_tool(session, "test_service_connection", {"service": "serpapi"})

    assert check["service"] == "serpapi"
    assert check["status"] == "warning"
    assert check["code"] == "not_configured"
    assert check["message"] == "Ключ не задан"


async def test_service_connection_uses_unsaved_overrides(
    server_url: str,
    monkeypatch: Any,
) -> None:
    _patch_check_provider(monkeypatch, CheckResult(status="ok", message="Соединение установлено"))
    async with mcp_client(server_url) as session:
        check = await call_tool(
            session,
            "test_service_connection",
            {"service": "serpapi", "api_key": "sk-override"},
        )
        settings_row = await call_tool(session, "get_service_settings", {"service": "serpapi"})

    assert check["status"] == "ok"
    assert check["message"] == "Соединение установлено"
    assert settings_row["has_key"] is False


async def test_list_llm_models_without_key(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("list_llm_models", {})

    assert result.isError
    assert "llm_not_configured:" in text_of(result)


async def test_list_llm_models_returns_models(server_url: str, monkeypatch: Any) -> None:
    _patch_llm(monkeypatch)
    async with mcp_client(server_url) as session:
        await call_tool(session, "update_service_settings", {"service": "llm", "api_key": "sk-llm"})
        models = await call_tool(session, "list_llm_models", {})

    assert models == [{"id": "model-1", "name": "Model One"}]


async def test_get_app_settings_defaults(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        app = await call_tool(session, "get_app_settings", {})

    assert app["retention_days"] == 365
    assert app["has_pages_proxy"] is False
    assert app["pages_proxy_url_masked"] is None
    assert app["timezone"] == "Europe/Moscow"
    assert app["monitoring_schedule"] == "00:00"


async def test_update_app_settings_retention_and_pages_proxy(
    server_url: str,
    caplog: Any,
) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    async with mcp_client(server_url) as session:
        updated = await call_tool(session, "update_app_settings", {"retention_days": 100})
        with_proxy = await call_tool(
            session,
            "update_app_settings",
            {"pages_proxy_url": PAGES_PROXY_URL},
        )
        without_proxy = await call_tool(
            session,
            "update_app_settings",
            {"clear_pages_proxy_url": True},
        )

    assert updated["retention_days"] == 100
    assert with_proxy["has_pages_proxy"] is True
    assert with_proxy["pages_proxy_url_masked"]
    assert PAGES_PROXY_URL not in json.dumps(with_proxy)
    assert without_proxy["has_pages_proxy"] is False
    assert without_proxy["pages_proxy_url_masked"] is None
    assert PAGES_PROXY_URL not in caplog.text
    app_messages = [record.getMessage() for record in _call_records(caplog, "update_app_settings")]
    assert any(f"pages_proxy_url_len={len(PAGES_PROXY_URL)}" in message for message in app_messages)


async def test_update_app_settings_rejects_proxy_conflict(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "update_app_settings",
            {"pages_proxy_url": PAGES_PROXY_URL, "clear_pages_proxy_url": True},
        )

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_settings_writes_are_audited(
    server_url: str,
    database: Any,
    monkeypatch: Any,
) -> None:
    _patch_check_provider(monkeypatch, CheckResult(status="ok", message="ok"))
    async with mcp_client(server_url) as session:
        await call_tool(session, "update_service_settings", {"service": "serpapi", "api_key": API_KEY})
        await call_tool(session, "update_app_settings", {"retention_days": 90})
        await call_tool(session, "test_service_connection", {"service": "serpapi"})

    entries = await audit_entries(database)
    actions = [entry["action"] for entry in entries]
    assert actions == ["settings.service.update", "settings.app.update", "settings.service.test"]
    assert all(entry["actor"] == "mcp" for entry in entries)
    assert entries[0]["entity"] == "service_setting"
    assert entries[0]["entity_id"] is not None
    assert entries[1]["entity"] == "app_settings"
    assert entries[1]["entity_id"] is not None
    assert entries[2]["entity"] == "service_setting"


def test_sensitive_settings_arguments_are_not_whitelisted() -> None:
    assert {"api_key", "proxy_url", "pages_proxy_url", "base_url"}.isdisjoint(calls.SAFE_VALUE_ARGUMENTS)
    assert {"service", "retention_days", "enabled"}.issubset(calls.SAFE_VALUE_ARGUMENTS)


async def test_service_connection_docs_match_actual_statuses(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        tools = await session.list_tools()

    description = next(
        tool.description or "" for tool in tools.tools if tool.name == "test_service_connection"
    )
    assert "warning" in description
    assert "not_configured" in description
    assert "статус error" not in description
    for code in (
        "auth_failed",
        "quota_exceeded",
        "unavailable",
        "geo_blocked",
        "invalid_response",
        "forbidden",
    ):
        assert code in description

    instructions = server_module.INSTRUCTIONS
    assert "Меньше 10 валидных конкурентов — ресерч не запустится" not in instructions
    assert "competitors_ready=false" in instructions
    for code in (
        "not_found",
        "validation_failed",
        "limit_exceeded",
        "run_in_progress",
        "snapshot_not_found",
        "sources_not_configured",
        "llm_not_configured",
        "provider_error",
        "confirmation_required",
        "internal",
        "unauthorized",
    ):
        assert code in instructions


async def test_competitor_descriptions_do_not_promise_blocking(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        listing = await session.list_tools()

    texts = [(tool.name, tool.description or "") for tool in listing.tools]
    texts.append(("INSTRUCTIONS", server_module.INSTRUCTIONS))
    for name, text in texts:
        lowered = text.casefold()
        for pattern in COMPETITOR_BLOCKING_PATTERNS:
            assert pattern not in lowered, f"{name}: {pattern}"

    add_description = next(text for name, text in texts if name == "add_competitors")
    assert "конкурент" in add_description.casefold()
    assert "limit_exceeded" in add_description
    assert "competitors_ready" in add_description
    assert "duplicates" in add_description
    assert "invalid" in add_description
    assert "10–30" in add_description or "10-30" in add_description


async def test_semrush_v4_fields_are_masked_saved_and_cleared(
    server_url: str,
    caplog: Any,
) -> None:
    caplog.set_level(logging.INFO, logger=CALL_LOGGER_NAME)
    v4_key = "v4-live-secret-9876"
    async with mcp_client(server_url) as session:
        updated = await call_tool(
            session,
            "update_service_settings",
            {
                "service": "semrush",
                "api_key_v4": v4_key,
                "api_version": "v4",
            },
        )
        fetched = await call_tool(session, "get_service_settings", {"service": "semrush"})
        cleared = await call_tool(
            session,
            "update_service_settings",
            {"service": "semrush", "clear_api_key_v4": True, "api_version": "auto"},
        )
        conflict = await session.call_tool(
            "update_service_settings",
            {"service": "semrush", "api_key_v4": v4_key, "clear_api_key_v4": True},
        )

    assert updated["has_key_v4"] is True
    assert updated["api_key_v4_masked"]
    assert updated["api_version"] == "v4"
    assert updated["configured"] is True
    assert v4_key not in json.dumps(updated)
    assert fetched["has_key_v4"] is True
    assert fetched["api_version"] == "v4"
    assert v4_key not in json.dumps(fetched)
    assert cleared["has_key_v4"] is False
    assert cleared["api_key_v4_masked"] is None
    assert cleared["api_version"] == "auto"
    assert cleared["configured"] is False
    assert conflict.isError
    assert "validation_failed:" in text_of(conflict)
    assert v4_key not in caplog.text
    records = _call_records(caplog, "update_service_settings")
    assert any("api_key_v4_set=true" in record.getMessage() for record in records)
    assert any("api_version=v4" in record.getMessage() for record in records)


async def test_test_service_connection_accepts_v4_overrides(
    server_url: str,
    monkeypatch: Any,
) -> None:
    _patch_check_provider(monkeypatch, CheckResult(status="ok", message="Ключ SemRush v4 принят"))
    v4_key = "v4-override-secret"
    async with mcp_client(server_url) as session:
        check = await call_tool(
            session,
            "test_service_connection",
            {
                "service": "semrush",
                "api_key_v4": v4_key,
                "api_version": "v4",
            },
        )
        row = await call_tool(session, "get_service_settings", {"service": "semrush"})

    assert check["status"] == "ok"
    assert check["message"] == "Ключ SemRush v4 принят"
    assert row["has_key_v4"] is False
    assert v4_key not in json.dumps([check, row])
