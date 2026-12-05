"""Monitoring tools: daily dynamics, manual runs and snapshot diffs."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.models.enums import Actor, TriggeredBy
from research_panel.schemas.project import ProjectUpdate

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach monitoring tools to the MCP server."""

    @mcp.tool()
    async def get_monitoring(project_id: int) -> dict[str, Any]:
        """Показать состояние ежедневного мониторинга проекта.

        Для каждого ключевого запроса возвращает последний прогон, позицию
        нашего сайта, её изменение и сводку diff. Вызывай, когда нужно понять,
        включён ли мониторинг и как проект движется по дням.
        """
        with domain_errors():
            async with runtime.services() as services:
                overview = await services.monitoring.overview(project_id)
        payload: dict[str, Any] = overview.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def set_monitoring(project_id: int, enabled: bool) -> dict[str, Any]:
        """Включить или выключить ежедневный мониторинг проекта.

        Вызывай, когда пользователь просит поставить проект на авто-мониторинг
        (раз в сутки, время задаёт панель) или снять его. Возвращает состояние
        мониторинга после изменения; аудит пишет сервис проекта.
        """
        with domain_errors():
            async with runtime.services() as services:
                await services.projects.update_project(
                    project_id,
                    ProjectUpdate(monitoring_enabled=enabled),
                    actor=Actor.MCP,
                )
                overview = await services.monitoring.overview(project_id)
        payload: dict[str, Any] = overview.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def run_monitoring(
        project_id: int,
        query_ids: list[int] | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Запустить мониторинговые прогоны по запросам проекта вручную.

        Без query_ids берутся все запросы проекта. force_refresh игнорирует
        кеш источников. Возвращает список созданных прогонов и skipped с
        причинами для запросов, по которым уже идёт прогон.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.monitoring.start_monitoring(
                    project_id,
                    query_ids=query_ids,
                    force_refresh=force_refresh,
                    actor=Actor.MCP,
                    triggered_by=TriggeredBy.MCP,
                )
        payload: dict[str, Any] = result.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def get_monitoring_series(
        project_id: int,
        days: Annotated[int, Field(ge=1, le=365)] = 30,
        query_id: int | None = None,
        limit_domains: Annotated[int, Field(ge=1, le=30)] = 10,
        kind: Literal["all", "monitoring"] = "all",
    ) -> dict[str, Any]:
        """Вернуть динамику позиций, видимости и ключей по дням.

        Каждая точка — день и домен: средняя и лучшая позиция, видимость,
        количество ключей и трафик. days — глубина в днях (1..365), query_id
        ограничивает один запрос, limit_domains — сколько чужих доменов
        показывать (1..30) сверх нашего сайта. kind=monitoring оставляет
        только мониторинговые прогоны. Вызывай для графиков и ответа на
        «как менялись позиции».
        """
        with domain_errors():
            async with runtime.services() as services:
                series = await services.monitoring.series(
                    project_id,
                    days=days,
                    query_id=query_id,
                    limit_domains=limit_domains,
                    kind=kind,
                )
        payload: dict[str, Any] = series.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def get_monitoring_diff(project_id: int, run_id: int) -> dict[str, Any]:
        """Показать, что изменилось с прошлого прогона.

        Возвращает сводку improved/declined/entered/left/meta_changes и списки
        изменений позиций, выдачи, мета-тегов и ключей. Прогон должен
        принадлежать проекту; для первого снимка diff будет baseline.
        """
        with domain_errors():
            async with runtime.services() as services:
                diff = await services.monitoring.diff(project_id, run_id)
        payload: dict[str, Any] = diff.model_dump(mode="json")
        return payload
