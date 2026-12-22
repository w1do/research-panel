"""View builders for runs: summaries and full details."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast, get_args

from pydantic import ValidationError

from research_panel.core.logging import get_logger
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.schemas.analysis import RunAnalysis
from research_panel.schemas.run import (
    CompetitorAnalysisRead,
    CompetitorInsightRead,
    CoveredDomainRead,
    DegradationRead,
    DegradedSourceRead,
    DomainKeywordRead,
    KeywordUnionRead,
    MissedKeywordRead,
    RecommendationRead,
    RelatedRead,
    RunDetail,
    RunSummary,
    SerpRowRead,
    SourceStatusRead,
)
from research_panel.services.degradation import parse_degradation
from research_panel.services.keyword_analysis import build_analysis, to_analysis_payload

logger = get_logger(__name__)


def to_run_summary(run: Run, query_text: str | None) -> RunSummary:
    """Build a short run representation."""
    return RunSummary(
        id=run.id,
        project_id=run.project_id,
        kind=run.kind,
        status=run.status,
        query_id=run.query_id,
        query_text=query_text,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error=run.error,
        parent_run_id=run.parent_run_id,
        triggered_by=run.triggered_by,
    )


def to_recommendation_read(recommendation: Recommendation) -> RecommendationRead:
    """Build a recommendation view from a stored record."""
    payload = recommendation.payload or {}
    return RecommendationRead(
        id=recommendation.id,
        status=recommendation.status,
        model=recommendation.model,
        error=recommendation.error,
        error_code=recommendation.error_code or _error_code_from_message(recommendation.error),
        title=_as_str(payload.get("title")),
        description=_as_str(payload.get("description")),
        h1=_as_str(payload.get("h1")),
        summary=_as_str(payload.get("summary")),
        content_plan=payload.get("content_plan") if isinstance(payload.get("content_plan"), dict) else None,
        keyword_strategy=payload.get("keyword_strategy")
        if isinstance(payload.get("keyword_strategy"), Mapping)
        else None,
        cluster_plan=payload.get("cluster_plan") or [],
        quick_wins=[str(item) for item in payload.get("quick_wins") or []],
        opportunity_plan=payload.get("opportunity_plan") or [],
        competitor_insights=[
            CompetitorInsightRead(
                domain=str(item.get("domain") or ""),
                strengths=str(item.get("strengths") or ""),
                weaknesses=str(item.get("weaknesses") or ""),
                take=_as_str(item.get("take")),
                avoid=_as_str(item.get("avoid")),
                title_suggestion=_as_str(item.get("title_suggestion")),
                description_suggestion=_as_str(item.get("description_suggestion")),
            )
            for item in payload.get("competitor_insights") or []
            if isinstance(item, Mapping)
        ],
        created_at=recommendation.created_at,
    )


def insights_by_domain(recommendation: Recommendation | None) -> dict[str, CompetitorInsightRead]:
    """Map competitor insights of a successful recommendation by domain."""
    if recommendation is None or not recommendation.payload:
        return {}
    result: dict[str, CompetitorInsightRead] = {}
    for item in recommendation.payload.get("competitor_insights") or []:
        if not isinstance(item, Mapping) or not item.get("domain"):
            continue
        domain = str(item["domain"]).casefold()
        result[domain] = CompetitorInsightRead(
            domain=str(item["domain"]),
            strengths=str(item.get("strengths") or ""),
            weaknesses=str(item.get("weaknesses") or ""),
            title_suggestion=_as_str(item.get("title_suggestion")),
            description_suggestion=_as_str(item.get("description_suggestion")),
        )
    return result


def to_run_analysis(
    data: Mapping[str, Any],
    *,
    query_fallback: str | None = None,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    serp_insights: Sequence[Mapping[str, Any]] | None = None,
    semrush: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> RunAnalysis:
    """Build the analysis view, recomputing it for snapshots without a stored copy."""
    stored = data.get("analysis")
    analysis: RunAnalysis | None = None
    if isinstance(stored, Mapping) and not keyword_metrics and not serp_insights and not semrush:
        try:
            analysis = RunAnalysis.model_validate(dict(stored))
        except ValidationError:
            logger.warning("stored snapshot analysis is invalid, recomputing")
    if analysis is None:
        analysis = RunAnalysis.model_validate(
            to_analysis_payload(
                build_analysis(
                    data,
                    keyword_metrics=keyword_metrics,
                    serp_insights=serp_insights,
                    semrush=semrush,
                )
            )
        )
    if analysis.query is None and query_fallback:
        return analysis.model_copy(update={"query": query_fallback})
    return analysis


def to_run_detail(
    run: Run,
    query_text: str | None,
    snapshot: Snapshot | None,
    recommendation: Recommendation | None,
    recommendations_count: int,
    insights: Mapping[str, CompetitorInsightRead] | None = None,
) -> RunDetail:
    """Build a full run detail from its snapshot and recommendation."""
    summary = to_run_summary(run, query_text)
    data: dict[str, Any] = snapshot.data if snapshot is not None else {}
    source_statuses = _source_statuses(snapshot)
    own_domain = _own_domain(data)
    competitor_domains = {
        str(entry.get("domain")) for entry in data.get("competitors") or [] if entry.get("domain")
    }
    serp = [
        SerpRowRead(
            position=int(item.get("position") or 0),
            url=str(item.get("url") or ""),
            domain=str(item.get("domain") or ""),
            title=str(item.get("title") or ""),
            description=str(item.get("description") or ""),
            is_competitor=str(item.get("domain") or "") in competitor_domains,
            is_own=bool(own_domain) and str(item.get("domain") or "") == own_domain,
        )
        for item in (data.get("serp") or {}).get("organic") or []
    ]
    insight_map = insights or {}
    competitors = [_competitor(entry, insight_map) for entry in data.get("competitors") or []]
    own_entry = data.get("own")
    own = _competitor(own_entry, insight_map) if isinstance(own_entry, Mapping) else None
    keywords = [
        KeywordUnionRead(
            keyword=str(item.get("keyword") or ""),
            volume=item.get("volume"),
            competitors_count=int(item.get("competitors_count") or 0),
            best_position=item.get("best_position"),
            covered_by=[
                CoveredDomainRead(domain=str(covered.get("domain") or ""), position=covered.get("position"))
                for covered in item.get("covered_by") or []
                if isinstance(covered, Mapping)
            ],
            difficulty=_as_int(item.get("difficulty")),
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            results=_as_int(item.get("results")),
            serp_intent=_as_str(item.get("serp_intent")),
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            position_change=_as_int(item.get("position_change")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
            traffic=_as_float(item.get("traffic")),
            paa=_as_bool(item.get("paa")),
            ai_overview=_as_bool(item.get("ai_overview")),
        )
        for item in data.get("keywords_union") or []
    ]
    related_payload = data.get("related") or {}
    related = RelatedRead(
        questions=[str(value) for value in related_payload.get("questions") or []],
        searches=[str(value) for value in related_payload.get("searches") or []],
        suggestions=[str(value) for value in related_payload.get("suggestions") or []],
        questions_source=_as_str(related_payload.get("questions_source")),
    )
    missed = [
        MissedKeywordRead(
            keyword=str(item.get("keyword") or ""),
            volume=item.get("volume"),
            source=str(item.get("source") or ""),
            covered_by=[str(domain) for domain in item.get("covered_by") or []],
            kind=_literal_or_default(
                item.get("kind"),
                Literal["missed", "tail", "gap"],
                "missed",
            ),
            difficulty=_as_int(item.get("difficulty")),
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            results=_as_int(item.get("results")),
            serp_intent=_as_str(item.get("serp_intent")),
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            position_change=_as_int(item.get("position_change")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
            traffic=_as_float(item.get("traffic")),
            paa=_as_bool(item.get("paa")),
            ai_overview=_as_bool(item.get("ai_overview")),
        )
        for item in data.get("missed") or []
    ]
    return RunDetail(
        **summary.model_dump(),
        params=data.get("params") or {},
        source_statuses=source_statuses,
        degradation=_degradation(data),
        serp=serp,
        competitors_analysis=competitors,
        keywords=keywords,
        missed_keywords=missed,
        related=related,
        own=own,
        recommendation=to_recommendation_read(recommendation) if recommendation else None,
        recommendations_count=recommendations_count,
    )


def _competitor(
    entry: Mapping[str, Any],
    insights: Mapping[str, CompetitorInsightRead],
) -> CompetitorAnalysisRead:
    meta = entry.get("meta") or {}
    title = _as_str(meta.get("title"))
    description = _as_str(meta.get("description"))
    domain = str(entry.get("domain") or "")
    insight = insights.get(domain.casefold())
    keywords = sorted(
        entry.get("keywords") or [],
        key=lambda item: (-(item.get("volume") or 0), str(item.get("keyword") or "")),
    )[:50]
    return CompetitorAnalysisRead(
        domain=domain,
        url=_as_str(entry.get("url")),
        position=entry.get("position"),
        in_serp=bool(entry.get("in_serp")),
        is_registry=bool(entry.get("is_registry")),
        title=_as_str(entry.get("title")),
        description=_as_str(entry.get("description")),
        meta_title=title,
        meta_description=description,
        h1=_as_str(meta.get("h1")),
        meta_error=_as_str(meta.get("error")),
        title_length=len(title) if title else None,
        description_length=len(description) if description else None,
        keywords=[
            DomainKeywordRead(
                keyword=str(item.get("keyword") or ""),
                position=item.get("position"),
                volume=item.get("volume"),
                url=_as_str(item.get("url")),
                source=str(item.get("source") or ""),
            )
            for item in keywords
            if isinstance(item, Mapping)
        ],
        keywords_count=int(entry.get("keywords_count") or 0),
        traffic=_as_float(entry.get("traffic")),
        title_suggestion=insight.title_suggestion if insight else None,
        description_suggestion=insight.description_suggestion if insight else None,
        insight=_insight_text(insight),
    )


def _literal_or_default[T: str](value: object, literal: Any, default: T) -> T:
    """Return a Literal member or a safe default for an unknown value."""
    allowed = set(get_args(literal))
    text = str(value) if value is not None else ""
    return cast(T, text if text in allowed else default)


def _source_statuses(snapshot: Snapshot | None) -> dict[str, SourceStatusRead]:
    if snapshot is None:
        return {}
    result: dict[str, SourceStatusRead] = {}
    for name, raw in (snapshot.source_statuses or {}).items():
        if not isinstance(raw, Mapping):
            continue
        result[str(name)] = SourceStatusRead(
            status=_literal_or_default(
                raw.get("status"),
                Literal["success", "partial", "empty", "error", "disabled", "skipped"],
                "error",
            ),
            error=_as_str(raw.get("error")),
            message=_as_str(raw.get("message")),
            items=int(raw.get("items") or 0),
            duration_ms=raw.get("duration_ms") if isinstance(raw.get("duration_ms"), int) else None,
            code=_as_str(raw.get("code")),
        )
    return result


def _degradation(data: Mapping[str, Any]) -> DegradationRead:
    payload = parse_degradation(data.get("degradation"))
    return DegradationRead(
        degraded=bool(payload["degraded"]),
        sources=[
            DegradedSourceRead(
                source=str(item["source"]),
                status=str(item["status"]),
                code=item["code"],
                error=item["error"],
                lost_metrics=list(item["lost_metrics"]),
            )
            for item in payload["sources"]
        ],
        lost_metrics=list(payload["lost_metrics"]),
        notes=list(payload["notes"]),
    )


def _own_domain(data: Mapping[str, Any]) -> str | None:
    own = data.get("own")
    if isinstance(own, Mapping):
        domain = own.get("domain")
        if domain:
            return str(domain)
    return None


def _insight_text(insight: CompetitorInsightRead | None) -> str | None:
    if insight is None:
        return None
    parts = [part for part in (insight.strengths, insight.weaknesses) if part]
    return " / ".join(parts) if parts else None


KNOWN_ERROR_CODES = frozenset(
    {
        "auth_failed",
        "forbidden",
        "quota_exceeded",
        "unavailable",
        "invalid_response",
        "model_not_found",
        "not_configured",
    }
)


def _error_code_from_message(error: str | None) -> str | None:
    if not error:
        return None
    code = error.split(":", 1)[0].split(" ", 1)[0].strip()
    return code if code in KNOWN_ERROR_CODES else None


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item is not None and str(item).strip()]


def _int_list(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []
    result: list[int] = []
    for item in value:
        parsed = _as_int(item)
        if parsed is not None:
            result.append(parsed)
    return result
