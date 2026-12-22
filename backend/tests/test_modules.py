"""Provider module registry: manifests, API, settings and pipeline routing."""

from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import ValidationFailed
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor, RunStatus, ServiceName
from research_panel.modules.manifest import MANIFESTS, Capability
from research_panel.providers.base import CheckResult
from research_panel.providers.cache import MemoryCache
from research_panel.repositories.run import RunRepository
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.services.research import ResearchService
from research_panel.services.service_config import ServiceConfigService
from tests.conftest import add_service_setting
from tests.fakes import FakeCheckProvider
from tests.scenario import prepare_project, provider_set, run_research

MODULE_KEYS = {
    "id",
    "name",
    "description",
    "capabilities",
    "priority",
    "enabled",
    "configured",
    "state",
    "settings",
    "last_check",
    "cooldown_until",
}
SETTING_KEYS = {"key", "label", "type", "value", "masked", "default", "required", "hint", "options"}


def _install_fake_providers(monkeypatch: pytest.MonkeyPatch, providers: Any) -> None:
    monkeypatch.setattr(
        "research_panel.providers.registry.SerpApiProvider",
        lambda *args, **kwargs: providers.serpapi,
    )
    monkeypatch.setattr(
        "research_panel.providers.registry.KeysSoProvider",
        lambda *args, **kwargs: providers.keysso,
    )
    monkeypatch.setattr(
        "research_panel.providers.registry.SemRushProvider",
        lambda *args, **kwargs: providers.semrush,
    )
    monkeypatch.setattr(
        "research_panel.providers.registry.LlmProvider",
        lambda *args, **kwargs: providers.llm,
    )
    monkeypatch.setattr(
        "research_panel.providers.registry.PageMetaProvider",
        lambda *, proxy_url=None: providers.pages,
    )
    monkeypatch.setattr(
        "research_panel.providers.registry.RedisCache",
        lambda url: MemoryCache(),
    )


async def _run_with_configured_factory(
    database: Database,
    settings: Settings,
    project_id: int,
) -> int:
    async with database.session() as session:
        service = ResearchService(session, settings)
        summary = await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)
        await service.execute_run(summary.id)
        return summary.id


async def _snapshot(database: Database, run_id: int) -> tuple[Any, Any]:
    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert run is not None
    assert snapshot is not None
    return run, snapshot


async def test_modules_endpoints_require_token(client: AsyncClient) -> None:
    assert (await client.get("/api/modules")).status_code == 401
    assert (await client.get("/api/modules/serpapi")).status_code == 401
    assert (await client.patch("/api/modules/serpapi", json={})).status_code == 401
    assert (await client.post("/api/modules/serpapi/test")).status_code == 401


async def test_manifests_list_capabilities_and_defaults(auth_client: AsyncClient) -> None:
    assert [manifest.id for manifest in MANIFESTS] == [
        ServiceName.SERPAPI,
        ServiceName.KEYSSO,
        ServiceName.SEMRUSH,
        ServiceName.LLM,
    ]
    assert Capability.SERP in next(item for item in MANIFESTS if item.id is ServiceName.SERPAPI).capabilities
    semrush = next(item for item in MANIFESTS if item.id is ServiceName.SEMRUSH)
    keysso = next(item for item in MANIFESTS if item.id is ServiceName.KEYSSO)
    assert semrush.priority < keysso.priority

    response = await auth_client.get("/api/modules")

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == ["serpapi", "keysso", "semrush", "llm"]
    for item in items:
        assert set(item) == MODULE_KEYS
        assert item["enabled"] is True
        assert item["configured"] is False
        assert item["state"] == "unconfigured"
        assert item["last_check"] is None
        assert item["cooldown_until"] is None
        for setting in item["settings"]:
            assert set(setting) == SETTING_KEYS
    serpapi = items[0]
    assert serpapi["capabilities"] == ["serp", "demand", "related", "questions"]
    assert serpapi["priority"] == 30
    api_key = next(item for item in serpapi["settings"] if item["key"] == "api_key")
    assert api_key["type"] == "secret"
    assert api_key["value"] is None
    assert api_key["masked"] is None
    assert api_key["required"] is True
    base_url = next(item for item in serpapi["settings"] if item["key"] == "base_url")
    assert base_url["value"] == "https://serpapi.com"
    assert base_url["default"] == "https://serpapi.com"
    llm = items[3]
    model = next(item for item in llm["settings"] if item["key"] == "model")
    assert model["value"] == "deepseek-v4.1-flash"
    assert model["default"] == "deepseek-v4.1-flash"


async def test_update_module_masks_secrets_and_audits(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    secret = "secret-key-1234"
    proxy = "http://user:pass@proxy.local:8080"
    response = await auth_client.patch(
        "/api/modules/serpapi",
        json={
            "settings": {
                "api_key": secret,
                "base_url": "https://serpapi.proxy/",
                "proxy_url": proxy,
            }
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is True
    assert body["state"] == "ok"
    assert secret not in response.text
    assert proxy not in response.text
    api_key = next(item for item in body["settings"] if item["key"] == "api_key")
    assert api_key["value"] is None
    assert api_key["masked"] == "sec…1234"
    base_url = next(item for item in body["settings"] if item["key"] == "base_url")
    assert base_url["value"] == "https://serpapi.proxy"
    proxy_setting = next(item for item in body["settings"] if item["key"] == "proxy_url")
    assert proxy_setting["value"] is None
    assert proxy_setting["masked"] == "http://user:***@proxy.local:8080"

    async with database.session() as session:
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SERPAPI)
        audits = (await session.execute(select(AuditLog))).scalars().all()
    assert row is not None
    assert row.api_key_encrypted is not None
    assert row.api_key_encrypted != secret
    assert audits[-1].actor is Actor.UI
    assert audits[-1].action == "settings.service.update"
    assert secret not in json.dumps([entry.payload for entry in audits], ensure_ascii=False)
    assert proxy not in json.dumps([entry.payload for entry in audits], ensure_ascii=False)

    single = await auth_client.get("/api/modules/serpapi")
    assert single.status_code == 200
    assert single.json()["id"] == "serpapi"


async def test_update_module_validates_schema_and_unknown_module(
    auth_client: AsyncClient,
) -> None:
    unknown = await auth_client.get("/api/modules/unknown")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"
    assert (await auth_client.patch("/api/modules/unknown", json={"enabled": False})).status_code == 404
    assert (await auth_client.post("/api/modules/unknown/test")).status_code == 404

    cases: list[dict[str, Any]] = [
        {},
        {"enabled": None},
        {"settings": {"unknown": "value"}},
        {"settings": {"api_key": 123}},
        {"settings": {"api_key": ""}},
        {"settings": {"base_url": "ftp://example.com"}},
        {"settings": {"proxy_url": "ftp://proxy:1080"}},
        {"settings": {"model": "custom"}},
        {"settings": {"api_key": "x" * 513}},
    ]
    for payload in cases:
        response = await auth_client.patch("/api/modules/serpapi", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"


async def test_update_module_toggles_enabled_and_resets_settings(
    auth_client: AsyncClient,
) -> None:
    await auth_client.patch(
        "/api/modules/llm",
        json={"settings": {"api_key": "llm-key-1234", "model": "custom-model"}},
    )
    disabled = await auth_client.patch("/api/modules/llm", json={"enabled": False})
    assert disabled.status_code == 200
    body = disabled.json()
    assert body["enabled"] is False
    assert body["configured"] is False
    assert body["state"] == "paused"

    reset = await auth_client.patch(
        "/api/modules/llm",
        json={"enabled": True, "settings": {"model": None, "api_key": None}},
    )
    assert reset.status_code == 200
    body = reset.json()
    assert body["enabled"] is True
    assert body["configured"] is False
    model = next(item for item in body["settings"] if item["key"] == "model")
    assert model["value"] == "deepseek-v4.1-flash"
    api_key = next(item for item in body["settings"] if item["key"] == "api_key")
    assert api_key["masked"] is None


async def test_test_module_reports_ok_error_and_works_when_disabled(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="Ключ принят"))
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: fake,
    )
    await auth_client.patch(
        "/api/modules/serpapi",
        json={"enabled": False, "settings": {"api_key": "secret-key-1234"}},
    )

    response = await auth_client.post("/api/modules/serpapi/test")

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"status", "message", "latency_ms"}
    assert body["status"] == "ok"
    assert body["message"] == "Ключ принят"
    assert body["latency_ms"] >= 0
    assert "secret-key-1234" not in response.text

    await auth_client.patch("/api/modules/serpapi", json={"enabled": True})
    fake.result = CheckResult(status="error", message="Неверный ключ", code="auth_failed")
    error_response = await auth_client.post("/api/modules/serpapi/test")
    assert error_response.status_code == 200
    assert error_response.json()["status"] == "error"
    assert error_response.json()["message"] == "Неверный ключ"

    module = await auth_client.get("/api/modules/serpapi")
    assert module.status_code == 200
    assert module.json()["state"] == "error"
    assert module.json()["last_check"]["status"] == "error"


async def test_disabled_module_is_not_called_and_marked_disabled(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await prepare_project(database, settings)
    disabled = await auth_client.patch("/api/modules/semrush", json={"enabled": False})
    assert disabled.status_code == 200
    providers, _ = provider_set()
    _install_fake_providers(monkeypatch, providers)

    run_id = await _run_with_configured_factory(database, settings, project_id)
    run, snapshot = await _snapshot(database, run_id)

    assert providers.semrush.calls == 0
    assert providers.semrush.phrases == []
    assert run.status is RunStatus.SUCCESS
    statuses = snapshot.source_statuses
    assert statuses["semrush"]["status"] == "disabled"
    assert statuses["keysso"]["status"] == "success"
    assert statuses["serpapi"]["status"] == "success"
    sources = {row["source"] for row in snapshot.data["demand"]}
    assert "keysso_similar" in sources
    assert "serp_suggest" in sources
    assert "semrush_fullsearch" not in sources


async def test_fake_factory_also_skips_disabled_module(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    await auth_client.patch("/api/modules/semrush", json={"enabled": False})
    providers, _ = provider_set()

    run_id = await run_research(database, settings, project_id, providers)
    _, snapshot = await _snapshot(database, run_id)

    assert providers.semrush.calls == 0
    assert providers.semrush.phrases == []
    assert snapshot.source_statuses["semrush"]["status"] == "disabled"
    assert snapshot.source_statuses["keysso"]["status"] == "success"


async def test_only_keysso_enabled_finishes_run(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await prepare_project(database, settings)
    for module_id in ("serpapi", "semrush", "llm"):
        response = await auth_client.patch(f"/api/modules/{module_id}", json={"enabled": False})
        assert response.status_code == 200
    providers, _ = provider_set()
    _install_fake_providers(monkeypatch, providers)

    run_id = await _run_with_configured_factory(database, settings, project_id)
    run, snapshot = await _snapshot(database, run_id)

    assert run.status is RunStatus.SUCCESS
    assert providers.serpapi.calls == 0
    assert providers.semrush.calls == 0
    assert providers.llm is not None
    assert providers.llm.prompts == []
    statuses = snapshot.source_statuses
    assert statuses["serpapi"]["status"] == "disabled"
    assert statuses["semrush"]["status"] == "disabled"
    assert statuses["llm"]["status"] == "disabled"
    assert statuses["keysso"]["status"] == "success"


async def test_no_enabled_modules_returns_clear_error(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    for module_id in ("serpapi", "keysso", "semrush"):
        response = await auth_client.patch(f"/api/modules/{module_id}", json={"enabled": False})
        assert response.status_code == 200

    async with database.session() as session:
        service = ResearchService(session, settings)
        with pytest.raises(ValidationFailed) as error:
            await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)

    assert error.value.code == "sources_not_configured"
    assert "Настройках" in error.value.message


async def test_module_defaults_come_from_manifests(
    database: Database,
    settings: Settings,
) -> None:
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.LLM)
    assert config.base_url == "https://opencode.ai/inference/go/openai/v1"
    assert config.model == "deepseek-v4.1-flash"

    async with database.session() as session:
        await add_service_setting(session, settings, ServiceName.SERPAPI, "key-1234")
    async with database.session() as session:
        configs = await ServiceConfigService(session, settings).all()
    assert configs[ServiceName.SERPAPI].base_url == "https://serpapi.com"
    assert configs[ServiceName.KEYSSO].base_url == "https://api.keys.so"
    assert configs[ServiceName.SEMRUSH].base_url == "https://api.semrush.com"


async def test_real_factory_skips_disabled_module(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await prepare_project(database, settings)
    await auth_client.patch("/api/modules/serpapi", json={"enabled": False})
    providers, _ = provider_set()
    _install_fake_providers(monkeypatch, providers)

    run_id = await _run_with_configured_factory(database, settings, project_id)
    _, snapshot = await _snapshot(database, run_id)

    assert providers.serpapi.calls == 0
    assert snapshot.source_statuses["serpapi"]["status"] == "disabled"
    assert snapshot.source_statuses["keysso"]["status"] == "success"
    assert snapshot.source_statuses["semrush"]["status"] == "success"


async def test_semrush_v4_module_settings_are_masked_and_cleared(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    secret = "v4-secret-1234"
    response = await auth_client.patch(
        "/api/modules/semrush",
        json={"settings": {"api_key_v4": secret, "api_version": "v4"}},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is True
    assert body["state"] == "ok"
    assert "insights" in body["capabilities"]
    assert secret not in response.text
    key_v4 = next(item for item in body["settings"] if item["key"] == "api_key_v4")
    assert key_v4["value"] is None
    assert key_v4["masked"] == "v4-…1234"
    assert key_v4["required"] is False
    version = next(item for item in body["settings"] if item["key"] == "api_version")
    assert version["value"] == "v4"
    assert version["options"] == ["auto", "v4", "v3"]
    assert version["default"] == "auto"
    async with database.session() as session:
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SEMRUSH)
        audits = (await session.execute(select(AuditLog))).scalars().all()
    assert row is not None
    assert row.extra.get("api_key_v4_encrypted") is not None
    assert row.extra.get("api_key_v4_encrypted") != secret
    assert row.extra.get("api_version") == "v4"
    assert secret not in json.dumps([entry.payload for entry in audits], ensure_ascii=False)
    assert audits[-1].action == "settings.service.update"

    invalid = await auth_client.patch(
        "/api/modules/semrush",
        json={"settings": {"api_version": "v5"}},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_failed"

    cleared = await auth_client.patch(
        "/api/modules/semrush",
        json={"settings": {"api_key_v4": None, "api_version": None}},
    )
    assert cleared.status_code == 200, cleared.text
    body = cleared.json()
    assert body["configured"] is False
    assert body["state"] == "unconfigured"
    key_v4 = next(item for item in body["settings"] if item["key"] == "api_key_v4")
    assert key_v4["masked"] is None
    version = next(item for item in body["settings"] if item["key"] == "api_version")
    assert version["value"] == "auto"


async def test_semrush_v3_key_with_explicit_v4_is_unconfigured(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.patch(
        "/api/modules/semrush",
        json={"settings": {"api_key": "v3-key-1234", "api_version": "v4"}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is False
    assert body["state"] == "unconfigured"

    auto = await auth_client.patch(
        "/api/modules/semrush",
        json={"settings": {"api_version": "auto"}},
    )
    assert auto.status_code == 200
    assert auto.json()["configured"] is True
