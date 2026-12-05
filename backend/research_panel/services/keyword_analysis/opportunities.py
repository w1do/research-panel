from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from research_panel.services.analysis import keyword_norm

from .constants import (
    DEMAND_SOURCES,
    OPPORTUNITIES_LIMIT,
    UNTAPPED_MIN_VOLUME,
)
from .models import (
    AnalysisKeyword,
    AnalysisOpportunity,
    PipelineStage,
)
from .snapshot import (
    _as_int,
    _as_str,
    _mapping_list,
    _snapshot_query,
    _string_list,
)
from .text import (
    _volume,
)


def _build_opportunities(
    keywords: Sequence[AnalysisKeyword],
    *,
    data: Mapping[str, Any],
) -> list[AnalysisOpportunity]:
    """Найти спрос, который не покрыт ни конкурентами, ни своей выдачей."""
    searched = _searched_queries(data)
    sources = _demand_sources(data)
    found: list[AnalysisOpportunity] = []
    for item in keywords:
        volume = item.volume if (item.volume or 0) > 0 else None
        has_demand = bool(DEMAND_SOURCES.intersection(item.sources))
        if volume is not None and volume < UNTAPPED_MIN_VOLUME:
            continue
        if volume is None and not has_demand:
            continue
        if item.competitors_count or item.own_position is not None:
            continue
        normalized = keyword_norm(item.keyword)
        if normalized in searched:
            continue
        found.append(
            AnalysisOpportunity(
                keyword=item.keyword,
                volume=volume,
                difficulty=item.difficulty,
                cpc=item.cpc,
                competition=item.competition,
                relevance=item.relevance,
                intent=item.intent,
                priority=item.priority,
                priority_score=item.priority_score,
                sources=sources.get(normalized, list(item.sources)),
                reason=_opportunity_reason(volume),
            )
        )
    found.sort(
        key=lambda item: (
            item.volume is None,
            -_volume(item.volume),
            -item.relevance,
            keyword_norm(item.keyword),
        )
    )
    return found[:OPPORTUNITIES_LIMIT]


def _opportunity_reason(volume: int | None) -> str:
    if volume is None:
        return (
            "Спрос подтверждён подсказками и связанными запросами выдачи, точная частотность неизвестна; "
            "никто из конкурентов фразу не покрывает, сайта нет в выдаче"
        )
    return (
        f"Спрос {volume} в месяц, никто из конкурентов не покрывает, "
        "сайта нет в выдаче — запрос не закрыт ни одной страницей"
    )


def _searched_queries(data: Mapping[str, Any]) -> set[str]:
    serp = data.get("serp")
    payload: Mapping[str, Any] = serp if isinstance(serp, Mapping) else {}
    queries = {keyword_norm(query) for query in _string_list(payload.get("queries"))}
    query = _snapshot_query(data)
    if query:
        queries.add(keyword_norm(query))
    return {query for query in queries if query}


def _demand_sources(data: Mapping[str, Any]) -> dict[str, list[str]]:
    sources: dict[str, list[str]] = {}
    for item in _mapping_list(data.get("demand")):
        keyword = _as_str(item.get("keyword"))
        source = _as_str(item.get("source"))
        if not keyword:
            continue
        normalized = keyword_norm(keyword)
        bucket = sources.setdefault(normalized, [])
        if source and source not in bucket:
            bucket.append(source)
    return sources


def _pipeline_stages(data: Mapping[str, Any]) -> list[PipelineStage]:
    stages: list[PipelineStage] = []
    for item in _mapping_list(data.get("pipeline")):
        name = _as_str(item.get("name"))
        if not name:
            continue
        stages.append(
            PipelineStage(
                name=name,
                source=_as_str(item.get("source")) or "",
                status=_as_str(item.get("status")) or "unknown",
                items=_as_int(item.get("items")) or 0,
                duration_ms=_as_int(item.get("duration_ms")) or 0,
                notes=_as_str(item.get("notes")),
            )
        )
    return stages
