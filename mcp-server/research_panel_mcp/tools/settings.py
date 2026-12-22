"""Service and application settings tools.

Secrets are write-only: they are accepted as arguments, stored encrypted by the
backend and returned only as masks.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.models.enums import Actor, ServiceName
from research_panel.schemas.settings import (
    AppSettingsUpdate,
    ServiceCheckRequest,
    ServiceSettingUpdate,
)

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach settings tools to the MCP server."""

    @mcp.tool()
    async def list_service_settings() -> list[dict[str, Any]]:
        """Показать настройки всех сервисов: SerpAPI, Keys.so, SemRush и LLM.

        Возвращает по каждому сервису статус, флаги has_key/configured, маску
        ключа, base_url, модель LLM, маску прокси и последнюю проверку.
        Секреты write-only: вместо ключей и прокси приходят только маски.
        Вызывай перед поиском, чтобы понять, какие источники готовы.
        """
        with domain_errors():
            async with runtime.services() as services:
                rows = await services.settings.list_services()
        payload: list[dict[str, Any]] = [row.model_dump(mode="json") for row in rows]
        return payload

    @mcp.tool()
    async def get_service_settings(service: ServiceName) -> dict[str, Any]:
        """Показать настройки одного сервиса.

        service — serpapi, keysso, semrush или llm. В ответе только маска
        ключа и прокси, сырые секреты не возвращаются. Вызывай, когда нужно
        проверить конкретный источник перед поиском или правкой.
        """
        with domain_errors():
            async with runtime.services() as services:
                row = await services.settings.get_service(service)
        payload: dict[str, Any] = row.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def update_service_settings(
        service: ServiceName,
        api_key: str | None = None,
        clear_api_key: bool = False,
        api_key_v4: str | None = None,
        clear_api_key_v4: bool = False,
        api_version: str | None = None,
        base_url: str | None = None,
        reset_base_url: bool = False,
        model: str | None = None,
        reset_model: bool = False,
        proxy_url: str | None = None,
        clear_proxy_url: bool = False,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        """Изменить настройки сервиса; ключи и прокси write-only.

        Передавай только то, что меняешь: api_key задаёт новый ключ,
        clear_api_key удаляет его; base_url и model — значения, reset_base_url
        и reset_model сбрасывают на дефолт; proxy_url задаёт прокси,
        clear_proxy_url удаляет; enabled включает и выключает сервис.
        Для semrush доступны api_key_v4 (новый ключ v4), clear_api_key_v4 и
        api_version (auto, v4, v3). Секреты write-only и возвращаются маской.
        proxy_url и model доступны не всем сервисам: model — только LLM.
        Значение и флаг для одного поля одновременно передавать нельзя.
        В ответе маски, сырые секреты не возвращаются.
        """
        values = _service_update_values(
            api_key=api_key,
            clear_api_key=clear_api_key,
            api_key_v4=api_key_v4,
            clear_api_key_v4=clear_api_key_v4,
            api_version=api_version,
            base_url=base_url,
            reset_base_url=reset_base_url,
            model=model,
            reset_model=reset_model,
            proxy_url=proxy_url,
            clear_proxy_url=clear_proxy_url,
            enabled=enabled,
        )
        payload = ServiceSettingUpdate(**values)
        with domain_errors():
            async with runtime.services() as services:
                row = await services.settings.update_service(service, payload, actor=Actor.MCP)
        result: dict[str, Any] = row.model_dump(mode="json")
        return result

    @mcp.tool()
    async def test_service_connection(
        service: ServiceName,
        api_key: str | None = None,
        api_key_v4: str | None = None,
        api_version: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        proxy_url: str | None = None,
    ) -> dict[str, Any]:
        """Проверить подключение к сервису с сохранёнными или новыми настройками.

        Переданные api_key/base_url/model/proxy_url используются только для
        этой проверки и не сохраняются. Статусы: ok; warning — not_configured
        (ключ не задан, сетевой вызов не выполняется) или model_not_found;
        error — auth_failed, quota_exceeded, unavailable, geo_blocked,
        invalid_response, forbidden. Вызывай после добавления ключа, чтобы
        убедиться, что источник отвечает.
        """
        overrides = ServiceCheckRequest(
            **_check_values(api_key, api_key_v4, api_version, base_url, model, proxy_url)
        )
        with domain_errors():
            async with runtime.services() as services:
                check = await services.settings.test_service(service, overrides, actor=Actor.MCP)
        payload: dict[str, Any] = check.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def list_llm_models() -> list[dict[str, Any]]:
        """Вернуть модели, которые предлагает настроенный LLM-сервис.

        Нужен ключ LLM: без него инструмент вернёт ошибку llm_not_configured,
        при сбое апстрима — provider_error. Вызывай перед сменой модели через
        update_service_settings(service="llm", model=...).
        """
        with domain_errors():
            async with runtime.services() as services:
                models = await services.settings.list_llm_models()
        payload: list[dict[str, Any]] = [model.model_dump(mode="json") for model in models]
        return payload

    @mcp.tool()
    async def get_app_settings() -> dict[str, Any]:
        """Показать настройки приложения: хранение истории и прокси страниц.

        Возвращает retention_days, часовой пояс, расписание мониторинга и
        маску прокси страниц. Сырой прокси не возвращается.
        """
        with domain_errors():
            async with runtime.services() as services:
                app = await services.settings.get_app()
        payload: dict[str, Any] = app.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def update_app_settings(
        retention_days: Annotated[
            int | None,
            Field(ge=1, le=3650, description="Сколько дней хранить историю (1..3650)."),
        ] = None,
        pages_proxy_url: str | None = None,
        clear_pages_proxy_url: bool = False,
        competitor_exclude_domains: Annotated[
            list[str] | None,
            Field(
                description="Домены, исключаемые из автопоиска конкурентов; пустой список очищает.",
            ),
        ] = None,
        competitor_autoadd_threshold: Annotated[
            float | None,
            Field(ge=0, le=1, description="Порог score 0..1 для авто-добавления кандидатов."),
        ] = None,
        competitor_serp_keywords: Annotated[
            int | None,
            Field(ge=1, le=200, description="Сколько ключей проекта брать для SERP-сигнала."),
        ] = None,
        competitor_min_sources: Annotated[
            int | None,
            Field(ge=1, le=3, description="Минимум независимых источников для авто-добавления."),
        ] = None,
        competitor_portal_pagesinindex: Annotated[
            int | None,
            Field(ge=0, description="Порог pagesinindex, выше которого домен считается порталом."),
        ] = None,
        competitor_portal_vis: Annotated[
            int | None,
            Field(ge=0, description="Порог vis, выше которого домен считается порталом."),
        ] = None,
        provider_spend_limits: Annotated[
            dict[str, float] | None,
            Field(description="Месячные лимиты кредитов по провайдерам; JSON-объект."),
        ] = None,
        provider_spend_rates: Annotated[
            dict[str, dict[str, float]] | None,
            Field(description="Переопределения ставок кредитов поверх defaults."),
        ] = None,
        provider_spend_warn_percent: Annotated[
            int | None,
            Field(ge=1, le=99, description="Порог предупреждения о расходах 1..99%."),
        ] = None,
    ) -> dict[str, Any]:
        """Изменить настройки приложения.

        retention_days — сколько дней хранить историю (1..3650);
        pages_proxy_url задаёт прокси для загрузки страниц, clear_pages_proxy_url
        удаляет его. competitor_exclude_domains исключает домены из автопоиска
        конкурентов (пустой список очищает), competitor_autoadd_threshold задаёт
        порог авто-добавления, competitor_serp_keywords — число ключей для
        SERP-сигнала, competitor_min_sources — минимум источников,
        competitor_portal_pagesinindex и competitor_portal_vis — пороги порталов;
        provider_spend_limits — лимиты кредитов, provider_spend_rates — ставки,
        provider_spend_warn_percent — порог предупреждения 1..99%.
        Прокси write-only: в ответе только маска. Передавай только те поля,
        которые нужно изменить.
        """
        if pages_proxy_url is not None and clear_pages_proxy_url:
            raise validation_error("нельзя одновременно передать pages_proxy_url и clear_pages_proxy_url")
        values: dict[str, Any] = {}
        if retention_days is not None:
            values["retention_days"] = retention_days
        if pages_proxy_url is not None:
            values["pages_proxy_url"] = pages_proxy_url
        if clear_pages_proxy_url:
            values["pages_proxy_url"] = None
        competitor_values: dict[str, Any] = {
            "competitor_exclude_domains": competitor_exclude_domains,
            "competitor_autoadd_threshold": competitor_autoadd_threshold,
            "competitor_serp_keywords": competitor_serp_keywords,
            "competitor_min_sources": competitor_min_sources,
            "competitor_portal_pagesinindex": competitor_portal_pagesinindex,
            "competitor_portal_vis": competitor_portal_vis,
        }
        values.update({key: value for key, value in competitor_values.items() if value is not None})
        if provider_spend_limits is not None:
            values["provider_spend_limits"] = provider_spend_limits
        if provider_spend_rates is not None:
            values["provider_spend_rates"] = provider_spend_rates
        if provider_spend_warn_percent is not None:
            values["provider_spend_warn_percent"] = provider_spend_warn_percent
        payload = AppSettingsUpdate(**values)
        with domain_errors():
            async with runtime.services() as services:
                app = await services.settings.update_app(payload, actor=Actor.MCP)
        result: dict[str, Any] = app.model_dump(mode="json")
        return result


def _service_update_values(
    *,
    api_key: str | None,
    clear_api_key: bool,
    api_key_v4: str | None,
    clear_api_key_v4: bool,
    api_version: str | None,
    base_url: str | None,
    reset_base_url: bool,
    model: str | None,
    reset_model: bool,
    proxy_url: str | None,
    clear_proxy_url: bool,
    enabled: bool | None,
) -> dict[str, Any]:
    _reject_conflict("api_key", api_key, "clear_api_key", clear_api_key)
    _reject_conflict("api_key_v4", api_key_v4, "clear_api_key_v4", clear_api_key_v4)
    _reject_conflict("base_url", base_url, "reset_base_url", reset_base_url)
    _reject_conflict("model", model, "reset_model", reset_model)
    _reject_conflict("proxy_url", proxy_url, "clear_proxy_url", clear_proxy_url)
    values: dict[str, Any] = {}
    if api_key is not None:
        values["api_key"] = api_key
    if clear_api_key:
        values["clear_api_key"] = True
    if api_key_v4 is not None:
        values["api_key_v4"] = api_key_v4
    if clear_api_key_v4:
        values["api_key_v4"] = None
    if api_version is not None:
        values["api_version"] = api_version
    if base_url is not None:
        values["base_url"] = base_url
    if reset_base_url:
        values["base_url"] = None
    if model is not None:
        values["model"] = model
    if reset_model:
        values["model"] = None
    if proxy_url is not None:
        values["proxy_url"] = proxy_url
    if clear_proxy_url:
        values["proxy_url"] = None
    if enabled is not None:
        values["enabled"] = enabled
    return values


def _check_values(
    api_key: str | None,
    api_key_v4: str | None,
    api_version: str | None,
    base_url: str | None,
    model: str | None,
    proxy_url: str | None,
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if api_key is not None:
        values["api_key"] = api_key
    if api_key_v4 is not None:
        values["api_key_v4"] = api_key_v4
    if api_version is not None:
        values["api_version"] = api_version
    if base_url is not None:
        values["base_url"] = base_url
    if model is not None:
        values["model"] = model
    if proxy_url is not None:
        values["proxy_url"] = proxy_url
    return values


def _reject_conflict(value_name: str, value: object, flag_name: str, flag: bool) -> None:
    if value is not None and flag:
        raise validation_error(f"нельзя одновременно передать {value_name} и {flag_name}")
