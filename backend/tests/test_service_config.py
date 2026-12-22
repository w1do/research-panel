"""Service configs read from the database."""

from __future__ import annotations

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.security import SecretCipher
from research_panel.models.app_settings import AppSettings
from research_panel.models.enums import ServiceName
from research_panel.providers.llm import DEFAULT_BASE_URL, DEFAULT_MODEL
from research_panel.providers.registry import ConfiguredProviderFactory
from research_panel.providers.semrush import SemRushProvider
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.services.service_config import ServiceConfigService
from tests.conftest import add_service_setting


async def test_missing_row_returns_defaults(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.LLM)

    assert config.base_url == DEFAULT_BASE_URL
    assert config.model == DEFAULT_MODEL
    assert config.api_key is None
    assert config.configured is False


async def test_encrypted_key_is_decrypted_and_configured(
    database: Database,
    settings: Settings,
) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SERPAPI,
            "secret-api-key",
            base_url="https://serpapi.proxy",
            extra={"proxy_url": "http://proxy:8080"},
        )

    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.SERPAPI)

    assert config.api_key == "secret-api-key"
    assert config.base_url == "https://serpapi.proxy"
    assert config.proxy_url == "http://proxy:8080"
    assert config.configured is True


async def test_disabled_service_is_not_configured(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.KEYSSO,
            "secret",
            enabled=False,
        )

    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.KEYSSO)

    assert config.api_key == "secret"
    assert config.configured is False


async def test_model_change_is_visible_on_next_read(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.LLM,
            "llm-key",
            model="first-model",
        )

    async with database.session() as session:
        assert (await ServiceConfigService(session, settings).get(ServiceName.LLM)).model == "first-model"
        config_row = await ServiceSettingRepository(session).get_by_service(ServiceName.LLM)
        assert config_row is not None
        config_row.model = "second-model"
        await session.commit()

    async with database.session() as session:
        assert (await ServiceConfigService(session, settings).get(ServiceName.LLM)).model == "second-model"


async def test_semrush_v4_key_and_version_rules(database: Database, settings: Settings) -> None:
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            None,
            extra={
                "api_key_v4_encrypted": cipher.encrypt("v4-key"),
                "api_version": "auto",
            },
        )
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.SEMRUSH)

    assert config.api_key_v4 == "v4-key"
    assert config.api_version == "auto"
    assert config.configured is True


async def test_semrush_selected_version_requires_its_key(database: Database, settings: Settings) -> None:
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            "v3-key",
            extra={
                "api_key_v4_encrypted": cipher.encrypt("v4-key"),
                "api_version": "v3",
            },
        )
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.SEMRUSH)
    assert config.api_version == "v3"
    assert config.configured is True
    assert config.api_key == "v3-key"

    async with database.session() as session:
        row = await ServiceSettingRepository(session).get_by_service(ServiceName.SEMRUSH)
        assert row is not None
        row.api_key_encrypted = None
        row.extra = {"api_version": "v4"}
        await session.commit()
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.SEMRUSH)
    assert config.configured is False
    assert config.api_key_v4 is None


async def test_semrush_unknown_api_version_falls_back_to_auto(
    database: Database,
    settings: Settings,
) -> None:
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            "v3-key",
            extra={
                "api_key_v4_encrypted": cipher.encrypt("v4-key"),
                "api_version": "unknown",
            },
        )
    async with database.session() as session:
        config = await ServiceConfigService(session, settings).get(ServiceName.SEMRUSH)
    assert config.api_version == "auto"
    assert config.configured is True


async def test_provider_rates_merge_overrides(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        session.add(
            AppSettings(
                retention_days=365,
                provider_spend_rates={"semrush": {"v4_keyword_gap": 5}},
            )
        )
        await session.commit()
    async with database.session() as session:
        rates = await ServiceConfigService(session, settings).provider_rates("semrush")

    assert rates["v4_keyword_gap"] == 5.0
    assert rates["v4_keyword_metrics"] == 20.0


async def test_factory_builds_v4_semrush_from_v4_key_only(
    database: Database,
    settings: Settings,
) -> None:
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            None,
            extra={
                "api_key_v4_encrypted": cipher.encrypt("v4-key"),
                "api_version": "auto",
            },
        )
    async with database.session() as session:
        configs = ServiceConfigService(session, settings)
        providers = await ConfiguredProviderFactory(configs, settings).build(use_cache=False)
        try:
            assert isinstance(providers.semrush, SemRushProvider)
            assert providers.semrush._mode == "v4"
        finally:
            await providers.aclose()
