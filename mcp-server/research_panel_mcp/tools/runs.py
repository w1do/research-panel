"""Run listing, detail and waiting tools."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.models.enums import RunKind

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, run_summary, validation_error
from research_panel_mcp.tools.waiting import wait_for_run

RUN_SECTIONS: tuple[str, ...] = (
    "params",
    "source_statuses",
    "degradation",
    "serp",
    "competitors_analysis",
    "keywords",
    "missed_keywords",
    "related",
    "own",
    "recommendation",
)


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach run tools to the MCP server."""

    @mcp.tool()
    async def list_runs(
        project_id: int,
        kind: RunKind | None = None,
        limit: Annotated[int, Field(ge=1, le=200)] = 20,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        """Вернуть прогоны проекта, сначала новые.

        Вызывай, чтобы найти run_id для get_run, wait_run или retry_run.
        kind фильтрует research и monitoring, limit/offset листают историю.
        """
        with domain_errors():
            async with runtime.services() as services:
                runs = await services.runs.list_runs(project_id, kind=kind, limit=limit, offset=offset)
        cards: list[dict[str, Any]] = [run.model_dump(mode="json") for run in runs]
        return cards

    @mcp.tool()
    async def get_run(
        run_id: int,
        sections: list[str] | None = None,
        limit: Annotated[int, Field(ge=1, le=500)] = 50,
    ) -> dict[str, Any]:
        """Вернуть прогон с данными снимка и последней рекомендацией.

        sections — подмножество params, source_statuses, degradation, serp,
        competitors_analysis, keywords, missed_keywords, related, own,
        recommendation; без него возвращаются все секции. Каждый список
        обрезается до limit, а поле truncated показывает, сколько записей
        осталось за границей — вызывай get_research_report для компактной
        выжимки или запроси нужную секцию отдельно.
        """
        selected = _select_sections(sections)
        with domain_errors():
            async with runtime.services() as services:
                detail = await services.runs.get_detail(run_id)
        dumped = detail.model_dump(mode="json")
        response: dict[str, Any] = run_summary(detail).model_dump(mode="json")
        truncated: dict[str, int] = {}
        if "params" in selected:
            response["params"] = dumped["params"]
        if "source_statuses" in selected:
            response["source_statuses"] = dumped["source_statuses"]
        if "degradation" in selected:
            response["degradation"] = dumped["degradation"]
        if "serp" in selected:
            response["serp"], omitted = _take(dumped["serp"], limit)
            _note(truncated, "serp", omitted)
        if "competitors_analysis" in selected:
            competitors, omitted = _take(dumped["competitors_analysis"], limit)
            response["competitors_analysis"] = [
                _limit_keywords(entry, limit, truncated) for entry in competitors
            ]
            _note(truncated, "competitors_analysis", omitted)
        if "keywords" in selected:
            response["keywords"], omitted = _take(dumped["keywords"], limit)
            _note(truncated, "keywords", omitted)
        if "missed_keywords" in selected:
            response["missed_keywords"], omitted = _take(dumped["missed_keywords"], limit)
            _note(truncated, "missed_keywords", omitted)
        if "related" in selected:
            response["related"] = _limit_related(dumped["related"], limit, truncated)
        if "own" in selected:
            response["own"] = dumped["own"]
        if "recommendation" in selected:
            response["recommendation"] = _limit_recommendation(dumped["recommendation"], limit, truncated)
        response["truncated"] = truncated
        return response

    @mcp.tool()
    async def wait_run(
        run_id: int,
        timeout_seconds: int = 120,
        poll_seconds: int = 2,
    ) -> dict[str, Any]:
        """Дождаться завершения прогона (success, partial или error).

        Возвращает карточку прогона и timed_out: true, если за timeout_seconds
        прогон ещё идёт. timeout_seconds ограничен 900, poll_seconds — не
        меньше 1. Вызывай после start_research, если источник отвечает долго.
        """
        with domain_errors():
            summary, timed_out = await wait_for_run(
                runtime,
                run_id,
                timeout_seconds=timeout_seconds,
                poll_seconds=poll_seconds,
            )
        payload: dict[str, Any] = summary.model_dump(mode="json")
        payload["timed_out"] = timed_out
        return payload


def _select_sections(sections: list[str] | None) -> frozenset[str]:
    if sections is None:
        return frozenset(RUN_SECTIONS)
    unknown = sorted(set(sections) - set(RUN_SECTIONS))
    if unknown:
        raise validation_error(f"неизвестные секции: {', '.join(unknown)}")
    return frozenset(sections)


def _take(values: list[Any], limit: int) -> tuple[list[Any], int]:
    if len(values) <= limit:
        return values, 0
    return values[:limit], len(values) - limit


def _note(truncated: dict[str, int], name: str, omitted: int) -> None:
    if omitted > 0:
        truncated[name] = truncated.get(name, 0) + omitted


def _limit_keywords(entry: Any, limit: int, truncated: dict[str, int]) -> dict[str, Any]:
    result = dict(entry)
    keywords, omitted = _take(list(result.get("keywords") or []), limit)
    result["keywords"] = keywords
    _note(truncated, "competitor_keywords", omitted)
    return result


def _limit_related(related: Any, limit: int, truncated: dict[str, int]) -> dict[str, Any]:
    result = dict(related)
    for field in ("questions", "searches", "suggestions"):
        result[field], omitted = _take(list(result.get(field) or []), limit)
        _note(truncated, f"related_{field}", omitted)
    return result


def _limit_recommendation(
    recommendation: Any,
    limit: int,
    truncated: dict[str, int],
) -> dict[str, Any] | None:
    if recommendation is None:
        return None
    result = dict(recommendation)
    insights, omitted = _take(list(result.get("competitor_insights") or []), limit)
    result["competitor_insights"] = insights
    _note(truncated, "competitor_insights", omitted)
    return result
