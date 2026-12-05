from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from research_panel.services.analysis import keyword_norm

from .constants import (
    _QUESTION_PREFIXES,
    COMMERCIAL_SHARE_INTENTS,
    DEFAULT_INTENT,
    FAQ_QUESTION_SHARE,
    MIN_TOKEN_LENGTH,
    Intent,
    IntentGroup,
    PageType,
)
from .markers import (
    _INTENT_ORDER,
    _WORD_RE,
    BRAND_MARKERS,
    CATALOG_MARKERS,
    COMMERCIAL_MARKERS,
    DIY_MARKERS,
    INFORMATIONAL_MARKERS,
    NAVIGATIONAL_DOMAIN_TOKENS,
    NAVIGATIONAL_MARKERS,
    NAVIGATIONAL_TOKENS,
    PRICE_MARKERS,
    SOFTWARE_MARKERS,
    TRANSACTIONAL_MARKERS,
)
from .models import (
    AnalysisKeyword,
)
from .snapshot import (
    _competitor_domains,
)
from .text import (
    _contains_phrase,
)


def detect_intent(
    keyword: str,
    *,
    brands: Iterable[str] | None = None,
    serp_hint: Intent | None = None,
) -> Intent:
    """Определить интент ключа по маркерам, брендам и подсказке выдачи."""
    normalized = keyword_norm(keyword)
    if not normalized:
        return DEFAULT_INTENT
    marked = marked_intent(normalized, normalized.split(), brands)
    if marked is not None:
        return marked
    if serp_hint is not None:
        return serp_hint
    return DEFAULT_INTENT


def marked_intent(
    normalized: str,
    tokens: Sequence[str],
    brands: Iterable[str] | None = None,
) -> Intent | None:
    """Вернуть интент по явным маркерам или None, если маркеров нет."""
    known = _brand_forms(BRAND_MARKERS) if brands is None else set(brands)
    if _is_navigational(normalized, tokens, known):
        return "navigational"
    if _contains_phrase(normalized, TRANSACTIONAL_MARKERS):
        return "transactional"
    if _contains_phrase(normalized, PRICE_MARKERS):
        return "commercial"
    if tokens and tokens[0] in _QUESTION_PREFIXES:
        return "informational"
    if _contains_phrase(normalized, COMMERCIAL_MARKERS):
        return "commercial"
    if _contains_phrase(normalized, DIY_MARKERS):
        return "informational"
    if _contains_phrase(normalized, INFORMATIONAL_MARKERS):
        return "informational"
    return None


def intent_group(intent: Intent) -> IntentGroup:
    """Свести интент к группе, которая служит границей кластера."""
    if intent in COMMERCIAL_SHARE_INTENTS:
        return "commercial"
    if intent == "navigational":
        return "navigational"
    return "informational"


def classify_page_type(intent: Intent, keywords: Sequence[AnalysisKeyword]) -> PageType:
    """Подобрать тип страницы по интенту, вопросам и маркерам каталога."""
    if not keywords:
        return "service"
    questions = sum(1 for item in keywords if _is_question(item))
    catalog = sum(1 for item in keywords if _is_catalog(item.keyword))
    if questions / len(keywords) >= FAQ_QUESTION_SHARE:
        return "faq"
    if catalog / len(keywords) >= FAQ_QUESTION_SHARE:
        return "category"
    if intent in {"commercial", "transactional"}:
        return "landing" if intent == "transactional" else "service"
    if intent == "navigational":
        return "landing"
    return "article"


def _is_question(item: AnalysisKeyword) -> bool:
    tokens = keyword_norm(item.keyword).split()
    return bool(tokens) and tokens[0] in _QUESTION_PREFIXES and item.intent == "informational"


def _is_catalog(keyword: str) -> bool:
    return _contains_phrase(keyword_norm(keyword), CATALOG_MARKERS)


def _is_brand_navigation(normalized: str, tokens: Sequence[str], brands: Iterable[str]) -> bool:
    if _contains_phrase(normalized, NAVIGATIONAL_MARKERS):
        return True
    brand_forms = set(brands) if isinstance(brands, frozenset) else _brand_forms(brands)
    for token in tokens:
        if token in brand_forms or token in NAVIGATIONAL_DOMAIN_TOKENS or token in NAVIGATIONAL_TOKENS:
            return True
    return False


def _is_navigational(normalized: str, tokens: Sequence[str], brands: Iterable[str]) -> bool:
    if _is_brand_navigation(normalized, tokens, brands):
        return True
    return _contains_phrase(normalized, SOFTWARE_MARKERS)


def _brand_forms(brands: Iterable[str]) -> set[str]:
    forms: set[str] = set()
    for brand in brands:
        normalized = keyword_norm(brand)
        if not normalized:
            continue
        forms.add(normalized)
        forms.update(token for token in _WORD_RE.findall(normalized) if len(token) >= MIN_TOKEN_LENGTH)
    return forms


def _brand_tokens(domains: Iterable[str]) -> list[str]:
    brands: list[str] = []
    for domain in domains:
        label = domain.split(".")[0].strip()
        if label and len(label) >= MIN_TOKEN_LENGTH and label not in brands:
            brands.append(label)
    return brands


def _dominant_intent(counter: Counter[Intent]) -> Intent:
    for intent in _INTENT_ORDER:
        if counter[intent] == max(counter.values()):
            return intent
    return DEFAULT_INTENT


def _own_brand_forms(own_domain: str | None) -> set[str]:
    if not own_domain:
        return set()
    label = own_domain.split(".")[0]
    return _brand_forms([own_domain, label])


def _topic_brands(data: Mapping[str, Any], own_domain: str | None) -> frozenset[str]:
    own = _own_brand_forms(own_domain)
    forms: set[str] = set(_brand_forms(BRAND_MARKERS)) - own
    forms.update(_brand_forms(_competitor_domains(data, own_domain)))
    return frozenset(forms - own)
