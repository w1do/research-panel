"""Pure SEO analysis helpers: normalisation, merging, missed keys, visibility."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from research_panel.models.enums import SearchEngine
from research_panel.providers.base import DemandKeyword, DomainKeyword

CTR_WEIGHTS: tuple[float, ...] = (0.31, 0.24, 0.18, 0.13, 0.09, 0.06, 0.04, 0.03, 0.02, 0.02)

Kind = str


def keyword_norm(value: str) -> str:
    """Normalise a keyword: lowercase, trim, ``ё`` to ``е``, single spaces."""
    return " ".join(value.casefold().replace("ё", "е").split())


@dataclass(frozen=True, slots=True)
class DemandItem:
    """Keyword from a demand source with provider metrics."""

    keyword: str
    volume: int | None
    source: str
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    serp_intent: str | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    traffic: int | None = None
    paa: bool | None = None
    ai_overview: bool | None = None


@dataclass(frozen=True, slots=True)
class MissedItem:
    """Missed, tail or gap keyword with the domains covering it."""

    keyword: str
    volume: int | None
    source: str
    covered_by: list[str]
    kind: str
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    serp_intent: str | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    traffic: float | None = None
    paa: bool | None = None
    ai_overview: bool | None = None


@dataclass(frozen=True, slots=True)
class CoveredPosition:
    """Domain covering a keyword and its best position."""

    domain: str
    position: int | None


@dataclass(frozen=True, slots=True)
class UnionKeyword:
    """Keyword union row over analysed competitors."""

    keyword: str
    volume: int | None
    competitors_count: int
    best_position: int | None
    covered_by: list[CoveredPosition]
    sources: list[str] = field(default_factory=list)
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    serp_intent: str | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    traffic: float | None = None
    paa: bool | None = None
    ai_overview: bool | None = None


def demand_from_keywords(
    keywords: Iterable[DemandKeyword],
    *,
    source: str | None = None,
) -> list[DemandItem]:
    """Convert provider demand keywords to analysis items, keeping provider metrics."""
    return [
        DemandItem(
            keyword=item.keyword,
            volume=item.volume,
            source=source or item.source,
            difficulty=item.difficulty,
            cpc=item.cpc,
            competition=item.competition,
            results=item.results,
            serp_intent=item.serp_intent,
            intents=list(item.intents),
            position_previous=item.position_previous,
            position_change=item.position_change,
            serp_features=list(item.serp_features),
            trends=list(item.trends),
            traffic=item.traffic,
            paa=item.paa,
            ai_overview=item.ai_overview,
        )
        for item in keywords
    ]


def demand_from_text(values: Iterable[str], source: str) -> list[DemandItem]:
    """Convert plain text demand (suggestions, PAA) to analysis items."""
    return [DemandItem(keyword=value, volume=None, source=source) for value in values if value.strip()]


def build_demand_pool(groups: Iterable[Iterable[DemandItem]]) -> list[DemandItem]:
    """Merge demand groups with normalised de-duplication and max volume."""
    merged: dict[str, DemandItem] = {}
    for group in groups:
        for item in group:
            normalized = keyword_norm(item.keyword)
            if not normalized:
                continue
            current = merged.get(normalized)
            if current is None:
                merged[normalized] = item
                continue
            merged[normalized] = DemandItem(
                keyword=current.keyword,
                volume=_max_volume(current.volume, item.volume),
                source=current.source,
                difficulty=current.difficulty if current.difficulty is not None else item.difficulty,
                cpc=current.cpc if current.cpc is not None else item.cpc,
                competition=current.competition if current.competition is not None else item.competition,
                results=current.results if current.results is not None else item.results,
                serp_intent=current.serp_intent or item.serp_intent,
                intents=list(current.intents) or list(item.intents),
                position_previous=(
                    current.position_previous
                    if current.position_previous is not None
                    else item.position_previous
                ),
                position_change=(
                    current.position_change if current.position_change is not None else item.position_change
                ),
                serp_features=list(current.serp_features) or list(item.serp_features),
                trends=list(current.trends) or list(item.trends),
                traffic=current.traffic if current.traffic is not None else item.traffic,
                paa=current.paa if current.paa is not None else item.paa,
                ai_overview=(current.ai_overview if current.ai_overview is not None else item.ai_overview),
            )
    return list(merged.values())


def merge_domain_keywords(
    keysso: Iterable[DomainKeyword],
    semrush: Iterable[DomainKeyword],
    *,
    engine: SearchEngine,
) -> dict[str, DomainKeyword]:
    """Merge Keys.so and SemRush keywords of one domain by normalised text."""
    preferred_source = "semrush" if engine is SearchEngine.GOOGLE else "keysso"
    merged: dict[str, DomainKeyword] = {}
    for record in (*keysso, *semrush):
        normalized = keyword_norm(record.keyword)
        if not normalized:
            continue
        current = merged.get(normalized)
        if current is None:
            merged[normalized] = record
            continue
        merged[normalized] = DomainKeyword(
            keyword=current.keyword,
            position=current.position if current.position is not None else record.position,
            volume=_preferred_volume(current, record, preferred_source),
            volume_source=_volume_source(current, record, preferred_source),
            url=current.url or record.url,
            traffic=current.traffic if current.traffic is not None else record.traffic,
            traffic_source=current.traffic_source or record.traffic_source,
            source=current.source if current.source == record.source else "mixed",
            difficulty=current.difficulty if current.difficulty is not None else record.difficulty,
            cpc=current.cpc if current.cpc is not None else record.cpc,
            competition=current.competition if current.competition is not None else record.competition,
            results=current.results if current.results is not None else record.results,
            intents=list(current.intents) or list(record.intents),
            position_previous=(
                current.position_previous
                if current.position_previous is not None
                else record.position_previous
            ),
            position_change=(
                current.position_change if current.position_change is not None else record.position_change
            ),
            serp_features=list(current.serp_features) or list(record.serp_features),
            trends=list(current.trends) or list(record.trends),
            paa=current.paa if current.paa is not None else record.paa,
            ai_overview=record.ai_overview if current.ai_overview is None else current.ai_overview,
        )
    return merged


def compute_missed(
    pool: Iterable[DemandItem],
    keywords_by_domain: Mapping[str, Mapping[str, DomainKeyword]],
    *,
    main_query: str,
    own_domain: str | None,
    limit: int = 300,
) -> list[MissedItem]:
    """Classify demand keywords into missed, tail and gap lists."""
    main_tokens = keyword_norm(main_query).split()
    main_normalized = keyword_norm(main_query)
    normalized_map = {
        domain: {keyword_norm(record.keyword): record for record in keywords.values()}
        for domain, keywords in keywords_by_domain.items()
    }
    competitors = [domain for domain in normalized_map if domain != own_domain]
    own_keywords = normalized_map.get(own_domain, {}) if own_domain else {}
    result: list[MissedItem] = []
    for item in pool:
        normalized = keyword_norm(item.keyword)
        if not normalized or normalized == main_normalized:
            continue
        covered_by = [domain for domain in competitors if normalized in normalized_map[domain]]
        own_has = normalized in own_keywords
        gap = False
        if own_domain is not None and not own_has:
            deep = [
                domain
                for domain in covered_by
                if (position := normalized_map[domain][normalized].position) is not None and position <= 20
            ]
            gap = len(deep) >= 2
        if gap:
            extras = [normalized_map[domain][normalized] for domain in covered_by]
            result.append(
                MissedItem(
                    keyword=item.keyword,
                    volume=item.volume,
                    source=item.source,
                    covered_by=covered_by,
                    kind="gap",
                    **_metric_fields(item, extras),
                )
            )
            continue
        if own_has or covered_by:
            continue
        tokens = normalized.split()
        is_tail = (
            bool(main_tokens)
            and all(token in tokens for token in main_tokens)
            and len(tokens) > len(main_tokens)
        )
        result.append(
            MissedItem(
                keyword=item.keyword,
                volume=item.volume,
                source=item.source,
                covered_by=[],
                kind="tail" if is_tail else "missed",
                **_metric_fields(item, []),
            )
        )
    result.sort(key=lambda item: (-(item.volume or 0), keyword_norm(item.keyword)))
    return result[:limit]


@dataclass(slots=True)
class _UnionBucket:
    """Накопитель ключа объединения по доменам."""

    keyword: str
    volume: int | None = None
    covered_by: list[CoveredPosition] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    traffic: float | None = None
    paa: bool | None = None
    ai_overview: bool | None = None


def build_keywords_union(
    keywords_by_domain: Mapping[str, Mapping[str, DomainKeyword]],
    *,
    own_domain: str | None = None,
) -> list[UnionKeyword]:
    """Build the keyword union across competitor domains."""
    aggregate: dict[str, _UnionBucket] = {}
    for domain, keywords in keywords_by_domain.items():
        if own_domain is not None and domain == own_domain:
            continue
        for record in keywords.values():
            normalized = keyword_norm(record.keyword)
            if not normalized:
                continue
            bucket = aggregate.get(normalized)
            if bucket is None:
                bucket = _UnionBucket(keyword=record.keyword)
                aggregate[normalized] = bucket
            bucket.sources.update(_competitor_source_labels(record.source))
            bucket.volume = _max_volume(bucket.volume, record.volume)
            bucket.difficulty = _max_volume(bucket.difficulty, record.difficulty)
            bucket.cpc = _max_float(bucket.cpc, record.cpc)
            bucket.competition = _max_float(bucket.competition, record.competition)
            bucket.results = _max_volume(bucket.results, record.results)
            bucket.intents = _merge_terms(bucket.intents, record.intents)
            if bucket.position_previous is None:
                bucket.position_previous = record.position_previous
            if bucket.position_change is None:
                bucket.position_change = record.position_change
            bucket.serp_features = _merge_terms(bucket.serp_features, record.serp_features)
            if not bucket.trends:
                bucket.trends = list(record.trends)
            bucket.traffic = _max_float(bucket.traffic, record.traffic)
            bucket.paa = _merge_flag(bucket.paa, record.paa)
            bucket.ai_overview = _merge_flag(bucket.ai_overview, record.ai_overview)
            bucket.covered_by.append(CoveredPosition(domain=domain, position=record.position))
    union: list[UnionKeyword] = []
    for bucket in aggregate.values():
        positions = [entry.position for entry in bucket.covered_by if entry.position is not None]
        union.append(
            UnionKeyword(
                keyword=bucket.keyword,
                volume=bucket.volume,
                competitors_count=len(bucket.covered_by),
                best_position=min(positions) if positions else None,
                covered_by=bucket.covered_by,
                sources=sorted(bucket.sources),
                difficulty=bucket.difficulty,
                cpc=bucket.cpc,
                competition=bucket.competition,
                results=bucket.results,
                intents=bucket.intents,
                position_previous=bucket.position_previous,
                position_change=bucket.position_change,
                serp_features=bucket.serp_features,
                trends=bucket.trends,
                traffic=bucket.traffic,
                paa=bucket.paa,
                ai_overview=bucket.ai_overview,
            )
        )
    union.sort(key=lambda item: (-(item.volume or 0), -item.competitors_count, keyword_norm(item.keyword)))
    return union


def _competitor_source_labels(source: str | None) -> set[str]:
    if source == "mixed":
        return {"keysso_competitor", "semrush_competitor"}
    if source in {"keysso", "semrush"}:
        return {f"{source}_competitor"}
    return set()


def visibility_for_position(position: int | None) -> float:
    """CTR-weighted visibility of a single SERP position."""
    if position is None or position < 1 or position > len(CTR_WEIGHTS):
        return 0.0
    return CTR_WEIGHTS[position - 1]


def sum_traffic(keywords: Iterable[DomainKeyword]) -> float | None:
    """Sum SemRush traffic values of domain keywords."""
    values = [record.traffic for record in keywords if record.traffic is not None]
    if not values:
        return None
    return round(sum(values), 2)


def _max_volume(left: int | None, right: int | None) -> int | None:
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)


def _max_float(left: float | None, right: float | None) -> float | None:
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)


def _merge_terms(left: Iterable[str], right: Iterable[str]) -> list[str]:
    result = list(left)
    for value in right:
        if value not in result:
            result.append(value)
    return result


def _merge_flag(left: bool | None, right: bool | None) -> bool | None:
    if left is True or right is True:
        return True
    if left is False or right is False:
        return False
    return None


def _metric_fields(
    item: DemandItem,
    extras: Iterable[DomainKeyword],
) -> dict[str, Any]:
    records: list[DemandItem | DomainKeyword] = [item, *extras]

    def first(name: str) -> Any:
        for record in records:
            value = getattr(record, name, None)
            if value is not None:
                return value
        return None

    def first_terms(name: str) -> Any:
        for record in records:
            values = getattr(record, name, None)
            if values:
                return list(values)
        return []

    intents: list[str] = []
    serp_features: list[str] = []
    paa: bool | None = None
    ai_overview: bool | None = None
    for record in records:
        intents = _merge_terms(intents, getattr(record, "intents", []))
        serp_features = _merge_terms(serp_features, getattr(record, "serp_features", []))
        paa = _merge_flag(paa, getattr(record, "paa", None))
        ai_overview = _merge_flag(ai_overview, getattr(record, "ai_overview", None))
    return {
        "difficulty": first("difficulty"),
        "cpc": first("cpc"),
        "competition": first("competition"),
        "results": first("results"),
        "serp_intent": first("serp_intent"),
        "intents": intents,
        "position_previous": first("position_previous"),
        "position_change": first("position_change"),
        "serp_features": serp_features,
        "trends": first_terms("trends"),
        "traffic": first("traffic"),
        "paa": paa,
        "ai_overview": ai_overview,
    }


def _preferred_volume(current: DomainKeyword, record: DomainKeyword, preferred: str) -> int | None:
    if current.source == preferred and current.volume is not None:
        return current.volume
    if record.source == preferred and record.volume is not None:
        return record.volume
    return _max_volume(current.volume, record.volume)


def _volume_source(current: DomainKeyword, record: DomainKeyword, preferred: str) -> str | None:
    if current.source == preferred and current.volume is not None:
        return current.volume_source
    if record.source == preferred and record.volume is not None:
        return record.volume_source
    return current.volume_source or record.volume_source
