from __future__ import annotations

from collections.abc import Sequence

from research_panel.services.analysis import keyword_norm

from .constants import (
    GAP_DEPTH,
)
from .models import (
    AnalysisKeyword,
    KeywordGap,
)
from .scoring import (
    _gap_reason,
    _gap_type,
)


def build_gaps(keywords: Sequence[AnalysisKeyword]) -> list[KeywordGap]:
    """Отобрать ключи, где конкуренты в топ-20, а свой сайт отстаёт или отсутствует."""
    gaps: list[KeywordGap] = []
    for item in keywords:
        positions = [position for position in item.coverage.values() if position is not None]
        best = min(positions) if positions else None
        if best is None or best > GAP_DEPTH:
            continue
        gap_type = _gap_type(item.own_position, best)
        if gap_type is None:
            continue
        in_top = sum(1 for position in positions if position <= GAP_DEPTH)
        gaps.append(
            KeywordGap(
                keyword=item.keyword,
                volume=item.volume,
                gap_type=gap_type,
                priority_score=item.priority_score,
                priority=item.priority,
                own_position=item.own_position,
                best_competitor_position=best,
                competitors_in_top=in_top,
                covered_by=sorted(item.coverage),
                reason=_gap_reason(gap_type, own_position=item.own_position, best=best, in_top=in_top),
            )
        )
    gaps.sort(key=lambda item: (-item.priority_score, keyword_norm(item.keyword)))
    return gaps
