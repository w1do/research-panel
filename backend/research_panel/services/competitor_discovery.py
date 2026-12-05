"""Pure algorithms for automatic competitor discovery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from research_panel.providers.base import CompetitorDomain, extract_domain

WEIGHT_SERP = 0.45
WEIGHT_THEME = 0.25
WEIGHT_COMMON = 0.15
WEIGHT_POSITION = 0.15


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
) -> list[Candidate]:
    """Merge SERP and provider signals, filter noise and score candidates."""
    hits_by_domain: dict[str, list[SerpHit]] = {}
    for hit in serp_hits:
        domain = normalize_domain(hit.domain)
        if domain:
            hits_by_domain.setdefault(domain, []).append(hit)
    providers_by_domain: dict[str, list[CompetitorDomain]] = {}
    for item in provider_domains:
        domain = normalize_domain(item.domain)
        if domain:
            providers_by_domain.setdefault(domain, []).append(item)

    domains = set(hits_by_domain) | set(providers_by_domain)
    candidates: list[Candidate] = []
    for domain in sorted(domains):
        hits = hits_by_domain.get(domain, [])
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
        best_hit = min(hits, key=lambda hit: hit.position) if hits else None
        best_url = best_hit.url if best_hit is not None else f"https://{domain}/"
        avg_position = sum(hit.position for hit in hits) / len(hits) if hits else None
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
        if semrush is not None:
            sources.append("semrush")

        signals: dict[str, Any] = {
            "serp_frequency": serp_frequency,
            "avg_position": avg_position,
            "serp_hits": [
                {"keyword": hit.keyword, "position": hit.position, "url": hit.url}
                for hit in sorted(hits, key=lambda hit: hit.position)
            ],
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
            avg_position=avg_position,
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
                    best_position=best_hit.position if best_hit is not None else None,
                    theme=theme,
                    common_keywords=common_keywords,
                    sources=sources,
                ),
            )
        )
    candidates.sort(key=lambda item: (-item.score, item.domain))
    return candidates


def score_candidate(
    *,
    serp_frequency: float | None,
    avg_position: float | None,
    theme: float | None,
    common_keywords: int | None,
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
    if not components:
        return 0.0
    total_weight = sum(weight for weight, _ in components)
    value = sum(weight * component for weight, component in components) / total_weight
    return round(_clamp(value), 4)


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _reason(
    *,
    hits: int,
    best_position: int | None,
    theme: float | None,
    common_keywords: int | None,
    sources: list[str],
) -> str:
    parts: list[str] = []
    if hits:
        position = f", лучшая позиция {best_position}" if best_position is not None else ""
        parts.append(f"в топе SERP по {hits} запросам{position}")
    if theme is not None:
        parts.append(f"тематичность Keys.so {theme:g}%")
    if common_keywords is not None:
        parts.append(f"{common_keywords} общих ключей")
    if not parts:
        return "Найден по данным провайдеров, но сигналы слабые."
    return f"Источники: {', '.join(sources)}. " + "; ".join(parts) + "."
