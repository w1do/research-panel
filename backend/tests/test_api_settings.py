"""Settings API endpoints."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import ServiceName
from research_panel.providers.base import CheckResult
from research_panel.providers.llm import LlmProvider
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.services.settings import WARNING_UNREADABLE
from tests.fakes import FakeCheckProvider
from tests.provider_utils import json_response, mock_client


async def test_settings_endpoints_require_token(client: AsyncClient) -> None:
    for method, path in (
        ("get", "/api/settings/services"),
        ("get", "/api/settings/services/serpapi"),
        ("get", "/api/settings/services/llm/models"),
        ("get", "/api/settings/app"),
    ):
        response = await getattr(client, method)(path)
        assert response.status_code == 401, path
    assert (await client.patch("/api/settings/services/serpapi", json={})).status_code == 401
    assert (await client.patch("/api/settings/app", json={})).status_code == 401
    assert (await client.post("/api/settings/services/serpapi/test", json={})).status_code == 401


async def test_list_services_contract(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/settings/services")

    assert response.status_code == 200
    body = response.json()
    assert [item["service"] for item in body] == ["serpapi", "keysso", "semrush", "llm"]
    assert set(body[0]) == {
        "service",
        "title",
        "enabled",
        "configured",
        "has_key",
        "has_key_v4",
        "api_key_masked",
        "api_key_v4_masked",
        "api_version",
        "base_url",
        "default_base_url",
        "model",
        "default_model",
        "has_proxy",
        "proxy_url_masked",
        "warning",
        "last_check",
        "updated_at",
    }
    assert body[0]["title"] == "SerpAPI"
    assert body[0]["configured"] is False
    assert body[0]["warning"]
    assert body[3]["model"] == "deepseek-v4.1-flash"
    assert body[3]["default_model"] == "deepseek-v4.1-flash"


async def test_unknown_service_returns_422(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/settings/services/unknown")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_update_service_masks_key(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    secret = "secret-key-1234"
    response = await auth_client.patch(
        "/api/settings/services/serpapi",
        json={"api_key": secret},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["has_key"] is True
    assert body["configured"] is True
    assert body["api_key_masked"] == "sec…1234"
    assert secret not in response.text
    async with database.session() as session:
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SERPAPI)
        audit = (await session.execute(select(AuditLog))).scalars().all()
    assert row is not None
    assert row.api_key_encrypted is not None
    assert row.api_key_encrypted != secret
    assert secret not in json.dumps([entry.payload for entry in audit], ensure_ascii=False)


async def test_update_service_semrush_v4_key_and_version(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    secret = "v4-key-1234"
    response = await auth_client.patch(
        "/api/settings/services/semrush",
        json={"api_key_v4": secret, "api_version": "v4"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is True
    assert body["has_key"] is False
    assert body["has_key_v4"] is True
    assert body["api_key_v4_masked"] == "v4-…1234"
    assert body["api_version"] == "v4"
    assert secret not in response.text
    async with database.session() as session:
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SEMRUSH)
    assert row is not None
    assert row.extra.get("api_key_v4_encrypted") is not None
    assert row.extra.get("api_key_v4_encrypted") != secret
    assert row.extra.get("api_version") == "v4"

    cleared = await auth_client.patch(
        "/api/settings/services/semrush",
        json={"api_key_v4": None, "api_version": None},
    )
    assert cleared.status_code == 200
    body = cleared.json()
    assert body["configured"] is False
    assert body["has_key_v4"] is False
    assert body["api_key_v4_masked"] is None
    assert body["api_version"] == "auto"

    invalid = await auth_client.patch(
        "/api/settings/services/semrush",
        json={"api_version": "v5"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_failed"

    wrong_service = await auth_client.patch(
        "/api/settings/services/serpapi",
        json={"api_key_v4": "v4-key-1234"},
    )
    assert wrong_service.status_code == 422
    assert wrong_service.json()["error"]["code"] == "validation_failed"


async def test_update_validation_errors(auth_client: AsyncClient) -> None:
    cases = [
        {"api_key": "value-1234", "clear_api_key": True},
        {"api_key": "value-1234", "model": "custom"},
        {"base_url": "ftp://example.com"},
        {"base_url": "https://example.com/" + "x" * 500},
        {"proxy_url": "ftp://proxy:1080"},
        {"enabled": None},
        {"unknown": 1},
    ]
    for payload in cases:
        response = await auth_client.patch("/api/settings/services/serpapi", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"


async def test_update_llm_model(auth_client: AsyncClient) -> None:
    response = await auth_client.patch(
        "/api/settings/services/llm",
        json={"api_key": "llm-key-1234", "model": "custom-model", "base_url": "https://llm.test/v1/"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "custom-model"
    assert body["base_url"] == "https://llm.test/v1"


async def test_test_service_without_key(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/api/settings/services/semrush/test")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "warning"
    assert body["code"] == "not_configured"
    assert set(body) == {"service", "status", "code", "message", "checked_at", "latency_ms"}


async def test_test_service_uses_fake_provider(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="Ключ принят"))
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: fake,
    )
    await auth_client.patch("/api/settings/services/serpapi", json={"api_key": "secret-key-1234"})

    response = await auth_client.post("/api/settings/services/serpapi/test", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["code"] is None
    assert body["message"] == "Ключ принят"
    assert "secret-key-1234" not in response.text


async def test_llm_models_requires_key(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/settings/services/llm/models")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "llm_not_configured"


async def test_llm_models_list(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {
        "object": "list",
        "data": [
            {"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"},
            {"id": "other-model", "name": "Other"},
        ],
    }
    client = mock_client(lambda request: json_response(payload))
    provider = LlmProvider("llm-key-1234", base_url="https://llm.test/v1", client=client)
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: provider,
    )
    await auth_client.patch(
        "/api/settings/services/llm",
        json={"api_key": "llm-key-1234", "base_url": "https://llm.test/v1"},
    )

    response = await auth_client.get("/api/settings/services/llm/models")

    assert response.status_code == 200
    assert response.json() == [
        {"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"},
        {"id": "other-model", "name": "Other"},
    ]


async def test_app_settings_contract(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/settings/app")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "retention_days",
        "has_pages_proxy",
        "pages_proxy_url_masked",
        "timezone",
        "monitoring_schedule",
        "competitor_exclude_domains",
        "competitor_autoadd_threshold",
        "competitor_serp_keywords",
        "competitor_min_sources",
        "competitor_portal_pagesinindex",
        "competitor_portal_vis",
        "provider_spend_limits",
        "provider_spend_rates",
        "provider_spend_warn_percent",
        "updated_at",
    }
    assert body["retention_days"] == 365
    assert body["provider_spend_limits"]["serpapi"] == 5000
    assert body["provider_spend_warn_percent"] == 80
    assert body["provider_spend_rates"]["serpapi"]["search"] == 1.0
    assert body["timezone"] == "Europe/Moscow"
    assert body["monitoring_schedule"] == "00:00"


async def test_app_settings_update(auth_client: AsyncClient) -> None:
    response = await auth_client.patch(
        "/api/settings/app",
        json={"retention_days": 30, "pages_proxy_url": "http://user:secret@proxy:3128"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["retention_days"] == 30
    assert body["has_pages_proxy"] is True
    assert body["pages_proxy_url_masked"] == "http://user:***@proxy:3128"
    assert "secret" not in response.text

    cleared = await auth_client.patch("/api/settings/app", json={"pages_proxy_url": None})
    assert cleared.status_code == 200
    assert cleared.json()["has_pages_proxy"] is False


async def test_app_settings_bounds(auth_client: AsyncClient) -> None:
    for payload in (
        {"retention_days": 0},
        {"retention_days": 3651},
        {"retention_days": None},
        {"pages_proxy_url": "ftp://proxy:3128"},
    ):
        response = await auth_client.patch("/api/settings/app", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"


def test_retention_days_schema_examples() -> None:
    from research_panel.schemas.settings import AppSettingsRead, AppSettingsUpdate

    read_schema = AppSettingsRead.model_json_schema()["properties"]["retention_days"]
    update_schema = AppSettingsUpdate.model_json_schema()["properties"]["retention_days"]

    assert read_schema["examples"] == [365]
    assert update_schema["examples"] == [365]
    assert "365" in read_schema["description"]
    assert "1 до 3650" in read_schema["description"]
    assert "365" in update_schema["description"]
    assert "1 до 3650" in update_schema["description"]


async def test_warning_example_matches_runtime_constant(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()["components"]["schemas"]["ServiceSettingRead"]["properties"]["warning"]
    assert schema["examples"] == [WARNING_UNREADABLE]


async def test_llm_models_work_for_disabled_service_with_key(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {"data": [{"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"}]}
    client = mock_client(lambda request: json_response(payload))
    provider = LlmProvider("llm-key-1234", base_url="https://llm.test/v1", client=client)
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: provider,
    )
    await auth_client.patch(
        "/api/settings/services/llm",
        json={"api_key": "llm-key-1234", "base_url": "https://llm.test/v1", "enabled": False},
    )

    response = await auth_client.get("/api/settings/services/llm/models")

    assert response.status_code == 200
    assert response.json() == [{"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"}]


async def test_app_settings_competitor_discovery_contract(auth_client: AsyncClient) -> None:
    initial = await auth_client.get("/api/settings/app")
    body = initial.json()
    assert body["competitor_autoadd_threshold"] == 0.5
    assert body["competitor_serp_keywords"] == 20
    assert body["competitor_min_sources"] == 2
    assert "vk.com" in body["competitor_exclude_domains"]

    updated = await auth_client.patch(
        "/api/settings/app",
        json={
            "competitor_exclude_domains": ["https://vk.com", "youtube.com", "vk.com"],
            "competitor_autoadd_threshold": 0.7,
            "competitor_serp_keywords": 10,
            "competitor_min_sources": 3,
            "competitor_portal_pagesinindex": 50000,
            "competitor_portal_vis": 10000,
        },
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["competitor_exclude_domains"] == ["vk.com", "youtube.com"]
    assert body["competitor_autoadd_threshold"] == 0.7
    assert body["competitor_serp_keywords"] == 10
    assert body["competitor_min_sources"] == 3
    assert body["competitor_portal_pagesinindex"] == 50000
    assert body["competitor_portal_vis"] == 10000

    invalid = await auth_client.patch("/api/settings/app", json={"competitor_autoadd_threshold": 1.5})
    assert invalid.status_code == 422


async def test_app_settings_spend_fields(auth_client: AsyncClient) -> None:
    updated = await auth_client.patch(
        "/api/settings/app",
        json={
            "provider_spend_limits": {"serpapi": 100, "keysso": 50},
            "provider_spend_rates": {"serpapi": {"search": 2.5}},
            "provider_spend_warn_percent": 75,
        },
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["provider_spend_limits"] == {"serpapi": 100, "keysso": 50}
    assert body["provider_spend_rates"]["serpapi"]["search"] == 2.5
    assert body["provider_spend_warn_percent"] == 75

    invalid = await auth_client.patch("/api/settings/app", json={"provider_spend_warn_percent": 100})
    assert invalid.status_code == 422
