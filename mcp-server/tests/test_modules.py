"""Provider module tools."""

from __future__ import annotations

import json
from typing import Any

from research_panel.providers.base import CheckResult
from research_panel.services import settings as settings_service

from research_panel_mcp.calls import SAFE_VALUE_ARGUMENTS
from tests.conftest import audit_entries, call_tool, mcp_client, text_of

API_KEY = "sk-live-module-secret-123"
PROXY_URL = "http://user:pass@proxy.local:8080"


class _FakeCheckProvider:
    def __init__(self, result: CheckResult) -> None:
        self.result = result
        self.closed = False

    async def check_connection(self) -> CheckResult:
        return self.result

    async def aclose(self) -> None:
        self.closed = True


def _patch_check_provider(monkeypatch: Any, provider: _FakeCheckProvider) -> None:
    monkeypatch.setattr(settings_service, "build_check_provider", lambda *args, **kwargs: provider)


async def test_list_modules_contract(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        payload = await call_tool(session, "list_modules", {})

    items = payload["items"]
    assert [item["id"] for item in items] == ["serpapi", "keysso", "semrush", "llm"]
    for item in items:
        assert item["enabled"] is True
        assert item["configured"] is False
        assert item["state"] == "unconfigured"
        assert item["capabilities"]
        assert isinstance(item["priority"], int)
        api_key = next(setting for setting in item["settings"] if setting["key"] == "api_key")
        assert api_key["type"] == "secret"
        assert api_key["value"] is None
        assert api_key["masked"] is None
    llm_model = next(setting for setting in items[3]["settings"] if setting["key"] == "model")
    assert llm_model["default"] == "deepseek-v4.1-flash"


async def test_update_and_get_module_mask_secret_and_audit(
    server_url: str,
    database: Any,
) -> None:
    async with mcp_client(server_url) as session:
        updated = await call_tool(
            session,
            "update_module",
            {
                "module_id": "serpapi",
                "enabled": False,
                "settings": {
                    "api_key": API_KEY,
                    "base_url": "https://serpapi.proxy/",
                    "proxy_url": PROXY_URL,
                },
            },
        )
        fetched = await call_tool(session, "get_module", {"id": "serpapi"})

    assert updated["enabled"] is False
    assert updated["configured"] is False
    assert updated["state"] == "paused"
    assert API_KEY not in json.dumps(updated)
    assert PROXY_URL not in json.dumps(updated)
    assert fetched["id"] == "serpapi"
    assert fetched["settings"] == updated["settings"]
    api_key = next(setting for setting in updated["settings"] if setting["key"] == "api_key")
    assert api_key["value"] is None
    assert api_key["masked"] == "sk-…-123"
    proxy = next(setting for setting in updated["settings"] if setting["key"] == "proxy_url")
    assert proxy["masked"] == "http://user:***@proxy.local:8080"

    entries = await audit_entries(database)
    assert entries[-1]["actor"] == "mcp"
    assert entries[-1]["action"] == "settings.service.update"
    assert entries[-1]["entity"] == "service_setting"
    assert API_KEY not in json.dumps(entries)
    assert PROXY_URL not in json.dumps(entries)


async def test_test_module_ok_error_and_disabled(
    server_url: str,
    monkeypatch: Any,
) -> None:
    provider = _FakeCheckProvider(CheckResult(status="ok", message="Ключ принят"))
    _patch_check_provider(monkeypatch, provider)
    async with mcp_client(server_url) as session:
        await call_tool(
            session,
            "update_module",
            {"module_id": "serpapi", "enabled": False, "settings": {"api_key": API_KEY}},
        )
        ok = await call_tool(session, "test_module", {"module_id": "serpapi"})
        provider.result = CheckResult(status="error", message="Неверный ключ", code="auth_failed")
        failed = await call_tool(session, "test_module", {"id": "serpapi"})

    assert set(ok) == {"status", "message", "latency_ms"}
    assert ok["status"] == "ok"
    assert ok["message"] == "Ключ принят"
    assert ok["latency_ms"] >= 0
    assert failed["status"] == "error"
    assert failed["message"] == "Неверный ключ"
    assert API_KEY not in json.dumps([ok, failed])


async def test_module_errors_and_validation(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        missing = await session.call_tool("get_module", {"module_id": "unknown"})
        invalid_type = await session.call_tool(
            "update_module",
            {"module_id": "serpapi", "settings": {"api_key": 123}},
        )
        unknown_setting = await session.call_tool(
            "update_module",
            {"module_id": "serpapi", "settings": {"model": "custom"}},
        )
        no_fields = await session.call_tool("update_module", {"module_id": "serpapi"})
        no_id = await session.call_tool("test_module", {})

    assert missing.isError
    assert "not_found:" in text_of(missing)
    for result in (invalid_type, unknown_setting, no_fields, no_id):
        assert result.isError
        assert "validation_failed:" in text_of(result)


def test_module_arguments_do_not_mark_secrets_whitelisted() -> None:
    assert "module_id" in SAFE_VALUE_ARGUMENTS
    assert "enabled" in SAFE_VALUE_ARGUMENTS


async def test_semrush_module_exposes_v4_settings_and_masks_key(server_url: str) -> None:
    v4_key = "v4-module-secret-123"
    async with mcp_client(server_url) as session:
        listing = await call_tool(session, "list_modules", {})
        updated = await call_tool(
            session,
            "update_module",
            {
                "module_id": "semrush",
                "settings": {"api_key_v4": v4_key, "api_version": "v4"},
            },
        )
        fetched = await call_tool(session, "get_module", {"id": "semrush"})

    semrush = next(item for item in listing["items"] if item["id"] == "semrush")
    keys = {setting["key"]: setting for setting in semrush["settings"]}
    assert keys["api_key_v4"]["type"] == "secret"
    assert keys["api_key_v4"]["value"] is None
    assert keys["api_version"]["type"] == "select"
    assert keys["api_version"]["default"] == "auto"
    assert keys["api_version"]["options"] == ["auto", "v4", "v3"]

    updated_keys = {setting["key"]: setting for setting in updated["settings"]}
    assert updated["configured"] is True
    assert updated_keys["api_key_v4"]["value"] is None
    assert updated_keys["api_key_v4"]["masked"]
    assert updated_keys["api_version"]["value"] == "v4"
    assert v4_key not in json.dumps(updated)
    assert fetched["settings"] == updated["settings"]
