from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from research_panel.services.analysis import keyword_norm

from .constants import (
    ANALYSIS_KEYWORD_LIMIT,
    COMPETITOR_SOURCE_LABELS,
    DEMAND_ROWS_LIMIT,
    DEMAND_SOURCE_LABELS,
    DEMAND_SOURCES,
)
from .models import (
    _KeywordRow,
)
from .snapshot import (
    _as_float,
    _as_int,
    _as_str,
    _difficulty,
    _mapping_list,
    _string_list,
)
from .text import (
    _is_fragment,
    _volume,
)


def _int_list(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []
    result: list[int] = []
    for item in value:
        parsed = _as_int(item)
        if parsed is not None:
            result.append(parsed)
    return result


def _merge_terms(left: list[str], right: list[str]) -> list[str]:
    result = list(left)
    for item in right:
        if item not in result:
            result.append(item)
    return result


def _select_rows(rows: list[_KeywordRow]) -> list[_KeywordRow]:
    """Сохранить пул спроса и самые покрытые строки в пределах лимита анализа."""
    demand = [row for row in rows if DEMAND_SOURCES.intersection(row.sources)]
    demand.sort(key=lambda row: (-_volume(row.volume), len(row.coverage), row.keyword))
    ranked = sorted(
        rows,
        key=lambda row: (row.own_position is not None, len(row.coverage), _volume(row.volume)),
        reverse=True,
    )
    selected = {id(row): row for row in demand[:DEMAND_ROWS_LIMIT]}
    for row in ranked:
        if len(selected) >= ANALYSIS_KEYWORD_LIMIT:
            break
        selected.setdefault(id(row), row)
    return list(selected.values())


def _collect_rows(data: Mapping[str, Any]) -> list[_KeywordRow]:
    rows: dict[str, _KeywordRow] = {}
    for item in _mapping_list(data.get("keywords_union")):
        keyword = _as_str(item.get("keyword"))
        if not keyword or _is_fragment(keyword):
            continue
        coverage = {
            domain: _as_int(covered.get("position"))
            for covered in _mapping_list(item.get("covered_by"))
            if (domain := _as_str(covered.get("domain")))
        }
        _merge_row(
            rows,
            keyword,
            volume=_as_int(item.get("volume")),
            difficulty=_difficulty(item),
            coverage=coverage,
            own_position=None,
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            sources=[*_competitor_sources(item), *_string_list(item.get("source"))],
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            traffic=_as_int(item.get("traffic")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
        )
    for item in _mapping_list(data.get("missed")):
        keyword = _as_str(item.get("keyword"))
        if not keyword or _is_fragment(keyword):
            continue
        coverage = {domain: None for domain in _string_list(item.get("covered_by"))}
        _merge_row(
            rows,
            keyword,
            volume=_as_int(item.get("volume")),
            difficulty=_difficulty(item),
            coverage=coverage,
            own_position=None,
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            source=_demand_source(item.get("source")),
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            traffic=_as_int(item.get("traffic")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
        )
    for item in _mapping_list(data.get("demand")):
        keyword = _as_str(item.get("keyword"))
        if not keyword or _is_fragment(keyword):
            continue
        _merge_row(
            rows,
            keyword,
            volume=_as_int(item.get("volume")),
            difficulty=_difficulty(item),
            coverage={},
            own_position=None,
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            source=_as_str(item.get("source")),
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            traffic=_as_int(item.get("traffic")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
        )
    own = data.get("own")
    own_entry: Mapping[str, Any] = own if isinstance(own, Mapping) else {}
    for item in _mapping_list(own_entry.get("keywords")):
        keyword = _as_str(item.get("keyword"))
        if not keyword or _is_fragment(keyword):
            continue
        _merge_row(
            rows,
            keyword,
            volume=_as_int(item.get("volume")),
            difficulty=_difficulty(item),
            coverage={},
            own_position=_as_int(item.get("position")),
            cpc=_as_float(item.get("cpc")),
            competition=_as_float(item.get("competition")),
            source=_as_str(item.get("source")),
            intents=_string_list(item.get("intents")),
            position_previous=_as_int(item.get("position_previous")),
            traffic=_as_int(item.get("traffic")),
            serp_features=_string_list(item.get("serp_features")),
            trends=_int_list(item.get("trends")),
        )
    return list(rows.values())


def _merge_row(
    rows: dict[str, _KeywordRow],
    keyword: str,
    *,
    volume: int | None,
    difficulty: int | None,
    coverage: Mapping[str, int | None],
    own_position: int | None,
    cpc: float | None = None,
    competition: float | None = None,
    source: str | None = None,
    sources: Sequence[str] = (),
    intents: Sequence[str] = (),
    position_previous: int | None = None,
    traffic: int | None = None,
    serp_features: Sequence[str] = (),
    trends: Sequence[int] = (),
) -> None:
    normalized = keyword_norm(keyword)
    if not normalized:
        return
    incoming = [*([source] if source else []), *sources]
    current = rows.get(normalized)
    if current is None:
        rows[normalized] = _KeywordRow(
            keyword=keyword.strip(),
            volume=volume,
            difficulty=difficulty,
            cpc=cpc,
            competition=competition,
            sources=incoming,
            coverage=dict(coverage),
            own_position=own_position,
            intents=list(intents),
            position_previous=position_previous,
            traffic=traffic,
            serp_features=list(serp_features),
            trends=list(trends),
        )
        return
    merged_coverage = dict(current.coverage)
    for domain, position in coverage.items():
        existing = merged_coverage.get(domain)
        if existing is None or (position is not None and position < existing):
            merged_coverage[domain] = position
    merged_sources = list(current.sources)
    for value in incoming:
        if value not in merged_sources:
            merged_sources.append(value)
    rows[normalized] = _KeywordRow(
        keyword=current.keyword,
        volume=current.volume if volume is None else max(current.volume or 0, volume),
        difficulty=_max_metric(current.difficulty, difficulty),
        cpc=_max_metric(current.cpc, cpc),
        competition=_max_metric(current.competition, competition),
        sources=sorted(merged_sources),
        coverage=merged_coverage,
        own_position=current.own_position if current.own_position is not None else own_position,
        intents=_merge_terms(current.intents, list(intents)),
        position_previous=(
            current.position_previous if current.position_previous is not None else position_previous
        ),
        traffic=current.traffic if current.traffic is not None else traffic,
        serp_features=_merge_terms(current.serp_features, list(serp_features)),
        trends=current.trends or list(trends),
    )


def _max_metric[Numeric: (int, float)](
    left: Numeric | None,
    right: Numeric | None,
) -> Numeric | None:
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)


def _demand_source(value: Any) -> str | None:
    label = _as_str(value)
    if label is None:
        return None
    return DEMAND_SOURCE_LABELS.get(label, label)


def _competitor_sources(item: Mapping[str, Any]) -> list[str]:
    labelled = _string_list(item.get("sources"))
    if labelled:
        return labelled
    label = _as_str(item.get("source"))
    if label is None:
        return []
    return [COMPETITOR_SOURCE_LABELS.get(label, label)]
