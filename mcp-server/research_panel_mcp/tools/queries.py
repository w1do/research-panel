"""Key query tools of a project."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from research_panel.models.enums import Actor
from research_panel.schemas.query import QueryPruneRequest, QueryUpdate
from research_panel.services.query import QueryService

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach key query tools to the MCP server."""

    @mcp.tool()
    async def list_queries(project_id: int) -> list[dict[str, Any]]:
        """Вернуть ключевые запросы проекта по порядку.

        Вызывай, чтобы увидеть текущую семантику и понять, какие запросы уже
        добавлены перед add_queries или update_query.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                queries = await QueryService(session).list_queries(project_id)
        return [query.model_dump(mode="json") for query in queries]

    @mcp.tool()
    async def add_queries(project_id: int, queries: list[str]) -> dict[str, Any]:
        """Добавить ключевые запросы в проект одним пакетом.

        Передавай список фраз; дубли без учёта регистра и уже существующие
        запросы пропускаются и возвращаются в поле duplicates. Если у проекта
        ещё не было запросов, первый добавленный станет главным. Лимит — 200
        запросов на проект.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                result = await QueryService(session).add_queries(project_id, queries, actor=Actor.MCP)
        return result.model_dump(mode="json")

    @mcp.tool()
    async def prune_irrelevant_queries(
        project_id: int,
        query: str | None = None,
        dry_run: bool = True,
        confirm: bool = False,
    ) -> dict[str, Any]:
        """Найти и удалить ключевые запросы, нерелевантные главному или заданному запросу.

        По умолчанию dry_run=true: возвращает кандидатов и ничего не удаляет.
        Для удаления передай dry_run=false и confirm=true; без confirm вернётся
        confirmation_required. Главный запрос не удаляется, изменение пишется
        в audit_log с actor=mcp.
        """
        payload = QueryPruneRequest(query=query, dry_run=dry_run, confirm=confirm)
        with domain_errors():
            async with runtime.database.session() as session:
                result = await QueryService(session).prune_irrelevant(
                    project_id,
                    payload,
                    actor=Actor.MCP,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def update_query(
        project_id: int,
        query_id: int,
        text: str | None = None,
        is_main: bool | None = None,
    ) -> dict[str, Any]:
        """Переименовать ключевой запрос или сделать его главным.

        Передай text, чтобы изменить формулировку, и/или is_main=true, чтобы
        назначить запрос главным (прежний главный флаг снимется). Без полей
        инструмент вернёт ошибку валидации.
        """
        changes: dict[str, Any] = {"text": text, "is_main": is_main}
        payload = QueryUpdate(**{field: value for field, value in changes.items() if value is not None})
        with domain_errors():
            async with runtime.database.session() as session:
                query = await QueryService(session).update_query(
                    project_id, query_id, payload, actor=Actor.MCP
                )
        return query.model_dump(mode="json")

    @mcp.tool()
    async def delete_query(project_id: int, query_id: int) -> dict[str, Any]:
        """Удалить ключевой запрос проекта.

        Если удалён главный запрос, главным становится следующий по порядку.
        Вызывай после list_queries, чтобы взять верный query_id.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                query = await QueryService(session).delete_query(project_id, query_id, actor=Actor.MCP)
        return query.model_dump(mode="json")
