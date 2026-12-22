from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit

from research_panel.services.analysis import keyword_norm

from .constants import GAP_DEPTH, GapType
from .models import (
    AnalysisCannibalization,
    AnalysisKeyword,
    AnalysisQuickWin,
    KeywordCluster,
    KeywordGap,
    TargetPage,
    _KeywordRow,
)
from .scoring import _gap_reason
from .snapshot import (
    _as_float,
    _as_int,
    _as_str,
    _mapping_list,
    _string_list,
)
from .text import content_stems

SemrushInsights = Mapping[str, Sequence[Mapping[str, Any]]]
GAP_TYPES = frozenset({"missing", "weak", "strong"})
ALL_GAP_TYPES = frozenset({"missing", "weak", "strong", "common"})
QUICK_WIN_CHANGES = frozenset({"rise", "new"})
QUICK_WIN_MIN = 8
QUICK_WIN_MAX = 20
QUICK_WIN_LIMIT = 20
TARGET_PAGE_LIMIT = 3


def gap_keyword_rows(
    semrush: SemrushInsights | None,
    known_norms: set[str],
) -> list[_KeywordRow]:
    aggregated: dict[str, dict[str, Any]] = {}
    for payload in _payloads(semrush, "gap"):
        competitor = _as_str(payload.get("competitor")) or ""
        for item in _mapping_list(payload.get("items")):
            gap_type = _gap_type(item.get("gap_type"))
            if gap_type not in GAP_TYPES:
                continue
            keyword = _as_str(item.get("keyword"))
            if keyword is None:
                continue
            norm = keyword_norm(keyword)
            if not norm or norm in known_norms:
                continue
            competitor_position = _as_int(item.get("competitor_position"))
            own_position = _as_int(item.get("own_position"))
            volume = _as_int(item.get("volume"))
            if competitor_position is None and own_position is None and volume is None:
                continue
            entry = aggregated.get(norm)
            if entry is None:
                entry = {
                    "keyword": keyword,
                    "volume": volume,
                    "difficulty": _as_int(item.get("keyword_difficulty")),
                    "own_position": own_position,
                    "intents": [],
                    "coverage": {},
                }
                aggregated[norm] = entry
            else:
                entry["volume"] = _max_int(entry["volume"], volume)
                entry["difficulty"] = _max_int(entry["difficulty"], _as_int(item.get("keyword_difficulty")))
                if entry["own_position"] is None:
                    entry["own_position"] = own_position
            entry["intents"] = _merge_terms(entry["intents"], _string_list(item.get("intents")))
            if competitor:
                coverage: dict[str, int | None] = entry["coverage"]
                current = coverage.get(competitor)
                if current is None or (competitor_position is not None and competitor_position < current):
                    coverage[competitor] = competitor_position
    rows: list[_KeywordRow] = []
    for norm in sorted(aggregated):
        entry = aggregated[norm]
        rows.append(
            _KeywordRow(
                keyword=str(entry["keyword"]),
                volume=entry["volume"],
                difficulty=entry["difficulty"],
                cpc=None,
                competition=None,
                sources=["semrush_gap"],
                coverage=dict(entry["coverage"]),
                own_position=entry["own_position"],
                intents=list(entry["intents"]),
            )
        )
    return rows


def merge_gap_insights(
    gaps: Sequence[KeywordGap],
    relevant: Sequence[AnalysisKeyword],
    semrush: SemrushInsights | None,
) -> list[KeywordGap]:
    if not semrush:
        return list(gaps)
    result: dict[str, KeywordGap] = {keyword_norm(gap.keyword): gap for gap in gaps}
    relevant_by_norm = {keyword_norm(item.keyword): item for item in relevant}
    for payload in _payloads(semrush, "gap"):
        competitor = _as_str(payload.get("competitor")) or ""
        for item in _mapping_list(payload.get("items")):
            gap_type = _gap_type(item.get("gap_type"))
            if gap_type not in GAP_TYPES:
                continue
            keyword = _as_str(item.get("keyword"))
            if keyword is None:
                continue
            norm = keyword_norm(keyword)
            if not norm:
                continue
            own_url = _as_str(item.get("own_url"))
            competitor_url = _as_str(item.get("competitor_url"))
            difficulty = _as_int(item.get("keyword_difficulty"))
            intents = _string_list(item.get("intents"))
            existing = result.get(norm)
            if existing is not None:
                result[norm] = replace(
                    existing,
                    own_url=existing.own_url or own_url,
                    competitor_url=existing.competitor_url or competitor_url,
                    keyword_difficulty=(
                        difficulty if difficulty is not None else existing.keyword_difficulty
                    ),
                    intents=_merge_terms(existing.intents, intents),
                    source="semrush_gap",
                )
                continue
            analysis_keyword = relevant_by_norm.get(norm)
            if analysis_keyword is None:
                continue
            best = _as_int(item.get("competitor_position"))
            if best is None:
                positions = [
                    position for position in analysis_keyword.coverage.values() if position is not None
                ]
                best = min(positions) if positions else None
            if best is None or best > GAP_DEPTH:
                continue
            own_position = _as_int(item.get("own_position"))
            if own_position is None:
                own_position = analysis_keyword.own_position
            in_top = sum(
                1
                for position in analysis_keyword.coverage.values()
                if position is not None and position <= GAP_DEPTH
            )
            covered_by = sorted(analysis_keyword.coverage)
            if not covered_by and competitor:
                covered_by = [competitor]
            gap_literal = cast(GapType, gap_type)
            result[norm] = KeywordGap(
                keyword=analysis_keyword.keyword,
                volume=(
                    analysis_keyword.volume
                    if analysis_keyword.volume is not None
                    else _as_int(item.get("volume"))
                ),
                gap_type=gap_literal,
                priority_score=analysis_keyword.priority_score,
                priority=analysis_keyword.priority,
                own_position=own_position,
                best_competitor_position=best,
                competitors_in_top=in_top,
                covered_by=covered_by,
                reason=_gap_reason(gap_literal, own_position=own_position, best=best, in_top=in_top),
                own_url=own_url,
                competitor_url=competitor_url,
                keyword_difficulty=difficulty,
                intents=intents,
                source="semrush_gap",
            )
    merged = list(result.values())
    merged.sort(key=lambda item: (-item.priority_score, keyword_norm(item.keyword)))
    return merged


def attach_cluster_pages(
    clusters: Sequence[KeywordCluster],
    semrush: SemrushInsights | None,
    own_domain: str | None,
) -> list[KeywordCluster]:
    if not semrush:
        return list(clusters)
    pages = _saved_pages(semrush, own_domain)
    url_keywords = _saved_url_keywords(semrush, own_domain)
    result: list[KeywordCluster] = []
    for cluster in clusters:
        texts = [cluster.main_keyword, *(item.keyword for item in cluster.keywords)]
        cluster_norms = {keyword_norm(text) for text in texts if text}
        cluster_stems: set[str] = set()
        for text in texts:
            cluster_stems.update(content_stems(text))
        main_stems = set(content_stems(cluster.main_keyword))
        matched: list[tuple[int, str, dict[str, Any]]] = []
        for page in pages:
            url = str(page.get("url") or "")
            if not url:
                continue
            page_stems = set(content_stems(unquote(urlsplit(url).path)))
            main_match = bool(main_stems) and main_stems <= page_stems
            overlap = len(page_stems & cluster_stems)
            if main_match or overlap >= 2:
                traffic = page.get("organic_traffic")
                matched.append((1 if traffic is not None else 0, url, page))
        matched.sort(key=lambda row: (-(row[2].get("organic_traffic") or 0), row[0], row[1]))
        target_pages = [
            TargetPage(
                url=str(page.get("url") or ""),
                organic_traffic=_as_int(page.get("organic_traffic")),
                traffic_percent=_as_float(page.get("traffic_percent")),
                intent_breakdown=_intent_breakdown(page.get("intent_breakdown")),
            )
            for _, _, page in matched[:TARGET_PAGE_LIMIT]
        ]
        cannibalization: list[AnalysisCannibalization] = []
        for url, keywords in url_keywords:
            overlaps = sorted(set(keywords) & cluster_norms)
            if not overlaps:
                continue
            display = [keywords[norm] for norm in overlaps if norm in keywords]
            cannibalization.append(AnalysisCannibalization(url=url, keywords=sorted(dict.fromkeys(display))))
        result.append(
            replace(
                cluster,
                target_pages=target_pages,
                cannibalization=cannibalization,
            )
        )
    return result


def build_quick_wins(
    semrush: SemrushInsights | None,
    relevant: Sequence[AnalysisKeyword],
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[AnalysisQuickWin]:
    if not semrush:
        return []
    volumes = {keyword_norm(item.keyword): item.volume for item in relevant}
    metrics = keyword_metrics or {}
    winners: dict[str, AnalysisQuickWin] = {}
    for payload in _payloads(semrush, "changes_keywords"):
        for item in _mapping_list(payload.get("items")):
            change = _as_str(item.get("change"))
            if change is None or change.casefold() not in QUICK_WIN_CHANGES:
                continue
            position = _as_int(item.get("position"))
            if position is None or position < QUICK_WIN_MIN or position > QUICK_WIN_MAX:
                continue
            keyword = _as_str(item.get("keyword"))
            if keyword is None:
                continue
            norm = keyword_norm(keyword)
            volume = volumes.get(norm)
            if volume is None:
                metric = metrics.get(norm) or {}
                volume = _as_int(metric.get("search_volume", metric.get("volume")))
            if volume is None:
                volume = _as_int(item.get("volume"))
            winner = AnalysisQuickWin(
                keyword=keyword,
                position=position,
                position_previous=_as_int(item.get("position_previous")),
                url=_as_str(item.get("url")),
                volume=volume,
                source="semrush",
            )
            current = winners.get(norm)
            if current is None or (winner.volume or 0) > (current.volume or 0):
                winners[norm] = winner
    ordered = sorted(
        winners.values(),
        key=lambda item: (
            0 if item.volume is not None else 1,
            -(item.volume or 0),
            keyword_norm(item.keyword),
        ),
    )
    return ordered[:QUICK_WIN_LIMIT]


def _payloads(semrush: SemrushInsights | None, kind: str) -> list[Mapping[str, Any]]:
    if not isinstance(semrush, Mapping):
        return []
    raw = semrush.get(kind)
    if not isinstance(raw, list | tuple):
        return []
    return [item for item in raw if isinstance(item, Mapping)]


def _saved_pages(
    semrush: SemrushInsights | None,
    own_domain: str | None,
) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    for payload in _payloads(semrush, "pages"):
        domain = (_as_str(payload.get("domain")) or "").casefold()
        if own_domain and domain and domain != own_domain.casefold():
            continue
        for item in _mapping_list(payload.get("items")):
            url = _as_str(item.get("url"))
            if url is None:
                continue
            pages.append(dict(item))
    return pages


def _saved_url_keywords(
    semrush: SemrushInsights | None,
    own_domain: str | None,
) -> list[tuple[str, dict[str, str]]]:
    result: list[tuple[str, dict[str, str]]] = []
    for payload in _payloads(semrush, "url_keywords"):
        url = _as_str(payload.get("url"))
        if url is None:
            continue
        if own_domain and not _same_host(url, own_domain):
            continue
        keywords: dict[str, str] = {}
        for item in _mapping_list(payload.get("items")):
            keyword = _as_str(item.get("keyword"))
            if keyword is None:
                continue
            keywords.setdefault(keyword_norm(keyword), keyword)
        if keywords:
            result.append((url, keywords))
    return result


def _same_host(url: str, domain: str) -> bool:
    host = (urlsplit(url).hostname or "").casefold().removeprefix("www.")
    expected = domain.casefold().removeprefix("www.")
    return host == expected or host.endswith(f".{expected}")


def _intent_breakdown(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        return {}
    result: dict[str, int] = {}
    for key, raw in value.items():
        name = _as_str(key)
        count = _as_int(raw)
        if name is not None and count is not None:
            result[name.casefold()] = count
    return result


def _gap_type(value: Any) -> Literal["missing", "weak", "strong", "common"] | None:
    text = _as_str(value)
    if text is None:
        return None
    normalized = text.casefold()
    if normalized in ALL_GAP_TYPES:
        return cast(Literal["missing", "weak", "strong", "common"], normalized)
    return None


def _merge_terms(current: Sequence[str], incoming: Sequence[str]) -> list[str]:
    result = list(current)
    seen = {item.casefold() for item in result}
    for item in incoming:
        normalized = item.casefold()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def _max_int(left: int | None, right: int | None) -> int | None:
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)
