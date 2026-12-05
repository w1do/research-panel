"""Competitor registry tools of a project."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from research_panel.models.enums import Actor
from research_panel.services.competitor import CompetitorService

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach competitor tools to the MCP server."""

    @mcp.tool()
    async def list_competitors(project_id: int) -> list[dict[str, Any]]:
        """Вернуть конкурентов проекта.

        Поле is_valid=false означает, что ссылку не удалось нормализовать:
        такой конкурент сохранён, но в ресерче не участвует. Вызывай перед
        add_competitors и delete_competitor, чтобы увидеть текущий реестр.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                competitors = await CompetitorService(session).list_competitors(project_id)
        return [competitor.model_dump(mode="json") for competitor in competitors]

    @mcp.tool()
    async def add_competitors(project_id: int, urls: list[str]) -> dict[str, Any]:
        """Добавить ссылки конкурентов в проект одним пакетом.

        Повторы пропускаются и возвращаются в duplicates, некорректные ссылки
        попадают в invalid. Больше 30 валидных конкурентов проект не примет:
        вернётся limit_exceeded. Рекомендуется 10–30: при меньшем числе ресерч
        всё равно идёт, но анализ неполный — competitors_ready=false и
        предупреждение в warnings (смотри get_project).
        """
        with domain_errors():
            async with runtime.database.session() as session:
                result = await CompetitorService(session).add_competitors(project_id, urls, actor=Actor.MCP)
        return result.model_dump(mode="json")

    @mcp.tool()
    async def delete_competitor(project_id: int, competitor_id: int) -> dict[str, Any]:
        """Удалить конкурента из проекта.

        Вызывай после list_competitors, чтобы взять верный competitor_id.
        Повторное добавление той же ссылки снова сделает её конкурентом.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                competitor = await CompetitorService(session).delete_competitor(
                    project_id, competitor_id, actor=Actor.MCP
                )
        return competitor.model_dump(mode="json")
