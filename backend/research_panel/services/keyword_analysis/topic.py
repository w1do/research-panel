from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from research_panel.services.analysis import keyword_norm
from research_panel.services.topic_lexicon import equivalents

from .constants import (
    ADJACENT_RELEVANCE_FLOOR,
    AMBIGUOUS_STEM_SHARE,
    COMMERCIAL_SHARE_INTENTS,
    CONSENSUS_MIN_COMPETITORS,
    CONTEXT_BASE,
    CONTEXT_CONSENSUS_WEIGHT,
    CONTEXT_SUPPORT_WEIGHT,
    DEFAULT_INTENT,
    RELEVANCE_THRESHOLD,
    SEED_WEIGHT_COVER,
    SEED_WEIGHT_PURITY,
    SERP_COMMERCIAL_SHARE,
    SERP_TOP_LIMIT,
    STRONG_ANCHOR_CONCEPTS,
    Intent,
    TopicFit,
)
from .intent import (
    _dominant_intent,
    _is_brand_navigation,
    _topic_brands,
    marked_intent,
)
from .markers import (
    _GENERIC_TOPIC_WORDS,
    _STOP_WORDS,
    SOFTWARE_MARKERS,
)
from .models import (
    _TopicContext,
)
from .snapshot import (
    _as_str,
    _mapping_list,
    _string_list,
)
from .text import (
    _concept,
    _contains_phrase,
    _matching_stems,
    _relevance_stems,
    _relevance_tokens,
    _stem_buckets,
    stem_token,
)


def keyword_relevance(
    *,
    keyword: str,
    competitors_count: int,
    context: _TopicContext,
) -> float:
    """Оценить близость ключа к теме проекта от 0 до 1."""
    return _relevance(keyword, competitors_count=competitors_count, context=context)


def _topic_fit(
    *,
    relevance: float,
    stems: frozenset[str],
    normalized: str,
    context: _TopicContext,
) -> TopicFit:
    tokens = normalized.split()
    if _is_brand_navigation(normalized, tokens, context.brands):
        return "off"
    if _contains_phrase(normalized, SOFTWARE_MARKERS) and relevance >= ADJACENT_RELEVANCE_FLOOR:
        return "adjacent"
    if relevance >= RELEVANCE_THRESHOLD:
        return "core"
    if relevance >= ADJACENT_RELEVANCE_FLOOR and stems & (context.strong_stems - context.ambiguous_stems):
        return "adjacent"
    return "off"


def _relevance(keyword: str, *, competitors_count: int, context: _TopicContext) -> float:
    stems = _relevance_stems(keyword)
    topic = context.seed_stems
    if not stems or not topic:
        return 0.0
    anchor = _matching_stems(stems, context.topic_buckets)
    if not anchor:
        return 0.0
    cover = len(anchor) / len(topic)
    purity = len(anchor) / len(stems)
    seed_score = SEED_WEIGHT_COVER * cover + SEED_WEIGHT_PURITY * purity
    if len(anchor) >= STRONG_ANCHOR_CONCEPTS:
        support = 1.0
    else:
        outside = stems - anchor
        support = len(_matching_stems(outside, context.support_buckets)) / len(outside) if outside else 0.0
    consensus = 1.0 if keyword_norm(keyword) in context.consensus_keywords else 0.0
    factor = CONTEXT_BASE + CONTEXT_SUPPORT_WEIGHT * support + CONTEXT_CONSENSUS_WEIGHT * consensus
    return min(max(seed_score * factor, 0.0), 1.0)


def _topic_anchor(keyword: str, context: _TopicContext) -> float:
    if not context.seed_stems:
        return 0.0
    matched = _matching_stems(_relevance_stems(keyword), context.topic_buckets)
    return len(matched) / len(context.seed_stems)


def _topic_context(
    data: Mapping[str, Any],
    *,
    query: str | None,
    own_domain: str | None,
) -> _TopicContext:
    serp = data.get("serp")
    payload: Mapping[str, Any] = serp if isinstance(serp, Mapping) else {}
    serp_stems: set[str] = set()
    rows: list[tuple[frozenset[str], Intent | None]] = []
    for item in _mapping_list(payload.get("organic"))[:SERP_TOP_LIMIT]:
        text = " ".join(
            part
            for part in (_as_str(item.get("title")) or "", _as_str(item.get("description")) or "")
            if part
        )
        normalized_row = keyword_norm(text)
        stems = _relevance_stems(text)
        serp_stems.update(stems)
        rows.append((stems, marked_intent(normalized_row, normalized_row.split())))
    marked_rows = [intent for _, intent in rows if intent is not None]
    commercial_rows = sum(1 for intent in marked_rows if intent in COMMERCIAL_SHARE_INTENTS)
    serp_commercial = bool(marked_rows) and commercial_rows / len(marked_rows) >= SERP_COMMERCIAL_SHARE
    fallback: Intent = "commercial" if serp_commercial else DEFAULT_INTENT
    hints = [(stems, intent if intent is not None else fallback) for stems, intent in rows]
    consensus_keywords: set[str] = set()
    consensus_stems: set[str] = set()
    for item in _mapping_list(data.get("keywords_union")):
        keyword = _as_str(item.get("keyword"))
        covered = _mapping_list(item.get("covered_by"))
        if keyword is None or len(covered) < CONSENSUS_MIN_COMPETITORS:
            continue
        consensus_keywords.add(keyword_norm(keyword))
        consensus_stems.update(_relevance_stems(keyword))
    brands = _topic_brands(data, own_domain)
    seed_stems = _relevance_stems(query or "")
    strong_stems = _strong_stems(data, query=query)
    return _TopicContext(
        seed_stems=seed_stems,
        strong_stems=strong_stems,
        ambiguous_stems=_ambiguous_stems(data, strong_stems=strong_stems),
        serp_stems=frozenset(serp_stems),
        consensus_stems=frozenset(consensus_stems),
        consensus_keywords=frozenset(consensus_keywords),
        serp_hints=tuple(hints),
        brands=brands,
        topic_buckets=_stem_buckets(seed_stems),
        support_buckets=_stem_buckets(frozenset(serp_stems) | frozenset(consensus_stems)),
    )


def _strong_stems(data: Mapping[str, Any], *, query: str | None) -> frozenset[str]:
    """Определить отличительные стемы темы прогона по запросам проекта."""
    texts = [query or "", *_string_list(data.get("queries"))]
    stems: set[str] = set()
    tokens: list[str] = []
    for text in texts:
        for token in _relevance_tokens(text):
            if token in _GENERIC_TOPIC_WORDS or token in _STOP_WORDS:
                continue
            tokens.append(token)
            stems.add(_concept(stem_token(token)))
    for equivalent in equivalents(tokens, extra=_synonym_extra(data)):
        for token in _relevance_tokens(equivalent):
            if token in _GENERIC_TOPIC_WORDS or token in _STOP_WORDS:
                continue
            stems.add(_concept(stem_token(token)))
    return frozenset(stem for stem in stems if stem)


def _synonym_extra(data: Mapping[str, Any]) -> dict[str, list[str]]:
    raw = data.get("topic_synonyms")
    extra: dict[str, list[str]] = {}
    for token, values in (raw or {}).items() if isinstance(raw, Mapping) else ():
        if isinstance(values, list):
            extra[str(token)] = [str(value) for value in values]
    return extra


def _ambiguous_stems(
    data: Mapping[str, Any],
    *,
    strong_stems: frozenset[str],
) -> frozenset[str]:
    """Найти стемы темы, которые в пуле спроса почти всегда идут без остальных слов темы."""
    if len(strong_stems) < 2:
        return frozenset()
    rows = _mapping_list(data.get("demand"))
    if not rows:
        return frozenset()
    alone: Counter[str] = Counter()
    for row in rows:
        keyword = _as_str(row.get("keyword"))
        if not keyword:
            continue
        matched = _relevance_stems(keyword) & strong_stems
        if len(matched) == 1:
            alone[next(iter(matched))] += 1
    threshold = len(rows) * AMBIGUOUS_STEM_SHARE
    return frozenset(stem for stem, count in alone.items() if count > threshold)


def _serp_intent_hint(keyword: str, context: _TopicContext) -> Intent | None:
    stems = _relevance_stems(keyword)
    if not stems:
        return None
    votes: Counter[Intent] = Counter()
    for row_stems, intent in context.serp_hints:
        if stems & row_stems:
            votes[intent] += 1
    if not votes:
        return None
    return _dominant_intent(votes)
