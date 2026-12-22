"""Deterministic keyword analysis of a research run."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.schemas.analysis import GapType, Intent, PageType, Priority, RunAnalysis

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error

ANALYSIS_SECTIONS: tuple[str, ...] = (
    "keywords",
    "gaps",
    "clusters",
    "opportunities",
    "pipeline",
    "coverage_matrix",
    "serp_patterns",
    "summary",
    "quick_wins",
)
META_FIELDS: tuple[str, ...] = ("query", "own_domain", "own_position", "competitors")


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach keyword analysis tools to the MCP server."""

    @mcp.tool()
    async def get_run_analysis(
        run_id: int,
        sections: Annotated[
            list[str] | None,
            Field(
                description="Секции анализа: keywords, gaps, clusters, coverage_matrix, "
                "serp_patterns, summary, quick_wins. Без значения возвращаются все.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=500, description="Максимум строк в каждом списке и матрице."),
        ] = 50,
    ) -> dict[str, Any]:
        """Вернуть детерминированный анализ ключей по снимку прогона.

        Анализ строится из снимка без обращения к внешним сервисам: ключи с
        интентом, покрытием конкурентами и приоритетом, разрывы с конкурентами,
        кластеры под страницы, свободный спрос (opportunities), этапы сборки
        (pipeline), матрица покрытия, закономерности топ-10 и сводка. Поле
        degradation перечисляет источники, которых не хватило, и потерянные
        метрики. sections сужает ответ до нужных блоков, limit обрезает строки;
        счётчики пропущенного лежат в truncated. Вызывай после wait_run, чтобы получить
        готовый план работ вместо сырых данных get_run.
        """
        selected = _select_sections(sections)
        with domain_errors():
            analysis = await _load_analysis(runtime, run_id)
        dumped = analysis.model_dump(mode="json")
        payload: dict[str, Any] = {"run_id": run_id}
        payload.update({field: dumped[field] for field in META_FIELDS})
        payload["degradation"] = dumped.get("degradation")
        truncated: dict[str, int] = {}
        if "keywords" in selected:
            payload["keywords"], omitted = _take(dumped["keywords"], limit)
            _note(truncated, "keywords", omitted)
        if "gaps" in selected:
            payload["gaps"], omitted = _take(dumped["gaps"], limit)
            _note(truncated, "gaps", omitted)
        if "clusters" in selected:
            payload["clusters"] = [
                _limit_cluster(cluster, limit, truncated) for cluster in dumped["clusters"][:limit]
            ]
            _note(truncated, "clusters", max(0, len(dumped["clusters"]) - limit))
        if "opportunities" in selected:
            opportunities = dumped.get("opportunities") or []
            payload["opportunities"], omitted = _take(opportunities, limit)
            _note(truncated, "opportunities", omitted)
        if "pipeline" in selected:
            pipeline = dumped.get("pipeline") or []
            payload["pipeline"], omitted = _take(pipeline, limit)
            _note(truncated, "pipeline", omitted)
        if "coverage_matrix" in selected:
            payload["coverage_matrix"] = _limit_matrix(dumped["coverage_matrix"], limit, truncated)
        if "serp_patterns" in selected:
            payload["serp_patterns"] = dumped["serp_patterns"]
        if "summary" in selected:
            payload["summary"] = dumped["summary"]
        if "quick_wins" in selected:
            quick_wins = dumped.get("quick_wins") or []
            payload["quick_wins"], omitted = _take(quick_wins, limit)
            _note(truncated, "quick_wins", omitted)
        payload["truncated"] = truncated
        return payload

    @mcp.tool()
    async def list_keyword_gaps(
        run_id: int,
        priority: Annotated[
            Priority | None,
            Field(description="Фильтр по группе приоритета: high, medium или low."),
        ] = None,
        gap_type: Annotated[
            GapType | None,
            Field(
                description="Тип разрыва: missing — сайта нет в выдаче, weak — ниже топ-10, "
                "strong — в топ-10, но ниже лидера.",
            ),
        ] = None,
        intent: Annotated[
            Intent | None,
            Field(
                description="Фильтр по интенту ключа: commercial, transactional, "
                "informational или navigational.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=200, description="Сколько разрывов вернуть за вызов."),
        ] = 50,
    ) -> dict[str, Any]:
        """Показать ключи, где конкуренты ранжируются, а наш сайт отстаёт.

        Отдаёт разрывы из анализа прогона по убыванию приоритета с причиной и
        позициями. Фильтруй по priority, gap_type и intent, чтобы выбрать
        первую очередь работ; total — сколько разрывов прошло фильтры, items
        обрезаны до limit. Вызывай после get_run_analysis или сразу для
        списка задач контент-плана.
        """
        with domain_errors():
            analysis = await _load_analysis(runtime, run_id)
        intents = {item.keyword: item.intent for item in analysis.keywords}
        gaps = [
            gap
            for gap in analysis.gaps
            if (priority is None or gap.priority == priority)
            and (gap_type is None or gap.gap_type == gap_type)
            and (intent is None or intents.get(gap.keyword) == intent)
        ]
        payload: dict[str, Any] = {
            "run_id": run_id,
            "total": len(gaps),
            "items": [gap.model_dump(mode="json") for gap in gaps[:limit]],
        }
        return payload

    @mcp.tool()
    async def list_keyword_clusters(
        run_id: int,
        min_priority: Annotated[
            float | None,
            Field(ge=0, le=100, description="Минимальный средний приоритет кластера (0–100)."),
        ] = None,
        page_type: Annotated[
            PageType | None,
            Field(
                description="Тип страницы: landing, service, category, article или faq.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=100, description="Сколько кластеров вернуть за вызов."),
        ] = 20,
    ) -> dict[str, Any]:
        """Сгруппировать ключи прогона в кластеры под отдельные страницы.

        Каждый кластер содержит главный ключ, суммарный спрос, интент,
        рекомендуемый тип страницы, средний приоритет и ключи. Фильтруй по
        min_priority и page_type; total — кластеров после фильтров, items
        обрезаны до limit. Вызывай перед сборкой контент-плана страниц.
        """
        with domain_errors():
            analysis = await _load_analysis(runtime, run_id)
        clusters = [
            cluster
            for cluster in analysis.clusters
            if (min_priority is None or cluster.avg_priority >= min_priority)
            and (page_type is None or cluster.page_type == page_type)
        ]
        payload: dict[str, Any] = {
            "run_id": run_id,
            "total": len(clusters),
            "items": [cluster.model_dump(mode="json") for cluster in clusters[:limit]],
        }
        return payload

    @mcp.tool()
    async def get_run_opportunities(
        run_id: int,
        limit: Annotated[
            int,
            Field(ge=1, le=200, description="Сколько запросов вернуть за вызов."),
        ] = 30,
        min_volume: Annotated[
            int,
            Field(ge=0, description="Минимальная частотность запроса в месяц."),
        ] = 0,
        intent: Annotated[
            Intent | None,
            Field(
                description="Фильтр по интенту: commercial, transactional, informational или navigational.",
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Показать свободный спрос, который не закрыт конкурентами и выдачей.

        Opportunity — это ключ со спросом, которого нет ни у конкурентов в
        снимке, ни у нашего сайта в выдаче: под него ещё нет страницы, и его
        стоит забрать первым. Инструмент сортирует по priority_score, отдаёт
        частотность, интент, источники и причину, фильтрует по min_volume и
        intent; total — сколько запросов прошло фильтры, items обрезаны до
        limit. Вызывай вместе с list_keyword_gaps перед контент-планом.
        """
        with domain_errors():
            analysis = await _load_analysis(runtime, run_id)
        opportunities = [
            item
            for item in analysis.opportunities
            if (item.volume or 0) >= min_volume and (intent is None or item.intent == intent)
        ]
        opportunities.sort(
            key=lambda item: (-item.priority_score, -(item.volume or 0), item.keyword.casefold())
        )
        payload: dict[str, Any] = {
            "run_id": run_id,
            "total": len(opportunities),
            "items": [item.model_dump(mode="json") for item in opportunities[:limit]],
        }
        return payload


async def _load_analysis(runtime: ToolRuntime, run_id: int) -> RunAnalysis:
    async with runtime.services() as services:
        return await services.runs.get_analysis(run_id)


def _select_sections(sections: list[str] | None) -> frozenset[str]:
    if sections is None:
        return frozenset(ANALYSIS_SECTIONS)
    unknown = sorted(set(sections) - set(ANALYSIS_SECTIONS))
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


def _limit_cluster(cluster: Any, limit: int, truncated: dict[str, int]) -> dict[str, Any]:
    result = dict(cluster)
    keywords, omitted = _take(list(result.get("keywords") or []), limit)
    result["keywords"] = keywords
    _note(truncated, "cluster_keywords", omitted)
    return result


def _limit_matrix(matrix: Any, limit: int, truncated: dict[str, int]) -> dict[str, Any]:
    result = dict(matrix)
    rows, omitted = _take(list(result.get("rows") or []), limit)
    result["rows"] = rows
    result["keywords"] = list(result.get("keywords") or [])[: len(rows)]
    _note(truncated, "coverage_rows", omitted)
    return result
