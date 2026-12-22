"""SettingsService: CRUD, checks, last_check, audit and app settings."""

from __future__ import annotations

import json

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import UpstreamError, ValidationFailed
from research_panel.core.security import SecretCipher, mask_secret
from research_panel.models.app_settings import AppSettings
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor, ServiceName
from research_panel.models.service_setting import ServiceSetting
from research_panel.providers.base import CheckResult
from research_panel.providers.llm import LlmProvider
from research_panel.providers.registry import ConfiguredProviderFactory
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.schemas.settings import (
    AppSettingsUpdate,
    ServiceCheckRequest,
    ServiceSettingUpdate,
)
from research_panel.services.service_config import ServiceConfig, ServiceConfigService
from research_panel.services.settings import (
    WARNING_DISABLED,
    WARNING_NO_KEY,
    WARNING_UNREADABLE,
    SettingsService,
)
from tests.fakes import FakeCheckProvider
from tests.provider_utils import json_response, mock_client


def cipher(settings: Settings) -> SecretCipher:
    return SecretCipher(settings.secret_key.get_secret_value())


def secret(value: str) -> SecretStr:
    """Wrap a plaintext test value into the schema secret type."""
    return SecretStr(value)


def install_fake(
    monkeypatch: pytest.MonkeyPatch,
    fake: FakeCheckProvider,
) -> list[tuple[ServiceName, object]]:
    captured: list[tuple[ServiceName, object]] = []

    def factory(service: ServiceName, config: object, **kwargs: object) -> FakeCheckProvider:
        captured.append((service, config))
        return fake

    monkeypatch.setattr("research_panel.services.settings.build_check_provider", factory)
    return captured


async def test_default_services_are_listed(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        services = await SettingsService(session, settings).list_services()

    assert [item.service for item in services] == list(ServiceName)
    assert [item.title for item in services] == ["SerpAPI", "Keys.so", "SemRush", "LLM (OpenCode Go)"]
    assert all(item.configured is False for item in services)
    assert all(item.has_key is False for item in services)
    assert all(item.warning for item in services)
    assert services[0].base_url == "https://serpapi.com"
    assert services[0].default_base_url == "https://serpapi.com"
    assert services[3].model == "deepseek-v4.1-flash"
    assert services[3].default_model == "deepseek-v4.1-flash"
    assert services[3].warning == "Ключ не задан — рекомендации недоступны"
    assert services[0].last_check is None
    assert services[0].updated_at is None


async def test_update_key_is_encrypted_and_masked(
    database: Database,
    settings: Settings,
) -> None:
    plaintext = "secret-key-1234"
    async with database.session() as session:
        service = SettingsService(session, settings)
        read = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret(plaintext)),
            actor=Actor.UI,
        )
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SERPAPI)
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert read.has_key is True
    assert read.configured is True
    assert read.api_key_masked == mask_secret(plaintext)
    assert read.warning is None
    assert read.updated_at is not None
    assert row is not None
    assert row.api_key_encrypted is not None
    assert row.api_key_encrypted != plaintext
    assert cipher(settings).decrypt(row.api_key_encrypted) == plaintext
    assert audit[-1].action == "settings.service.update"
    assert audit[-1].payload == {"fields": ["api_key"], "api_key": "set"}
    assert plaintext not in json.dumps([entry.payload for entry in audit], ensure_ascii=False)


async def test_empty_api_key_keeps_existing_key(
    database: Database,
    settings: Settings,
) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234")),
            actor=Actor.UI,
        )
        read = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("   ")),
            actor=Actor.UI,
        )
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert read.has_key is True
    assert read.configured is True
    assert len(audit) == 1


async def test_clear_api_key(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.KEYSSO,
            ServiceSettingUpdate(api_key=secret("token-value-1234")),
            actor=Actor.UI,
        )
        read = await service.update_service(
            ServiceName.KEYSSO,
            ServiceSettingUpdate(clear_api_key=True),
            actor=Actor.UI,
        )
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.KEYSSO)

    assert read.has_key is False
    assert read.configured is False
    assert read.warning == WARNING_NO_KEY
    assert row is not None
    assert row.api_key_encrypted is None


async def test_api_key_and_clear_conflict_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ServiceSettingUpdate(api_key=secret("value-1234"), clear_api_key=True)


async def test_model_is_llm_only(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        with pytest.raises(ValidationFailed) as error:
            await service.update_service(
                ServiceName.KEYSSO,
                ServiceSettingUpdate(model="some-model"),
                actor=Actor.UI,
            )
    assert error.value.code == "validation_failed"

    async with database.session() as session:
        service = SettingsService(session, settings)
        read = await service.update_service(
            ServiceName.LLM,
            ServiceSettingUpdate(model="custom-model"),
            actor=Actor.UI,
        )
    assert read.model == "custom-model"
    assert read.default_model == "deepseek-v4.1-flash"


async def test_null_base_url_returns_to_default(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        custom = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(base_url="https://proxy.example.com/"),
            actor=Actor.UI,
        )
        assert custom.base_url == "https://proxy.example.com"
        default = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(base_url=None),
            actor=Actor.UI,
        )
    assert default.base_url == "https://serpapi.com"


async def test_proxy_is_encrypted_and_masked(database: Database, settings: Settings) -> None:
    proxy = "socks5://user:secret-password@proxy.local:1080"
    async with database.session() as session:
        service = SettingsService(session, settings)
        read = await service.update_service(
            ServiceName.SEMRUSH,
            ServiceSettingUpdate(proxy_url=secret(proxy)),
            actor=Actor.UI,
        )
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SEMRUSH)
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert read.has_proxy is True
    assert read.proxy_url_masked == "socks5://user:***@proxy.local:1080"
    assert "secret-password" not in json.dumps(read.model_dump(mode="json"), ensure_ascii=False)
    assert row is not None
    assert row.extra["proxy_url_encrypted"] != proxy
    assert "proxy_url" not in row.extra
    assert cipher(settings).decrypt(row.extra["proxy_url_encrypted"]) == proxy
    assert "secret-password" not in json.dumps([entry.payload for entry in audit], ensure_ascii=False)

    async with database.session() as session:
        service = SettingsService(session, settings)
        cleared = await service.update_service(
            ServiceName.SEMRUSH,
            ServiceSettingUpdate(proxy_url=None),
            actor=Actor.UI,
        )
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SEMRUSH)
    assert cleared.has_proxy is False
    assert row is not None
    assert "proxy_url_encrypted" not in row.extra


async def test_legacy_plain_proxy_is_still_read(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        session.add(
            ServiceSetting(
                service=ServiceName.SERPAPI,
                enabled=True,
                extra={"proxy_url": "http://legacy:8080"},
            )
        )
        await session.commit()

    async with database.session() as session:
        read = await SettingsService(session, settings).get_service(ServiceName.SERPAPI)

    assert read.has_proxy is True
    assert read.proxy_url_masked == "http://legacy:8080"


async def test_check_persists_last_check_and_resets_on_update(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="Ключ принят"))
    captured = install_fake(monkeypatch, fake)
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234")),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SERPAPI,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
        read = await service.get_service(ServiceName.SERPAPI)
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert check.status == "ok"
    assert check.code is None
    assert check.latency_ms >= 0
    assert len(captured) == 1
    assert fake.closed is True
    assert read.last_check is not None
    assert read.last_check.status == "ok"
    assert audit[-1].action == "settings.service.test"
    assert audit[-1].payload == {"status": "ok", "code": None}
    assert "secret-key-1234" not in json.dumps([entry.payload for entry in audit], ensure_ascii=False)

    async with database.session() as session:
        service = SettingsService(session, settings)
        updated = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(enabled=True),
            actor=Actor.UI,
        )
    assert updated.last_check is None


async def test_check_overrides_are_not_persisted(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="ok"))
    captured = install_fake(monkeypatch, fake)
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("saved-key-1234")),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SERPAPI,
            ServiceCheckRequest(api_key=secret("override-key-9999")),
            actor=Actor.UI,
        )
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SERPAPI)
        read = await service.get_service(ServiceName.SERPAPI)

    assert check.status == "ok"
    assert captured[0][1].api_key == "override-key-9999"  # type: ignore[attr-defined]
    assert row is not None
    assert row.api_key_encrypted is not None
    assert cipher(settings).decrypt(row.api_key_encrypted) == "saved-key-1234"
    assert read.last_check is None


async def test_check_without_key_does_not_call_provider(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider()
    captured = install_fake(monkeypatch, fake)
    async with database.session() as session:
        check = await SettingsService(session, settings).test_service(
            ServiceName.LLM,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
    assert check.status == "warning"
    assert check.code == "not_configured"
    assert captured == []


async def test_check_timeout_is_unavailable(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(delay=0.1)
    install_fake(monkeypatch, fake)
    monkeypatch.setattr("research_panel.services.settings.CHECK_TIMEOUT", 0.01)
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234")),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SERPAPI,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
    assert check.status == "error"
    assert check.code == "unavailable"
    assert "время" in check.message


async def test_unreadable_key_warning(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        session.add(
            ServiceSetting(
                service=ServiceName.LLM,
                enabled=True,
                api_key_encrypted="not-a-valid-token",
                extra={},
            )
        )
        await session.commit()

    async with database.session() as session:
        read = await SettingsService(session, settings).get_service(ServiceName.LLM)

    assert read.has_key is True
    assert read.configured is False
    assert read.api_key_masked is None
    assert read.warning == WARNING_UNREADABLE


async def test_disabled_service_warning(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234")),
            actor=Actor.UI,
        )
        read = await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(enabled=False),
            actor=Actor.UI,
        )
    assert read.enabled is False
    assert read.configured is False
    assert read.warning == WARNING_DISABLED


async def test_app_settings_defaults_and_update(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        initial = await service.get_app()
        assert initial.retention_days == 365
        assert initial.has_pages_proxy is False
        assert initial.pages_proxy_url_masked is None
        assert initial.timezone == settings.tz
        assert initial.monitoring_schedule == "00:00"
        assert initial.updated_at is None

        updated = await service.update_app(
            AppSettingsUpdate(retention_days=30),
            actor=Actor.UI,
        )
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert updated.retention_days == 30
    assert updated.updated_at is not None
    assert audit[-1].action == "settings.app.update"
    assert audit[-1].payload == {"fields": ["retention_days"]}


async def test_app_pages_proxy(database: Database, settings: Settings) -> None:
    proxy = "http://user:secret@pages-proxy:3128"
    async with database.session() as session:
        service = SettingsService(session, settings)
        updated = await service.update_app(
            AppSettingsUpdate(pages_proxy_url=secret(proxy)),
            actor=Actor.UI,
        )
        row = await session.execute(select(AppSettings))
        stored = row.scalar_one()
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert updated.has_pages_proxy is True
    assert audit[-1].payload == {"fields": ["pages_proxy_url"], "pages_proxy_url": "set"}
    assert "secret" not in json.dumps([entry.payload for entry in audit], ensure_ascii=False)
    assert updated.pages_proxy_url_masked == "http://user:***@pages-proxy:3128"
    assert stored.pages_proxy_url_encrypted is not None
    assert stored.pages_proxy_url_encrypted != proxy
    assert cipher(settings).decrypt(stored.pages_proxy_url_encrypted) == proxy

    async with database.session() as session:
        cleared = await SettingsService(session, settings).update_app(
            AppSettingsUpdate(pages_proxy_url=None),
            actor=Actor.UI,
        )
    assert cleared.has_pages_proxy is False


async def test_list_llm_models(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with database.session() as session:
        with pytest.raises(ValidationFailed) as error:
            await SettingsService(session, settings).list_llm_models()
    assert error.value.code == "llm_not_configured"

    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.LLM,
            ServiceSettingUpdate(api_key=secret("llm-key-1234"), base_url="https://llm.test/v1"),
            actor=Actor.UI,
        )

    payload = {
        "data": [
            {"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"},
            {"id": "other-model"},
        ]
    }
    client = mock_client(lambda request: json_response(payload))
    provider = LlmProvider("llm-key-1234", base_url="https://llm.test/v1", client=client)
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: provider,
    )
    async with database.session() as session:
        models = await SettingsService(session, settings).list_llm_models()

    assert [(model.id, model.name) for model in models] == [
        ("deepseek-v4.1-flash", "DeepSeek V4.1 Flash"),
        ("other-model", "other-model"),
    ]


async def test_list_llm_models_maps_provider_errors(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.LLM,
            ServiceSettingUpdate(api_key=secret("llm-key-1234"), base_url="https://llm.test/v1"),
            actor=Actor.UI,
        )
    client = mock_client(lambda request: json_response({"error": "bad"}, 401))
    provider = LlmProvider("llm-key-1234", base_url="https://llm.test/v1", client=client)
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: provider,
    )
    async with database.session() as session:
        with pytest.raises(UpstreamError):
            await SettingsService(session, settings).list_llm_models()


async def test_factory_uses_pages_proxy(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = "http://pages-proxy:8080"
    async with database.session() as session:
        session.add(AppSettings(pages_proxy_url_encrypted=cipher(settings).encrypt(proxy)))
        await session.commit()

    captured: list[str | None] = []

    class RecorderPages:
        def __init__(self, *, proxy_url: str | None = None) -> None:
            captured.append(proxy_url)
            self.closed = False

        async def aclose(self) -> None:
            self.closed = True

    monkeypatch.setattr("research_panel.providers.registry.PageMetaProvider", RecorderPages)
    async with database.session() as session:
        factory = ConfiguredProviderFactory(ServiceConfigService(session, settings), settings)
        provider_set = await factory.build(use_cache=False)
        await provider_set.aclose()

    assert captured == [proxy]


async def test_check_maps_auth_failure(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(
        result=CheckResult(status="error", message="Неверный ключ SerpAPI", code="auth_failed")
    )
    install_fake(monkeypatch, fake)
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234")),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SERPAPI,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
    assert check.status == "error"
    assert check.code == "auth_failed"


async def test_disabled_service_can_be_checked(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="ok"))
    captured = install_fake(monkeypatch, fake)
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.SERPAPI,
            ServiceSettingUpdate(api_key=secret("secret-key-1234"), enabled=False),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SERPAPI,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
    assert check.status == "ok"
    assert len(captured) == 1


async def test_list_llm_models_works_for_disabled_service_with_key(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with database.session() as session:
        service = SettingsService(session, settings)
        await service.update_service(
            ServiceName.LLM,
            ServiceSettingUpdate(
                api_key=secret("llm-key-1234"),
                base_url="https://llm.test/v1",
                enabled=False,
            ),
            actor=Actor.UI,
        )

    payload = {"data": [{"id": "deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash"}]}
    client = mock_client(lambda request: json_response(payload))
    provider = LlmProvider("llm-key-1234", base_url="https://llm.test/v1", client=client)
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda service, config, **kwargs: provider,
    )
    async with database.session() as session:
        models = await SettingsService(session, settings).list_llm_models()

    assert [(model.id, model.name) for model in models] == [("deepseek-v4.1-flash", "DeepSeek V4.1 Flash")]


async def test_check_uses_semrush_v4_key_and_version(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeCheckProvider(result=CheckResult(status="ok", message="Ключ SemRush v4 принят"))
    captured = install_fake(monkeypatch, fake)
    async with database.session() as session:
        service = SettingsService(session, settings)
        saved = await service.update_service(
            ServiceName.SEMRUSH,
            ServiceSettingUpdate(api_key_v4=secret("v4-key-1234"), api_version="v4"),
            actor=Actor.UI,
        )
        check = await service.test_service(
            ServiceName.SEMRUSH,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )

    assert saved.configured is True
    assert saved.api_key_v4_masked == "v4-…1234"
    assert check.status == "ok"
    assert len(captured) == 1
    _, config = captured[0]
    assert isinstance(config, ServiceConfig)
    assert config.api_key is None
    assert config.api_key_v4 == "v4-key-1234"
    assert config.api_version == "v4"
