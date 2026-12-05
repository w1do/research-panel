"""Research start, retry, recommendation regeneration and the keyword shortcut."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mcp.server.fastmcp import FastMCP
from research_panel.core.exceptions import DomainError
from research_panel.models.enums import Actor, TriggeredBy
from research_panel.schemas.research import ResearchRequest
from research_panel.schemas.run import RunSummary

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, tool_error
from research_panel_mcp.tools.reports import DEFAULT_REPORT_TOP, build_report
from research_panel_mcp.tools.waiting import load_run_summary, wait_for_run

RUN_IN_PROGRESS = "run_in_progress"
KEYWORD_POLL_SECONDS = 2.0


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach research tools to the MCP server."""

    @mcp.tool()
    async def start_research(
        project_id: int,
        query_id: int | None = None,
        query: str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Запустить ресерч по ключевому запросу проекта.

        Без query_id и query берётся главный запрос проекта. force_refresh
        игнорирует кеш провайдеров. Возвращает карточку прогона со статусом
        pending: дождись результата через wait_run или сразу запроси
        get_research_report после завершения. Если по запросу уже идёт прогон,
        вернётся ошибка run_in_progress с run_id в details.
        """
        request = ResearchRequest(query_id=query_id, query=query, force_refresh=force_refresh)
        with domain_errors():
            async with runtime.services() as services:
                summary = await services.research.start_research(
                    project_id,
                    request,
                    actor=Actor.MCP,
                    triggered_by=TriggeredBy.MCP,
                )
        payload: dict[str, Any] = summary.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def retry_run(run_id: int, force_refresh: bool | None = None) -> dict[str, Any]:
        """Повторить существующий прогон новым запуском с тем же запросом.

        Новый прогон ссылается на исходный через parent_run_id. force_refresh:
        true — заново запросить источники, false — использовать кеш, None
        (по умолчанию) — наследовать значение исходного прогона. Если прогон
        ещё идёт, вернётся ошибка run_in_progress.
        """
        with domain_errors():
            async with runtime.services() as services:
                summary = await services.research.retry(
                    run_id,
                    actor=Actor.MCP,
                    triggered_by=TriggeredBy.MCP,
                    force_refresh=force_refresh,
                )
        payload: dict[str, Any] = summary.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def regenerate_recommendation(run_id: int) -> dict[str, Any]:
        """Поставить в очередь повторную LLM-рекомендацию для прогона.

        Нужен готовый снимок прогона и настроенный LLM. Возвращает accepted
        сразу после постановки задачи: саму рекомендацию затем читай через
        get_recommendation.
        """
        with domain_errors():
            async with runtime.services() as services:
                await services.research.regenerate_recommendation(run_id, actor=Actor.MCP)
        return {"run_id": run_id, "status": "accepted"}

    @mcp.tool()
    async def research_keyword(
        project_id: int,
        query: str,
        wait: bool = True,
        timeout_seconds: int = 300,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Быстрый путь «запрос → готовый отчёт»: старт, ожидание, отчёт.

        Создаёт прогон по запросу и при wait=true ждёт завершения, затем
        возвращает компактный отчёт get_research_report. Если по этому
        запросу уже идёт прогон, ждёт его вместо ошибки. wait=false вернёт
        карточку прогона без ожидания. timeout_seconds ограничен 900.
        """
        with domain_errors():
            summary = await _start_or_find_running(runtime, project_id, query, force_refresh)
            if not wait:
                payload: dict[str, Any] = summary.model_dump(mode="json")
                return payload
            waited, timed_out = await wait_for_run(
                runtime,
                summary.id,
                timeout_seconds=timeout_seconds,
                poll_seconds=KEYWORD_POLL_SECONDS,
            )
            async with runtime.services() as services:
                detail = await services.runs.get_detail(waited.id)
        report = build_report(detail, top=DEFAULT_REPORT_TOP)
        report["timed_out"] = timed_out
        return report


async def _start_or_find_running(
    runtime: ToolRuntime,
    project_id: int,
    query: str,
    force_refresh: bool,
) -> RunSummary:
    request = ResearchRequest(query=query, force_refresh=force_refresh)
    try:
        async with runtime.services() as services:
            return await services.research.start_research(
                project_id,
                request,
                actor=Actor.MCP,
                triggered_by=TriggeredBy.MCP,
            )
    except DomainError as error:
        if error.code != RUN_IN_PROGRESS:
            raise
        run_id = _details_run_id(error)
    return await load_run_summary(runtime, run_id)


def _details_run_id(error: DomainError) -> int:
    details = error.details
    if isinstance(details, Mapping):
        run_id = details.get("run_id")
        if isinstance(run_id, int):
            return run_id
    raise tool_error(error)
