"""Pure algorithms for automatic competitor discovery."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from research_panel.providers.base import CompetitorDomain, extract_domain

WEIGHT_SERP = 0.45
WEIGHT_THEME = 0.25
WEIGHT_COMMON = 0.15
WEIGHT_POSITION = 0.15
WEIGHT_BACKLINKS = 0.10


@dataclass(frozen=True, slots=True)
class SerpHit:
    """A domain's organic result for one keyword."""

    keyword: str
    domain: str
    position: int
    url: str


@dataclass(slots=True)
class Candidate:
    """Merged and scored competitor candidate."""

    domain: str
    url: str
    best_url: str
    score: float
    sources: list[str]
    signals: dict[str, Any]
    reason: str


@dataclass(frozen=True, slots=True)
class QueryRelevanceProfile:
    anchors: tuple[tuple[frozenset[str], ...], ...]
    generic: tuple[frozenset[str], ...]


_WORD_RE = re.compile(r"[a-zа-я0-9]+")
_SHORT_TERMS = frozenset({"ии", "ai", "gpt", "llm"})
_IGNORED_WORDS = (
    "без",
    "бы",
    "был",
    "была",
    "были",
    "было",
    "быть",
    "вам",
    "вас",
    "все",
    "где",
    "да",
    "для",
    "до",
    "его",
    "ее",
    "если",
    "есть",
    "еще",
    "же",
    "за",
    "из",
    "или",
    "им",
    "их",
    "к",
    "как",
    "когда",
    "кто",
    "ли",
    "между",
    "на",
    "над",
    "нам",
    "нас",
    "не",
    "нет",
    "ни",
    "но",
    "о",
    "об",
    "от",
    "она",
    "они",
    "оно",
    "перед",
    "по",
    "под",
    "после",
    "при",
    "про",
    "сам",
    "сама",
    "сами",
    "само",
    "самые",
    "с",
    "так",
    "там",
    "те",
    "то",
    "только",
    "туда",
    "тут",
    "у",
    "уже",
    "через",
    "чем",
    "что",
    "это",
)
_GENERIC_WORDS = (
    "авто",
    "адрес",
    "акция",
    "аренда",
    "бесплатно",
    "гарантия",
    "город",
    "доставка",
    "заказ",
    "заказать",
    "качественно",
    "компания",
    "куплю",
    "купить",
    "лучшие",
    "лучший",
    "магазин",
    "машина",
    "монтаж",
    "москва",
    "настройка",
    "недорого",
    "обслуживание",
    "онлайн",
    "официальный",
    "отзыв",
    "отзывы",
    "подбор",
    "продажа",
    "производство",
    "проектирование",
    "профессионально",
    "петербург",
    "работа",
    "работы",
    "разработка",
    "ремонт",
    "рядом",
    "сайт",
    "создание",
    "спб",
    "срочно",
    "сервис",
    "скидка",
    "стоимость",
    "стоимости",
    "телефон",
    "услуга",
    "услуги",
    "установить",
    "установка",
    "установке",
    "фирма",
    "центр",
    "цена",
    "цены",
)
_RAW_SYNONYM_GROUPS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("гбо", "газобаллонное", "газобаллонный", "газовое оборудование"),
        ("гбо", "газобаллонное", "газобаллонный", "газовое оборудование"),
    ),
    (
        ("ии", "нейросеть", "нейросети", "искусственный интеллект", "ai", "gpt", "llm"),
        ("ии", "нейросеть", "нейросети", "искусственный интеллект", "ai", "gpt", "llm"),
    ),
    (
        ("дизайн", "верстка", "интерфейс"),
        ("дизайн", "веб дизайн", "верстка", "интерфейс"),
    ),
)
_RU_SUFFIXES = (
    "иями",
    "ями",
    "ами",
    "ого",
    "его",
    "ому",
    "ему",
    "ыми",
    "ими",
    "иях",
    "ить",
    "еть",
    "ать",
    "ять",
    "ться",
    "ится",
    "ется",
    "ия",
    "оя",
    "ей",
    "ой",
    "ий",
    "ый",
    "ая",
    "яя",
    "ое",
    "ее",
    "ые",
    "ие",
    "ую",
    "юю",
    "ов",
    "ев",
    "ам",
    "ям",
    "ах",
    "ях",
    "ом",
    "ем",
    "им",
    "их",
    "ых",
    "лю",
    "ет",
    "ут",
    "ют",
    "ит",
    "ат",
    "ят",
    "а",
    "я",
    "ы",
    "и",
    "у",
    "ю",
    "е",
    "о",
    "ь",
    "й",
)


def normalize_domain(value: str) -> str:
    """Return a lowercase domain without ``www.`` or a scheme."""
    text = value.strip()
    if "://" in text:
        return extract_domain(text)
    return text.lower().removeprefix("www.").split("/", 1)[0].rstrip(".")


def domain_is_excluded(domain: str, excluded: list[str], own_domain: str | None) -> bool:
    """Match a domain against exact domains and their subdomains."""
    candidate = normalize_domain(domain)
    if not candidate:
        return True
    if own_domain and _is_same_or_subdomain(candidate, normalize_domain(own_domain)):
        return True
    return any(_is_same_or_subdomain(candidate, normalize_domain(item)) for item in excluded if item)


def _is_same_or_subdomain(domain: str, parent: str) -> bool:
    return bool(parent) and (domain == parent or domain.endswith(f".{parent}"))


def is_portal(
    domain_signal: CompetitorDomain | None,
    *,
    pagesinindex_threshold: int,
    vis_threshold: int,
) -> bool:
    """Detect a large portal by its index size or estimated traffic."""
    if domain_signal is None:
        return False
    pages = domain_signal.pages_in_index or 0
    visibility = domain_signal.visibility or 0
    return pages > pagesinindex_threshold or visibility > vis_threshold


def build_candidates(
    *,
    serp_hits: list[SerpHit],
    provider_domains: list[CompetitorDomain],
    serp_keyword_count: int,
    own_domain: str | None,
    excluded_domains: list[str],
    portal_pagesinindex: int,
    portal_vis: int,
    query_hits: list[SerpHit] | None = None,
    query_keyword_count: int = 0,
) -> list[Candidate]:
    """Merge SERP and provider signals, filter noise and score candidates."""
    hits_by_domain: dict[str, list[SerpHit]] = {}
    for hit in serp_hits:
        domain = normalize_domain(hit.domain)
        if domain:
            hits_by_domain.setdefault(domain, []).append(hit)
    query_hits_by_domain: dict[str, list[SerpHit]] = {}
    for hit in query_hits or []:
        domain = normalize_domain(hit.domain)
        if domain:
            query_hits_by_domain.setdefault(domain, []).append(hit)
    providers_by_domain: dict[str, list[CompetitorDomain]] = {}
    for item in provider_domains:
        domain = normalize_domain(item.domain)
        if domain:
            providers_by_domain.setdefault(domain, []).append(item)

    domains = set(hits_by_domain) | set(query_hits_by_domain) | set(providers_by_domain)
    candidates: list[Candidate] = []
    for domain in sorted(domains):
        hits = hits_by_domain.get(domain, [])
        query_rows = query_hits_by_domain.get(domain, [])
        provider_rows = providers_by_domain.get(domain, [])
        if domain_is_excluded(domain, excluded_domains, own_domain):
            continue
        keysso = next((row for row in provider_rows if row.source == "keysso"), None)
        semrush = next((row for row in provider_rows if row.source == "semrush"), None)
        if any(
            is_portal(row, pagesinindex_threshold=portal_pagesinindex, vis_threshold=portal_vis)
            for row in provider_rows
        ):
            continue
        all_hits = [*hits, *query_rows]
        best_hit = min(all_hits, key=lambda hit: hit.position) if all_hits else None
        best_url = best_hit.url if best_hit is not None else f"https://{domain}/"
        best_position = best_hit.position if best_hit is not None else None
        query_top10_hits = [hit for hit in query_rows if hit.position <= 10]
        query_frequency = (
            len(query_rows) / query_keyword_count if query_keyword_count > 0 and query_rows else None
        )
        if query_keyword_count > 0:
            total_keywords = serp_keyword_count + query_keyword_count
            serp_frequency = len(all_hits) / total_keywords if all_hits and total_keywords > 0 else None
        else:
            serp_frequency = len(hits) / serp_keyword_count if hits and serp_keyword_count > 0 else None
        theme = keysso.theme if keysso is not None else None
        common_keywords = (
            semrush.common_keywords
            if semrush is not None and semrush.common_keywords is not None
            else (keysso.common_keywords if keysso is not None else None)
        )
        sources = []
        if hits:
            sources.append("serp")
        if keysso is not None:
            sources.append("keysso")
        if semrush is not None or query_rows:
            sources.append("semrush")

        signals: dict[str, Any] = {
            "serp_frequency": serp_frequency,
            "avg_position": best_position,
            "best_position": best_position,
            "serp_hits": [
                {"keyword": hit.keyword, "position": hit.position, "url": hit.url}
                for hit in sorted(hits, key=lambda hit: hit.position)
            ],
            "query_hits": [
                {"keyword": hit.keyword, "position": hit.position, "url": hit.url}
                for hit in sorted(query_rows, key=lambda hit: hit.position)
            ],
            "query_top10_hits": len(query_top10_hits),
            "query_best_position": (min(hit.position for hit in query_rows) if query_rows else None),
            "query_frequency": query_frequency,
            "theme": theme,
            "common_keywords": common_keywords,
            "organic_keywords": (
                semrush.organic_keywords
                if semrush is not None
                else keysso.organic_keywords
                if keysso
                else None
            ),
            "organic_traffic": semrush.organic_traffic if semrush is not None else None,
            "visibility": keysso.visibility if keysso is not None else None,
            "pages_in_index": keysso.pages_in_index if keysso is not None else None,
            "percent": keysso.percent if keysso is not None else None,
            "top_positions": keysso.top_positions if keysso is not None else {},
        }
        score = score_candidate(
            serp_frequency=serp_frequency,
            avg_position=float(best_position) if best_position is not None else None,
            theme=theme,
            common_keywords=common_keywords,
        )
        candidates.append(
            Candidate(
                domain=domain,
                url=f"https://{domain}/",
                best_url=best_url,
                score=score,
                sources=sources,
                signals=signals,
                reason=_reason(
                    hits=len(hits),
                    query_hits=len(query_rows),
                    best_position=best_hit.position if best_hit is not None else None,
                    theme=theme,
                    common_keywords=common_keywords,
                    sources=sources,
                ),
            )
        )
    candidates.sort(key=lambda item: (-item.score, item.domain))
    return candidates


def limit_query_hits(hits: list[SerpHit], *, limit: int = 50) -> list[SerpHit]:
    """Keep hits of the top domains ranked by best position and top-10 count."""
    by_domain: dict[str, list[SerpHit]] = {}
    for hit in hits:
        domain = normalize_domain(hit.domain)
        if domain:
            by_domain.setdefault(domain, []).append(hit)
    ranked = sorted(
        by_domain,
        key=lambda domain: (
            min(hit.position for hit in by_domain[domain]),
            -sum(1 for hit in by_domain[domain] if hit.position <= 10),
            domain,
        ),
    )
    selected = set(ranked[: max(0, limit)])
    return [hit for hit in hits if normalize_domain(hit.domain) in selected]


def score_candidate(
    *,
    serp_frequency: float | None,
    avg_position: float | None,
    theme: float | None,
    common_keywords: int | None,
    authority: float | None = None,
) -> float:
    """Score a candidate with proportional weights for available sources."""
    components: list[tuple[float, float]] = []
    if serp_frequency is not None:
        components.append((WEIGHT_SERP, _clamp(serp_frequency)))
    if theme is not None:
        components.append((WEIGHT_THEME, _clamp(theme / 50)))
    if common_keywords is not None:
        components.append((WEIGHT_COMMON, _clamp(common_keywords / 20)))
    if avg_position is not None:
        components.append((WEIGHT_POSITION, _clamp(1 - (avg_position - 1) / 9)))
    if authority is not None:
        components.append((WEIGHT_BACKLINKS, _clamp(authority)))
    if not components:
        return 0.0
    total_weight = sum(weight for weight, _ in components)
    value = sum(weight * component for weight, component in components) / total_weight
    return round(_clamp(value), 4)


def authority_reason(reason: str, score: float | None) -> str:
    if score is None:
        return reason
    note = f"Авторитет домена по SemRush: {score:g}/100."
    return f"{reason} {note}".strip()


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _reason(
    *,
    hits: int,
    query_hits: int,
    best_position: int | None,
    theme: float | None,
    common_keywords: int | None,
    sources: list[str],
    authority: float | None = None,
) -> str:
    parts: list[str] = []
    if hits:
        position = f", лучшая позиция {best_position}" if best_position is not None else ""
        parts.append(f"в топе SERP по {hits} запросам{position}")
    if query_hits:
        position = f", лучшая позиция {best_position}" if best_position is not None else ""
        parts.append(f"в выдаче SemRush по {query_hits} запросам{position}")
    if theme is not None:
        parts.append(f"тематичность Keys.so {theme:g}%")
    if common_keywords is not None:
        parts.append(f"{common_keywords} общих ключей")
    if authority is not None:
        parts.append(f"авторитет {authority:g}/100")
    if not parts:
        return "Найден по данным провайдеров, но сигналы слабые."
    return f"Источники: {', '.join(sources)}. " + "; ".join(parts) + "."


def _tokenize(text: str) -> list[str]:
    normalized = text.casefold().replace("ё", "е")
    return _WORD_RE.findall(normalized)


def _accepted_token(token: str) -> bool:
    return len(token) >= 3 or token in _SHORT_TERMS


def _stem(token: str) -> str:
    word = token
    for suffix in _RU_SUFFIXES:
        if len(word) - len(suffix) >= 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    return word[:5]


def _phrase_stems(phrase: str) -> frozenset[str]:
    return frozenset(_stem(token) for token in _tokenize(phrase) if _accepted_token(token))


_IGNORED_STEMS = frozenset(_stem(word) for word in _IGNORED_WORDS)
_GENERIC_STEMS = frozenset(_stem(word) for word in _GENERIC_WORDS)
_SYNONYM_GROUPS = tuple(
    (
        tuple(stems for trigger in triggers if (stems := _phrase_stems(trigger))),
        tuple(stems for phrase in phrases if (stems := _phrase_stems(phrase))),
    )
    for triggers, phrases in _RAW_SYNONYM_GROUPS
)


def build_query_profile(query: str) -> QueryRelevanceProfile:
    tokens = [token for token in _tokenize(query) if _accepted_token(token)]
    token_stems = [_stem(token) for token in tokens]
    stem_set = set(token_stems)
    anchors: list[tuple[frozenset[str], ...]] = []
    generic: list[frozenset[str]] = []
    consumed: set[str] = set()
    for triggers, phrases in _SYNONYM_GROUPS:
        if not any(trigger and trigger <= stem_set for trigger in triggers):
            continue
        group_stems = set().union(*phrases) if phrases else set()
        if not group_stems.intersection(stem_set):
            continue
        consumed.update(group_stems)
        if phrases not in anchors:
            anchors.append(phrases)
    seen_generic: set[str] = set()
    seen_anchor: set[frozenset[str]] = set()
    for stem in token_stems:
        if stem in consumed or stem in _IGNORED_STEMS:
            continue
        if stem in _GENERIC_STEMS:
            if stem not in seen_generic:
                generic.append(frozenset({stem}))
                seen_generic.add(stem)
            continue
        concept = frozenset({stem})
        if concept not in seen_anchor:
            anchors.append((concept,))
            seen_anchor.add(concept)
    return QueryRelevanceProfile(anchors=tuple(anchors), generic=tuple(generic))


def _candidate_stems(candidate: str) -> set[str]:
    return {_stem(token) for token in _tokenize(candidate) if _accepted_token(token)}


def _concept_matches(stems: set[str], concept: tuple[frozenset[str], ...]) -> bool:
    return any(required <= stems for required in concept)


def relevance_score(
    candidate: str,
    query: str,
    *,
    profile: QueryRelevanceProfile | None = None,
) -> float:
    if not candidate.strip() or (profile is None and not query.strip()):
        return 0.0
    resolved = profile or build_query_profile(query)
    stems = _candidate_stems(candidate)
    if not stems:
        return 0.0
    if resolved.anchors:
        matched_anchors = sum(1 for concept in resolved.anchors if _concept_matches(stems, concept))
        if matched_anchors == 0:
            return 0.0
        anchor_ratio = matched_anchors / len(resolved.anchors)
        if resolved.generic:
            matched_generic = sum(1 for concept in resolved.generic if stems & concept)
            generic_ratio = matched_generic / len(resolved.generic)
        else:
            generic_ratio = 0.0
        return round(0.8 * anchor_ratio + 0.2 * generic_ratio, 4)
    if not resolved.generic:
        return 0.0
    matched = sum(1 for concept in resolved.generic if stems & concept)
    if matched == 0:
        return 0.0
    return round(matched / len(resolved.generic), 4)
