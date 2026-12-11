"""Compact research report for an agent that builds an SEO page."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.schemas.run import (
    CompetitorAnalysisRead,
    RecommendationRead,
    RunDetail,
)
from research_panel.schemas.run import KeywordUnionRead as UnionRow

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, run_summary

DEFAULT_REPORT_TOP = 10
MISSED_KINDS = ("missed", "tail", "gap")


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach the report tool to the MCP server."""

    @mcp.tool()
    async def get_research_report(
        run_id: int,
        top: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> dict[str, Any]:
        """Собрать компактный отчёт по завершённому прогону.

        Для агента, который пишет страницу: запрос и регион, top выдачи,
        разбор конкурентов с ключами и предложениями по мета-тегам, объединение
        ключей конкурентов по частотности, упущенные ключи/хвосты/gap, related,
        наш сайт и рекомендация LLM. top ограничивает списки выдачи и ключей.
        Вызывай после wait_run или вместо мегабайтного get_run.
        """
        with domain_errors():
            async with runtime.services() as services:
                detail = await services.runs.get_detail(run_id)
        return build_report(detail, top=top)


def build_report(detail: RunDetail, *, top: int) -> dict[str, Any]:
    """Build the bounded report payload from a run detail."""
    params = detail.params
    region = params.get("region") if isinstance(params.get("region"), dict) else {}
    return {
        "run": run_summary(detail).model_dump(mode="json"),
        "project_id": detail.project_id,
        "query": detail.query_text,
        "region": region,
        "engine": params.get("engine"),
        "device": params.get("device"),
        "status": detail.status.value,
        "error": detail.error,
        "degradation": detail.degradation.model_dump(mode="json"),
        "serp": [_serp_row(row) for row in detail.serp[:top]],
        "competitors": [_competitor(entry, top) for entry in detail.competitors_analysis],
        "keywords": [_union_row(row) for row in _top_keywords(detail.keywords, top)],
        "missed_keywords": _missed(detail, top),
        "related": detail.related.model_dump(mode="json"),
        "own": _competitor(detail.own, top) if detail.own is not None else None,
        "recommendation": _recommendation(detail.recommendation),
    }


def _serp_row(row: Any) -> dict[str, Any]:
    return {
        "position": row.position,
        "domain": row.domain,
        "url": row.url,
        "title": row.title,
        "description": row.description,
    }


def _competitor(entry: CompetitorAnalysisRead, top: int) -> dict[str, Any]:
    return {
        "domain": entry.domain,
        "url": entry.url,
        "position": entry.position,
        "in_serp": entry.in_serp,
        "is_registry": entry.is_registry,
        "title": entry.meta_title or entry.title,
        "title_length": entry.title_length,
        "description": entry.meta_description or entry.description,
        "description_length": entry.description_length,
        "h1": entry.h1,
        "keywords_count": entry.keywords_count,
        "traffic": entry.traffic,
        "keywords": [
            {"keyword": item.keyword, "volume": item.volume, "position": item.position}
            for item in entry.keywords[:top]
        ],
        "title_suggestion": entry.title_suggestion,
        "description_suggestion": entry.description_suggestion,
        "insight": entry.insight,
    }


def _top_keywords(rows: list[UnionRow], top: int) -> list[UnionRow]:
    ordered = sorted(
        rows,
        key=lambda row: (-row.competitors_count, -(row.volume or 0), row.keyword.casefold()),
    )
    return ordered[:top]


def _union_row(row: UnionRow) -> dict[str, Any]:
    return {
        "keyword": row.keyword,
        "volume": row.volume,
        "competitors_count": row.competitors_count,
        "best_position": row.best_position,
        "covered_by": [covered.domain for covered in row.covered_by],
    }


def _missed(detail: RunDetail, top: int) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {kind: [] for kind in MISSED_KINDS}
    totals: dict[str, int] = {kind: 0 for kind in MISSED_KINDS}
    for row in detail.missed_keywords:
        if row.kind not in groups:
            continue
        totals[row.kind] += 1
        if len(groups[row.kind]) >= top:
            continue
        groups[row.kind].append(
            {
                "keyword": row.keyword,
                "volume": row.volume,
                "source": row.source,
                "covered_by": row.covered_by,
            }
        )
    return {"totals": totals, **groups}


def _recommendation(recommendation: RecommendationRead | None) -> dict[str, Any] | None:
    if recommendation is None:
        return None
    return {
        "id": recommendation.id,
        "status": recommendation.status.value,
        "model": recommendation.model,
        "error": recommendation.error,
        "error_code": recommendation.error_code,
        "title": recommendation.title,
        "description": recommendation.description,
        "h1": recommendation.h1,
        "summary": recommendation.summary,
        "content_plan": recommendation.content_plan,
        "competitor_insights": [
            insight.model_dump(mode="json") for insight in recommendation.competitor_insights
        ],
        "keyword_strategy": (
            recommendation.keyword_strategy.model_dump(mode="json")
            if recommendation.keyword_strategy is not None
            else None
        ),
        "cluster_plan": [item.model_dump(mode="json") for item in recommendation.cluster_plan],
        "quick_wins": list(recommendation.quick_wins),
        "opportunity_plan": recommendation.model_dump(mode="json").get("opportunity_plan") or [],
    }
