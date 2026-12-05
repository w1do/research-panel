from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Sequence

from research_panel.services.analysis import keyword_norm

from .constants import (
    CLUSTER_GENERIC_SHARE,
    CLUSTER_KEYWORD_LIMIT,
    COMMERCIAL_DOMINANCE_SHARE,
    DOMAIN_OVERLAP_THRESHOLD,
    MAX_CLUSTER_KEYWORDS,
    MAX_CLUSTERS,
    SERVICE_SPLIT_MIN_CLUSTER,
    SERVICE_SPLIT_MIN_GROUP,
    Intent,
    IntentGroup,
)
from .intent import (
    _dominant_intent,
    classify_page_type,
    intent_group,
)
from .markers import (
    _TOPIC_CONCEPTS,
    SERVICE_MODIFIERS,
)
from .models import (
    AnalysisKeyword,
    ClusterKeyword,
    KeywordCluster,
    _ClusterDraft,
)
from .text import (
    _contains_phrase,
    _relevance_stems,
    _round,
    _volume,
)


def build_clusters(
    keywords: Sequence[AnalysisKeyword],
    *,
    limit: int = CLUSTER_KEYWORD_LIMIT,
) -> list[KeywordCluster]:
    """Сгруппировать релевантные ключи: одна группа интента — один кластер одной страницы."""
    items = list(keywords)[:limit]
    if not items:
        return []
    stems_by_index = [_relevance_stems(item.keyword) for item in items]
    frequency: Counter[str] = Counter()
    for keyword_stems in stems_by_index:
        frequency.update(keyword_stems - _TOPIC_CONCEPTS)
    generic = {stem for stem, count in frequency.items() if count > len(items) * CLUSTER_GENERIC_SHARE}
    topic_parts = [frozenset(stems & _TOPIC_CONCEPTS) for stems in stems_by_index]
    specifics = [set(stems) - _TOPIC_CONCEPTS - generic for stems in stems_by_index]
    groups = [intent_group(item.intent) for item in items]
    order = sorted(
        range(len(items)),
        key=lambda index: (
            -items[index].priority_score,
            -_volume(items[index].volume),
            keyword_norm(items[index].keyword),
        ),
    )
    drafts: list[_ClusterDraft] = []
    for index in order:
        target = _match_cluster(
            drafts,
            groups[index],
            topic_parts[index],
            specifics[index],
            items,
            index,
        )
        if target is None:
            drafts.append(
                _ClusterDraft(
                    members=[index],
                    group=groups[index],
                    topic_part=topic_parts[index],
                    specific=specifics[index],
                    coverage=set(items[index].coverage),
                )
            )
            continue
        target.members.append(index)
        target.specific |= specifics[index]
        target.coverage |= set(items[index].coverage)
    members = [
        group
        for draft in drafts
        for chunk in _split_oversized(items, draft.members)
        for group in (_split_by_service_modifier(items, chunk) if draft.group == "commercial" else [chunk])
    ]
    clusters = [_cluster_from(items, _order_members(items, group)) for group in members]
    clusters.sort(key=lambda item: (-item.total_volume, keyword_norm(item.main_keyword)))
    return [
        KeywordCluster(
            id=f"cluster-{index + 1}",
            name=cluster.name,
            main_keyword=cluster.main_keyword,
            keywords=cluster.keywords,
            total_volume=cluster.total_volume,
            dominant_intent=cluster.dominant_intent,
            avg_priority=cluster.avg_priority,
            page_type=cluster.page_type,
            competitors_covering=cluster.competitors_covering,
            long_tail_keywords=cluster.long_tail_keywords,
        )
        for index, cluster in enumerate(clusters[:MAX_CLUSTERS])
    ]


def _split_oversized(
    items: Sequence[AnalysisKeyword],
    members: list[int],
) -> list[list[int]]:
    if len(members) <= MAX_CLUSTER_KEYWORDS:
        return [members]
    specifics = {index: _relevance_stems(items[index].keyword) - _TOPIC_CONCEPTS for index in members}
    frequency: Counter[str] = Counter()
    for stems in specifics.values():
        frequency.update(stems)
    splittable = [(count, stem) for stem, count in frequency.items() if 1 < count < len(members)]
    if not splittable:
        return [
            members[index : index + MAX_CLUSTER_KEYWORDS]
            for index in range(0, len(members), MAX_CLUSTER_KEYWORDS)
        ]
    _, stem = max(splittable)
    with_stem = [index for index in members if stem in specifics[index]]
    without_stem = [index for index in members if stem not in specifics[index]]
    return _split_oversized(items, with_stem) + _split_oversized(items, without_stem)


def _split_by_service_modifier(
    items: Sequence[AnalysisKeyword],
    members: list[int],
) -> list[list[int]]:
    if len(members) < SERVICE_SPLIT_MIN_CLUSTER:
        return [members]
    with_modifier = [index for index in members if _has_service_modifier(items[index].keyword)]
    rest = [index for index in members if index not in set(with_modifier)]
    if len(with_modifier) < SERVICE_SPLIT_MIN_GROUP or not rest:
        return [members]
    return [with_modifier, rest]


def _has_service_modifier(keyword: str) -> bool:
    return _contains_phrase(keyword_norm(keyword), SERVICE_MODIFIERS)


def _order_members(items: Sequence[AnalysisKeyword], members: Sequence[int]) -> list[int]:
    return sorted(
        members,
        key=lambda index: (-_volume(items[index].volume), keyword_norm(items[index].keyword)),
    )


def _match_cluster(
    drafts: Sequence[_ClusterDraft],
    group: IntentGroup,
    topic_part: frozenset[str],
    specific: set[str],
    items: Sequence[AnalysisKeyword],
    index: int,
) -> _ClusterDraft | None:
    best: _ClusterDraft | None = None
    best_score = 0.0
    for draft in drafts:
        if draft.group != group or draft.topic_part != topic_part:
            continue
        overlap = len(specific & draft.specific)
        if len(topic_part) >= 2:
            score = overlap + 1.0
        elif not topic_part:
            score = float(overlap)
        else:
            compatible = overlap > 0 or not specific or not draft.specific
            score = (overlap + 0.5) if compatible else 0.0
        if score > best_score:
            best = draft
            best_score = score
    if best is not None:
        return best
    coverage = set(items[index].coverage)
    if len(coverage) < 2:
        return None
    for draft in drafts:
        if draft.group != group or not draft.coverage:
            continue
        ratio = len(coverage & draft.coverage) / len(coverage | draft.coverage)
        if ratio >= DOMAIN_OVERLAP_THRESHOLD:
            return draft
    return None


def _cluster_from(items: Sequence[AnalysisKeyword], members: list[int]) -> KeywordCluster:
    members_keywords = [items[index] for index in members]
    main = _cluster_head(members_keywords)
    covered: set[str] = set()
    for item in members_keywords:
        covered.update(item.coverage)
    dominant = _dominant_intent_by_volume(members_keywords)
    long_tail = [item.keyword for item in members_keywords if item.is_long_tail]
    return KeywordCluster(
        id="",
        name=main.keyword,
        main_keyword=main.keyword,
        keywords=[
            ClusterKeyword(keyword=item.keyword, volume=item.volume, is_long_tail=item.is_long_tail)
            for item in members_keywords
        ],
        total_volume=sum(item.volume or 0 for item in members_keywords),
        dominant_intent=dominant,
        avg_priority=_round(statistics.fmean(item.priority_score for item in members_keywords)) or 0.0,
        page_type=classify_page_type(dominant, members_keywords),
        competitors_covering=sorted(covered),
        long_tail_keywords=long_tail,
    )


def _cluster_head(keywords: Sequence[AnalysisKeyword]) -> AnalysisKeyword:
    frequency: Counter[str] = Counter()
    specifics = [_relevance_stems(item.keyword) - _TOPIC_CONCEPTS for item in keywords]
    for stems in specifics:
        frequency.update(stems)
    threshold = len(keywords) / 2
    common = {stem for stem, count in frequency.items() if count >= threshold}
    core = [item for item, stems in zip(keywords, specifics, strict=True) if stems <= common]
    candidates = core or list(keywords)
    return max(candidates, key=lambda item: (_volume(item.volume), keyword_norm(item.keyword)))


def _dominant_intent_by_volume(keywords: Sequence[AnalysisKeyword]) -> Intent:
    volume: Counter[Intent] = Counter()
    for item in keywords:
        volume[item.intent] += _volume(item.volume) or 1
    total = sum(volume.values())
    commercial = volume["commercial"] + volume["transactional"]
    if total and commercial / total >= COMMERCIAL_DOMINANCE_SHARE:
        return "transactional" if volume["transactional"] > volume["commercial"] else "commercial"
    return _dominant_intent(volume)
