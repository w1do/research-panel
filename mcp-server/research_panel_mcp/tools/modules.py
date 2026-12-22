"""Provider module tools.

Secrets are write-only: they are accepted in settings, stored encrypted by
the backend and returned only as masks.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.models.enums import Actor
from research_panel.schemas.modules import ModuleUpdate

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach provider module tools to the MCP server."""

    @mcp.tool()
    async def list_modules() -> dict[str, Any]:
        """Показать реестр подключаемых модулей провайдеров.

        Возвращает items с манифестами SerpAPI, Keys.so, SemRush и LLM:
        роли capabilities, priority фолбэка, enabled, configured, state
        (ok, paused, unconfigured, error), схему settings и последнюю
        проверку. Секреты приходят только масками. Вызывай перед поиском
        и правкой, чтобы понять, какие модули включены и настроены.
        """
        with domain_errors():
            async with runtime.services() as services:
                rows = await services.modules.list_modules()
        return {"items": [row.model_dump(mode="json") for row in rows]}

    @mcp.tool()
    async def get_module(
        module_id: Annotated[
            str | None,
            Field(description="Код модуля: serpapi, keysso, semrush или llm."),
        ] = None,
        id: Annotated[
            str | None,
            Field(description="Синоним module_id для кода модуля."),
        ] = None,
    ) -> dict[str, Any]:
        """Показать один модуль провайдера.

        Возвращает манифест, состояние, settings с масками секретов,
        last_check и cooldown_until. Неизвестный код — not_found.
        """
        resolved = _module_id(module_id, id)
        with domain_errors():
            async with runtime.services() as services:
                row = await services.modules.get_module(resolved)
        return row.model_dump(mode="json")

    @mcp.tool()
    async def update_module(
        module_id: Annotated[
            str | None,
            Field(description="Код модуля: serpapi, keysso, semrush или llm."),
        ] = None,
        id: Annotated[
            str | None,
            Field(description="Синоним module_id для кода модуля."),
        ] = None,
        enabled: Annotated[
            bool | None,
            Field(description="Включить или выключить модуль; не передан — не менять."),
        ] = None,
        settings: Annotated[
            dict[str, Any] | None,
            Field(
                description="Настройки по схеме модуля: api_key, base_url, model, proxy_url. "
                "Секреты только на запись, null сбрасывает значение."
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Изменить модуль провайдера: включение и настройки.

        settings принимает ключи из схемы модуля: api_key, base_url, model
        и proxy_url. Секреты write-only: в ответе только маски, открытые
        значения не логируются. Неизвестные ключи и неверные типы дают
        validation_failed. Изменение пишется в audit_log от имени mcp.
        """
        resolved = _module_id(module_id, id)
        values: dict[str, Any] = {}
        if enabled is not None:
            values["enabled"] = enabled
        if settings is not None:
            values["settings"] = settings
        payload = ModuleUpdate(**values)
        with domain_errors():
            async with runtime.services() as services:
                row = await services.modules.update_module(resolved, payload, actor=Actor.MCP)
        return row.model_dump(mode="json")

    @mcp.tool()
    async def test_module(
        module_id: Annotated[
            str | None,
            Field(description="Код модуля: serpapi, keysso, semrush или llm."),
        ] = None,
        id: Annotated[
            str | None,
            Field(description="Синоним module_id для кода модуля."),
        ] = None,
    ) -> dict[str, Any]:
        """Проверить подключение модуля к внешнему сервису.

        Запускает check_connection с сохранёнными настройками даже для
        выключенного модуля. Возвращает status (ok, warning, error),
        message и latency_ms; результат пишется в last_check и audit_log.
        """
        resolved = _module_id(module_id, id)
        with domain_errors():
            async with runtime.services() as services:
                check = await services.modules.test_module(resolved, actor=Actor.MCP)
        return check.model_dump(mode="json")


def _module_id(module_id: str | None, alias: str | None) -> str:
    if module_id is not None and alias is not None and module_id != alias:
        raise validation_error("нельзя одновременно передать разные module_id и id")
    resolved = module_id or alias
    if not resolved:
        raise validation_error("не передан код модуля")
    return resolved
