from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from typing import Any

from research_panel.services.analysis import keyword_norm
from research_panel.services.degradation import parse_degradation

from .clusters import (
    build_clusters,
)
from .coverage import (
    build_coverage_matrix,
    build_serp_patterns,
)
from .excluded import (
    _sample_excluded,
)
from .gaps import (
    build_gaps,
)
from .intent import (
    _brand_tokens,
    detect_intent,
)
from .models import (
    AnalysisKeyword,
    AnalysisResult,
    _KeywordRow,
    _TopicContext,
)
from .opportunities import (
    _build_opportunities,
    _pipeline_stages,
)
from .scoring import (
    _priority_reason,
    keyword_priority,
)
from .selection import (
    _collect_rows,
    _select_rows,
)
from .semrush import (
    SemrushInsights,
    attach_cluster_pages,
    build_quick_wins,
    gap_keyword_rows,
    merge_gap_insights,
)
from .snapshot import (
    _as_int,
    _as_str,
    _competitor_domains,
    _snapshot_query,
)
from .summary import (
    _build_summary,
)
from .text import (
    _relevance_stems,
    _volume,
    is_long_tail,
)
from .topic import (
    _relevance,
    _serp_intent_hint,
    _topic_anchor,
    _topic_context,
    _topic_fit,
)


def build_analysis(
    data: Mapping[str, Any],
    *,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    serp_insights: Sequence[Mapping[str, Any]] | None = None,
    semrush: SemrushInsights | None = None,
) -> AnalysisResult:
    """Собрать анализ из данных снимка без обращения к базе и внешним сервисам."""
    query = _snapshot_query(data)
    own = data.get("own")
    own_entry: Mapping[str, Any] = own if isinstance(own, Mapping) else {}
    own_domain = _as_str(own_entry.get("domain"))
    own_position = _as_int(own_entry.get("position"))
    competitors = _competitor_domains(data, own_domain)
    brands = _brand_tokens(competitors)
    context = _topic_context(data, query=query, own_domain=own_domain)
    rows = _apply_keyword_metrics(_select_rows(_collect_rows(data)), keyword_metrics)
    analysed = [_analyse_keyword(row, context=context, competitor_total=len(competitors)) for row in rows]
    if semrush:
        known = {keyword_norm(item.keyword) for item in analysed}
        for row in gap_keyword_rows(semrush, known):
            item = _analyse_keyword(row, context=context, competitor_total=len(competitors))
            if item.topic_fit == "core":
                analysed.append(item)
    patterns_data: Mapping[str, Any] = data
    combined_serp = list(serp_insights or [])
    if semrush:
        combined_serp.extend(
            payload for payload in semrush.get("serp_results", []) if isinstance(payload, Mapping)
        )
    if combined_serp:
        patterns_data = {**data, "serp_insights": combined_serp}
    relevant = sorted(
        (item for item in analysed if item.topic_fit == "core"),
        key=lambda item: (-item.priority_score, -_volume(item.volume), keyword_norm(item.keyword)),
    )
    adjacent = sorted(
        (item for item in analysed if item.topic_fit == "adjacent"),
        key=lambda item: (-item.priority_score, -_volume(item.volume), keyword_norm(item.keyword)),
    )
    excluded = sorted(
        (item for item in analysed if item.topic_fit == "off"),
        key=lambda item: (-_volume(item.volume), item.relevance, keyword_norm(item.keyword)),
    )
    excluded_sample, excluded_by_reason = _sample_excluded(excluded, context=context)
    gaps = build_gaps(relevant)
    if semrush:
        gaps = merge_gap_insights(gaps, relevant, semrush)
    clusters = build_clusters(relevant)
    if semrush:
        clusters = attach_cluster_pages(clusters, semrush, own_domain)
    quick_wins = build_quick_wins(semrush, relevant, keyword_metrics)
    opportunities = _build_opportunities(relevant, data=data)
    return AnalysisResult(
        query=query,
        own_domain=own_domain,
        own_position=own_position,
        competitors=competitors,
        keywords=[*relevant, *adjacent],
        excluded_keywords=excluded_sample,
        opportunities=opportunities,
        pipeline=_pipeline_stages(data),
        gaps=gaps,
        clusters=clusters,
        coverage_matrix=build_coverage_matrix(relevant, own_domain=own_domain),
        serp_patterns=build_serp_patterns(patterns_data, query=query),
        summary=_build_summary(
            keywords=relevant,
            gaps=gaps,
            clusters=clusters,
            competitors=competitors,
            query=query,
            excluded_count=len(excluded),
            excluded_by_reason=excluded_by_reason,
            adjacent_count=len(adjacent),
            untapped_count=len(opportunities),
            brands=brands,
        ),
        degradation=parse_degradation(data.get("degradation")),
        quick_wins=quick_wins,
    )


def _apply_keyword_metrics(
    rows: list[_KeywordRow],
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None,
) -> list[_KeywordRow]:
    if not keyword_metrics:
        return rows
    result: list[_KeywordRow] = []
    for row in rows:
        metric = keyword_metrics.get(keyword_norm(row.keyword))
        if metric is None:
            result.append(row)
            continue
        difficulty = row.difficulty
        if difficulty is None:
            difficulty = _as_int(metric.get("difficulty", metric.get("keyword_difficulty")))
        volume = row.volume
        if volume is None:
            volume = _as_int(metric.get("search_volume", metric.get("volume")))
        result.append(
            replace(
                row,
                volume=volume,
                difficulty=difficulty,
                cpc=row.cpc if row.cpc is not None else _as_float_metric(metric.get("cpc")),
                intents=_merge_metric_terms(row.intents, metric.get("intents")),
                serp_features=_merge_metric_terms(row.serp_features, metric.get("serp_features")),
                trends=row.trends or _metric_ints(metric.get("trends")),
            )
        )
    return result


def _as_float_metric(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _merge_metric_terms(current: list[str], value: Any) -> list[str]:
    result = list(current)
    if not isinstance(value, list | tuple):
        return result
    for item in value:
        text = _as_str(item)
        if text is not None and text.casefold() not in {term.casefold() for term in result}:
            result.append(text.casefold())
    return result


def _metric_ints(value: Any) -> list[int]:
    if not isinstance(value, list | tuple):
        return []
    result: list[int] = []
    for item in value:
        parsed = _as_int(item)
        if parsed is not None:
            result.append(parsed)
    return result


def to_analysis_payload(result: AnalysisResult) -> dict[str, Any]:
    """Сериализовать анализ для хранения в JSONB снимка."""
    return asdict(result)


def _analyse_keyword(
    row: _KeywordRow,
    *,
    context: _TopicContext,
    competitor_total: int,
) -> AnalysisKeyword:
    positions = [position for position in row.coverage.values() if position is not None]
    best = min(positions) if positions else None
    competitors_count = len(row.coverage)
    relevance = round(_relevance(row.keyword, competitors_count=competitors_count, context=context), 3)
    normalized = keyword_norm(row.keyword)
    stems = _relevance_stems(row.keyword)
    fit = _topic_fit(relevance=relevance, stems=stems, normalized=normalized, context=context)
    intent = detect_intent(
        row.keyword,
        brands=context.brands,
        serp_hint=_serp_intent_hint(row.keyword, context),
    )
    score, priority = keyword_priority(
        volume=row.volume,
        difficulty=row.difficulty,
        competitors_count=competitors_count,
        competitor_total=competitor_total,
        best_competitor_position=best,
        own_position=row.own_position,
        relevance=relevance if fit != "off" else 0.0,
        topic_anchor=_topic_anchor(row.keyword, context),
    )
    return AnalysisKeyword(
        keyword=row.keyword,
        volume=row.volume,
        difficulty=row.difficulty,
        cpc=row.cpc,
        competition=row.competition,
        sources=list(row.sources),
        intent=intent,
        is_long_tail=is_long_tail(row.keyword, row.volume),
        competitors_count=competitors_count,
        coverage=dict(sorted(row.coverage.items())),
        own_position=row.own_position,
        relevance=relevance,
        is_relevant=fit == "core",
        topic_fit=fit,
        priority_score=score,
        priority=priority,
        reason=_priority_reason(
            volume=row.volume,
            competitors_count=competitors_count,
            competitor_total=competitor_total,
            best=best,
            own_position=row.own_position,
            priority=priority,
            relevance=relevance,
            topic_fit=fit,
        ),
        intents=list(row.intents),
        position_previous=row.position_previous,
        traffic=row.traffic,
        serp_features=list(row.serp_features),
        trends=list(row.trends),
    )
