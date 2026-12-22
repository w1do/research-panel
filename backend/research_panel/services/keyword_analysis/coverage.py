from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from .constants import (
    COMMERCIAL_SHARE_INTENTS,
    COVERAGE_MATRIX_LIMIT,
    MATRIX_DOMAIN_LIMIT,
    MAX_QUESTION_ITEMS,
    MAX_RELATED_ITEMS,
    MAX_TITLE_TERMS,
    SERP_TOP_LIMIT,
    UrlPageType,
)
from .intent import (
    detect_intent,
)
from .markers import (
    _ARTICLE_URL_MARKERS,
    _CATEGORY_URL_MARKERS,
    _DIGITS_ONLY,
)
from .models import (
    AnalysisKeyword,
    CoverageMatrix,
    CoverageMatrixRow,
    SerpPatterns,
    TitleTerm,
)
from .snapshot import (
    _as_str,
    _mapping_list,
    _string_list,
)
from .text import (
    _content_tokens,
    _keyword_in_text,
    _round,
    _share,
)


def build_coverage_matrix(
    keywords: Sequence[AnalysisKeyword],
    *,
    own_domain: str | None,
) -> CoverageMatrix:
    """Построить матрицу позиций по самым приоритетным ключам."""
    selected = list(keywords)[:COVERAGE_MATRIX_LIMIT]
    counter: Counter[str] = Counter()
    for item in selected:
        counter.update(item.coverage.keys())
    domains = [domain for domain, _ in counter.most_common(MATRIX_DOMAIN_LIMIT)]
    return CoverageMatrix(
        keywords=[item.keyword for item in selected],
        domains=domains,
        own_domain=own_domain,
        rows=[
            CoverageMatrixRow(
                keyword=item.keyword,
                positions={domain: item.coverage.get(domain) for domain in domains},
            )
            for item in selected
        ],
    )


def build_serp_patterns(data: Mapping[str, Any], *, query: str | None) -> SerpPatterns:
    """Собрать закономерности топ-10 органической выдачи снимка."""
    serp = data.get("serp")
    payload: Mapping[str, Any] = serp if isinstance(serp, Mapping) else {}
    organic = _mapping_list(payload.get("organic"))[:SERP_TOP_LIMIT]
    titles = [_as_str(item.get("title")) or "" for item in organic]
    descriptions = [_as_str(item.get("description")) or "" for item in organic]
    title_lengths = [len(title) for title in titles if title]
    description_lengths = [len(description) for description in descriptions if description]
    intents = [
        detect_intent(" ".join(part for part in (title, description) if part))
        for title, description in zip(titles, descriptions, strict=True)
    ]
    size = len(organic)
    commercial = sum(1 for intent in intents if intent in COMMERCIAL_SHARE_INTENTS)
    informational = sum(1 for intent in intents if intent == "informational")
    page_types: Counter[str] = Counter()
    for item in organic:
        page_types[classify_url_page(_as_str(item.get("url")))] += 1
    domains = [_as_str(item.get("domain")) or "" for item in organic]
    repeat: Counter[str] = Counter(domain for domain in domains if domain)
    features, paa_present, ai_overview_present = _serp_feature_facts(data)
    return SerpPatterns(
        top_size=size,
        avg_title_length=_round(statistics.fmean(title_lengths)) if title_lengths else None,
        median_title_length=_round(statistics.median(title_lengths)) if title_lengths else None,
        avg_description_length=_round(statistics.fmean(description_lengths)) if description_lengths else None,
        median_description_length=_round(statistics.median(description_lengths))
        if description_lengths
        else None,
        frequent_title_terms=_title_terms(titles),
        commercial_share=_share(commercial, size),
        informational_share=_share(informational, size),
        page_types=dict(sorted(page_types.items())),
        keyword_in_title_share=_share(
            sum(1 for title in titles if _keyword_in_text(query, title)),
            size,
        ),
        repeated_domains=sorted(domain for domain, count in repeat.items() if count > 1),
        questions=_string_list(payload.get("paa"))[:MAX_QUESTION_ITEMS],
        related_searches=_string_list(payload.get("related_searches"))[:MAX_RELATED_ITEMS],
        serp_features=features,
        paa_present=paa_present,
        ai_overview_present=ai_overview_present,
    )


_PAA_FEATURES = frozenset({"paa", "people_also_ask", "people-also-ask"})
_AI_OVERVIEW_FEATURES = frozenset({"ai_overview", "ai-overview"})


def _serp_feature_facts(data: Mapping[str, Any]) -> tuple[list[str], bool | None, bool | None]:
    features: set[str] = set()
    paa_flags: list[bool] = []
    ai_flags: list[bool] = []
    _collect_feature_source(data.get("semrush"), features, paa_flags, ai_flags)
    for item in _mapping_list(data.get("demand")):
        _collect_feature_source(item, features, paa_flags, ai_flags)
    for item in _mapping_list(data.get("keywords_union")):
        _collect_feature_source(item, features, paa_flags, ai_flags)
    for item in _mapping_list(data.get("missed")):
        _collect_feature_source(item, features, paa_flags, ai_flags)
    for payload in _mapping_list(data.get("serp_insights")):
        _collect_feature_source(payload, features, paa_flags, ai_flags)
        for result in _mapping_list(payload.get("results")):
            _collect_feature_source(result, features, paa_flags, ai_flags)
    for item in _mapping_list(payload_items(data.get("serp"))):
        _collect_feature_source(item, features, paa_flags, ai_flags)
    for entry in _mapping_list(data.get("competitors")) + _mapping_list([data.get("own")]):
        _collect_feature_source(entry, features, paa_flags, ai_flags)
        for keyword in _mapping_list(entry.get("keywords")):
            _collect_feature_source(keyword, features, paa_flags, ai_flags)
    paa_present = _feature_flag(paa_flags, features, _PAA_FEATURES)
    ai_present = _feature_flag(ai_flags, features, _AI_OVERVIEW_FEATURES)
    return sorted(features), paa_present, ai_present


def _feature_flag(flags: list[bool], features: set[str], markers: frozenset[str]) -> bool | None:
    if any(flags) or features & markers:
        return True
    if flags or features:
        return False
    return None


def payload_items(value: Any) -> Any:
    if isinstance(value, Mapping):
        return value.get("organic") or []
    return value


def _collect_feature_source(
    entry: Any,
    features: set[str],
    paa_flags: list[bool],
    ai_flags: list[bool],
) -> None:
    if not isinstance(entry, Mapping):
        return
    features.update(_feature_values(entry.get("serp_features")))
    features.update(_feature_values(entry.get("keyword_serp_features")))
    features.update(_feature_values(entry.get("serp_feature")))
    _collect_flag(entry.get("paa", entry.get("paa_present")), paa_flags)
    _collect_flag(entry.get("ai_overview", entry.get("ai_overview_present")), ai_flags)


def _collect_flag(value: Any, target: list[bool]) -> None:
    if isinstance(value, bool):
        target.append(value)


def _feature_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items: list[Any] = value.split(",")
    elif isinstance(value, list | tuple):
        items = list(value)
    else:
        return []
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text is not None:
            normalized = text.casefold()
            if normalized and normalized not in result:
                result.append(normalized)
    return result


def classify_url_page(url: str | None) -> UrlPageType:
    """Определить тип страницы по URL."""
    if not url:
        return "service"
    path = urlsplit(url).path.strip("/")
    if not path:
        return "main"
    lowered = path.casefold()
    if any(marker in lowered for marker in _ARTICLE_URL_MARKERS) or _DIGITS_ONLY.search(lowered):
        return "article"
    if any(marker in lowered for marker in _CATEGORY_URL_MARKERS):
        return "category"
    return "service"


def _title_terms(titles: Sequence[str]) -> list[TitleTerm]:
    counter: Counter[str] = Counter()
    for title in titles:
        tokens = _content_tokens(title)
        grams = set(tokens)
        grams.update(f"{left} {right}" for left, right in zip(tokens, tokens[1:], strict=False))
        counter.update(grams)
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return [TitleTerm(term=term, count=count) for term, count in ordered[:MAX_TITLE_TERMS]]
