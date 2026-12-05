"""Service configs read from the database."""

from __future__ import annotations

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import ServiceName
from research_panel.providers.llm import DEFAULT_BASE_URL, DEFAULT_MODEL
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
