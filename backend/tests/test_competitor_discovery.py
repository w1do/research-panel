"""Pure competitor discovery scoring and filtering."""

from __future__ import annotations

import pytest

from research_panel.providers.base import CompetitorDomain
from research_panel.services.competitor_discovery import (
    SerpHit,
    build_candidates,
    domain_is_excluded,
    normalize_domain,
    relevance_score,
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


def test_relevance_score_filters_gbo_garbage() -> None:
    query = "Установка ГБО!"
    for candidate in (
        "дом ростов",
        "дом ру",
        "машина",
        "мерседес",
        "kia k5",
        "lenkino",
        "проверка авто",
        "авто ру",
        "дром",
    ):
        assert relevance_score(candidate, query) == 0.0, candidate
    for candidate in (
        "установка гбо цена",
        "гбо 4 поколение",
        "установка газобаллонного оборудования",
        "установка газового оборудования",
        "гбо на авто",
    ):
        assert relevance_score(candidate, query) > 0.0, candidate
    assert relevance_score("установка гбо цена", query) > relevance_score("гбо 4 поколение", query)


def test_relevance_score_synonyms_and_common_terms() -> None:
    query = "разработка ии агентов"
    for candidate in (
        "создание ии агентов",
        "разработка ai агентов",
        "нейросети для агентов",
        "разработка искусственного интеллекта",
    ):
        assert relevance_score(candidate, query) > 0.0, candidate
    for candidate in ("уборка квартир", "чат бот для сайта", "мерседес", "seo услуги москва"):
        assert relevance_score(candidate, query) == 0.0, candidate
    assert relevance_score("разработка ии агентов", query) > relevance_score("создание ии агентов", query)


def test_relevance_score_generic_only_query_fallback() -> None:
    query = "установка цена"
    assert relevance_score("установка", query) > 0.0
    assert relevance_score("цена под ключ", query) > 0.0
    assert relevance_score("установка цена", query) > relevance_score("установка", query)
    assert relevance_score("ремонт", query) == 0.0
    assert relevance_score("гбо 4 поколение", query) == 0.0


def test_relevance_score_normalizes_yo_punctuation_and_case() -> None:
    assert relevance_score("ГБО-4 поколение", "установка гбо") > 0.0
    assert relevance_score("нейросеть", "разработка ИИ") > 0.0
    assert relevance_score("установка газового оборудования", "установка гбо") > 0.0


def test_score_authority_redistributes_weights_and_keeps_base_score() -> None:
    base = score_candidate(
        serp_frequency=1.0,
        avg_position=1.0,
        theme=None,
        common_keywords=None,
    )
    without = score_candidate(
        serp_frequency=1.0,
        avg_position=1.0,
        theme=None,
        common_keywords=None,
        authority=None,
    )
    weak = score_candidate(
        serp_frequency=1.0,
        avg_position=1.0,
        theme=None,
        common_keywords=None,
        authority=0.2,
    )
    strong = score_candidate(
        serp_frequency=1.0,
        avg_position=1.0,
        theme=None,
        common_keywords=None,
        authority=1.0,
    )

    assert base == without == 1.0
    assert weak == pytest.approx(0.8857, abs=0.001)
    assert strong == pytest.approx(1.0, abs=0.001)
    assert strong > weak > 0.0


def test_authority_reason_appends_note_only_with_score() -> None:
    from research_panel.services.competitor_discovery import authority_reason

    base = "Источники: serp."
    assert authority_reason(base, None) == base
    assert authority_reason(base, 42.5) == f"{base} Авторитет домена по SemRush: 42.5/100."
