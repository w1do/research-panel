"""Pure competitor discovery scoring and filtering."""

from __future__ import annotations

from research_panel.providers.base import CompetitorDomain
from research_panel.services.competitor_discovery import (
    SerpHit,
    build_candidates,
    domain_is_excluded,
    normalize_domain,
    score_candidate,
)


def test_score_redistributes_weights_for_available_sources() -> None:
    serp_only = score_candidate(
        serp_frequency=1.0,
        avg_position=1.0,
        theme=None,
        common_keywords=None,
    )
    assert serp_only == 1.0

    keysso_and_serp = score_candidate(
        serp_frequency=1.0,
        avg_position=5.0,
        theme=25.0,
        common_keywords=None,
    )
    assert 0.0 < keysso_and_serp < 1.0


def test_build_candidates_merges_sources_and_best_url() -> None:
    hits = [
        SerpHit(keyword="seo", domain="best.ru", position=2, url="https://best.ru/seo"),
        SerpHit(keyword="audit", domain="best.ru", position=4, url="https://best.ru/audit"),
    ]
    providers = [
        CompetitorDomain(domain="best.ru", source="keysso", theme=40.0, common_keywords=10),
        CompetitorDomain(domain="best.ru", source="semrush", common_keywords=30, organic_traffic=100),
    ]

    candidates = build_candidates(
        serp_hits=hits,
        provider_domains=providers,
        serp_keyword_count=2,
        own_domain="own.ru",
        excluded_domains=["vk.com"],
        portal_pagesinindex=100000,
        portal_vis=50000,
    )

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.domain == "best.ru"
    assert candidate.best_url == "https://best.ru/seo"
    assert candidate.sources == ["serp", "keysso", "semrush"]
    assert candidate.score > 0
    assert "лучшая позиция 2" in candidate.reason


def test_exclusions_cover_own_subdomains_and_portals() -> None:
    assert domain_is_excluded("blog.own.ru", [], "own.ru") is True
    assert domain_is_excluded("own.ru", [], "own.ru") is True
    assert domain_is_excluded("sub.vk.com", ["vk.com"], "own.ru") is True
    assert domain_is_excluded("competitor.ru", ["vk.com"], "own.ru") is False

    candidates = build_candidates(
        serp_hits=[SerpHit(keyword="seo", domain="portal.ru", position=1, url="https://portal.ru/")],
        provider_domains=[CompetitorDomain(domain="portal.ru", source="keysso", pages_in_index=100001)],
        serp_keyword_count=1,
        own_domain="own.ru",
        excluded_domains=[],
        portal_pagesinindex=100000,
        portal_vis=50000,
    )
    assert candidates == []


def test_normalize_domain_accepts_urls() -> None:
    assert normalize_domain("https://www.Example.ru/path") == "example.ru"
    assert normalize_domain("WWW.Example.ru") == "example.ru"


def test_limit_query_hits_keeps_best_domains_and_top10() -> None:
    from research_panel.services.competitor_discovery import limit_query_hits

    hits = [
        SerpHit(keyword="q", domain="later.ru", position=10, url="https://later.ru/"),
        SerpHit(keyword="q", domain="top.ru", position=1, url="https://top.ru/"),
        SerpHit(keyword="q", domain="first.ru", position=2, url="https://first.ru/"),
    ]
    limited = limit_query_hits(hits, limit=2)
    assert {item.domain for item in limited} == {"top.ru", "first.ru"}
