from __future__ import annotations

from collections.abc import Sequence

from research_panel.services.analysis import keyword_norm

from .constants import (
    EXCLUDED_LIMIT,
    EXCLUDED_PER_REASON_MIN,
    ExcludedReason,
)
from .intent import (
    _is_navigational,
)
from .markers import (
    _EXCLUSION_DETAILS,
)
from .models import (
    AnalysisKeyword,
    ExcludedKeyword,
    _TopicContext,
)
from .text import (
    _relevance_stems,
    _volume,
)


def _exclusion_reason(item: AnalysisKeyword, *, context: _TopicContext) -> ExcludedReason:
    normalized = keyword_norm(item.keyword)
    if _is_navigational(normalized, normalized.split(), context.brands):
        return "navigational_brand"
    stems = _relevance_stems(item.keyword)
    if stems & context.strong_stems and not stems & (context.strong_stems - context.ambiguous_stems):
        return "ambiguous_stem"
    if item.competitors_count <= 1:
        return "single_competitor_noise"
    return "off_topic"


def _excluded_from(item: AnalysisKeyword, *, context: _TopicContext) -> ExcludedKeyword:
    reason = _exclusion_reason(item, context=context)
    return ExcludedKeyword(
        keyword=item.keyword,
        volume=item.volume,
        relevance=item.relevance,
        reason=reason,
        detail=_EXCLUSION_DETAILS[reason],
    )


def _sample_excluded(
    items: Sequence[AnalysisKeyword],
    *,
    context: _TopicContext,
    limit: int = EXCLUDED_LIMIT,
) -> tuple[list[ExcludedKeyword], dict[ExcludedReason, int]]:
    """Взять срез отсева с квотой на каждую причину и посчитать полный разбор по причинам."""
    ranked = sorted(
        items,
        key=lambda item: (-_volume(item.volume), item.relevance, keyword_norm(item.keyword)),
    )
    by_reason: dict[ExcludedReason, list[AnalysisKeyword]] = {}
    for item in ranked:
        by_reason.setdefault(_exclusion_reason(item, context=context), []).append(item)
    picked: list[AnalysisKeyword] = []
    taken: set[int] = set()
    for group in by_reason.values():
        for item in group[:EXCLUDED_PER_REASON_MIN]:
            if len(picked) >= limit:
                break
            picked.append(item)
            taken.add(id(item))
    for item in ranked:
        if len(picked) >= limit:
            break
        if id(item) in taken:
            continue
        picked.append(item)
        taken.add(id(item))
    picked.sort(key=lambda item: (-_volume(item.volume), item.relevance, keyword_norm(item.keyword)))
    counts = {reason: len(group) for reason, group in by_reason.items()}
    return [_excluded_from(item, context=context) for item in picked], counts
