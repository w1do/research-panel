"""Unit tests for the deterministic keyword and competitor analysis."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import pytest

from research_panel.providers.base import DemandKeyword, DomainKeyword
from research_panel.services.analysis import (
    build_keywords_union,
    compute_missed,
    demand_from_keywords,
)
from research_panel.services.keyword_analysis import (
    GAP_DEPTH,
    RELEVANCE_THRESHOLD,
    AnalysisKeyword,
    _ambiguous_stems,
    _strong_stems,
    build_analysis,
    build_clusters,
    build_gaps,
    build_serp_patterns,
    classify_page_type,
    classify_url_page,
    detect_intent,
    intent_group,
    is_long_tail,
    keyword_priority,
    stem_token,
    to_analysis_payload,
)
from tests.conftest import fixture_json


def make_keyword(
    keyword: str,
    *,
    volume: int | None = None,
    own: int | None = None,
    coverage: dict[str, int | None] | None = None,
    priority_score: float = 50.0,
    intent: str = "commercial",
    relevance: float = 0.8,
    difficulty: int | None = None,
    cpc: float | None = None,
    competition: float | None = None,
    sources: list[str] | None = None,
) -> AnalysisKeyword:
    return AnalysisKeyword(
        keyword=keyword,
        volume=volume,
        difficulty=difficulty,
        cpc=cpc,
        competition=competition,
        sources=list(sources or []),
        intent=intent,  # type: ignore[arg-type]
        is_long_tail=is_long_tail(keyword, volume),
        competitors_count=len(coverage or {}),
        coverage=dict(coverage or {}),
        own_position=own,
        relevance=relevance,
        is_relevant=True,
        topic_fit="core",
        priority_score=priority_score,
        priority="high" if priority_score >= 30 else "medium",
        reason="",
    )


@pytest.mark.parametrize(
    ("keyword", "expected"),
    [
        ("пластиковые окна цена", "commercial"),
        ("стоимость монтажа окон", "commercial"),
        ("окна под ключ", "transactional"),
        ("купить пластиковые окна", "transactional"),
        ("внедрение ии в бизнес", "commercial"),
        ("сколько стоит окна", "commercial"),
        ("заказать монтаж окон", "transactional"),
        ("как выбрать пластиковые окна", "informational"),
        ("что такое стеклопакет", "informational"),
        ("почему потеют окна", "informational"),
        ("окна пвх отзывы", "informational"),
        ("примеры работ по окнам", "informational"),
        ("официальный сайт окон", "navigational"),
        ("личный кабинет вход", "navigational"),
        ("тильда вход", "navigational"),
        ("яндекс ии", "navigational"),
        ("пластиковые окна", "informational"),
        ("", "informational"),
    ],
)
def test_detect_intent_by_markers(keyword: str, expected: str) -> None:
    assert detect_intent(keyword) == expected


def test_detect_intent_uses_serp_hint_and_brands() -> None:
    assert detect_intent("окна пвх", serp_hint="commercial") == "commercial"
    assert detect_intent("site1 окна", brands=["site1"]) == "navigational"
    assert detect_intent("окна цена", brands=["site1"]) == "commercial"


def test_detect_intent_respects_supplied_brands() -> None:
    assert detect_intent("окна алиса", brands={"алиса"}) == "navigational"
    assert detect_intent("окна алиса", brands=set()) == "informational"
    assert detect_intent("окна алиса") == "navigational"


def test_keyword_priority_rewards_volume_and_gap() -> None:
    strong, strong_level = keyword_priority(
        volume=100_000,
        difficulty=10,
        competitors_count=4,
        competitor_total=5,
        best_competitor_position=1,
        own_position=None,
        relevance=1.0,
        topic_anchor=1.0,
    )
    weak, weak_level = keyword_priority(
        volume=10,
        difficulty=95,
        competitors_count=0,
        competitor_total=4,
        best_competitor_position=50,
        own_position=1,
        relevance=1.0,
    )

    assert strong == 100.0
    assert strong_level == "high"
    assert weak < 10
    assert weak_level == "low"


def test_keyword_priority_multiplies_by_relevance() -> None:
    base, _ = keyword_priority(
        volume=5_000,
        difficulty=60,
        competitors_count=2,
        competitor_total=4,
        best_competitor_position=5,
        own_position=25,
        relevance=1.0,
        topic_anchor=0.5,
    )
    halved, halved_level = keyword_priority(
        volume=5_000,
        difficulty=60,
        competitors_count=2,
        competitor_total=4,
        best_competitor_position=5,
        own_position=25,
        relevance=0.5,
        topic_anchor=0.5,
    )

    assert halved == pytest.approx(base / 2, abs=0.1)
    assert halved_level == "high"


def test_difficulty_adjusts_priority() -> None:
    def score(difficulty: int | None) -> float:
        return keyword_priority(
            volume=5_000,
            difficulty=difficulty,
            competitors_count=2,
            competitor_total=4,
            best_competitor_position=20,
            own_position=None,
            relevance=0.8,
            topic_anchor=0.5,
        )[0]

    neutral = score(50)

    assert score(10) > neutral > score(90)
    assert score(29) > neutral
    assert score(71) < neutral
    assert score(30) == pytest.approx(neutral)
    assert score(70) == pytest.approx(neutral)
    assert score(None) == pytest.approx(neutral)


def test_keyword_priority_levels_are_ordered() -> None:
    levels = [
        keyword_priority(
            volume=10,
            difficulty=95,
            competitors_count=0,
            competitor_total=4,
            best_competitor_position=50,
            own_position=1,
            relevance=1.0,
        )[1],
        keyword_priority(
            volume=5_000,
            difficulty=60,
            competitors_count=2,
            competitor_total=4,
            best_competitor_position=5,
            own_position=25,
            relevance=1.0,
            topic_anchor=0.5,
        )[1],
        keyword_priority(
            volume=100_000,
            difficulty=10,
            competitors_count=4,
            competitor_total=5,
            best_competitor_position=1,
            own_position=None,
            relevance=1.0,
            topic_anchor=1.0,
        )[1],
    ]

    assert levels == ["low", "high", "high"]


def test_gaps_classify_missing_weak_and_strong() -> None:
    keywords = [
        make_keyword("нет сайта", own=None, coverage={"a.ru": 2, "b.ru": 15}),
        make_keyword("отстаём", own=25, coverage={"a.ru": 3}),
        make_keyword("в топ-10 но ниже", own=8, coverage={"a.ru": 2}),
        make_keyword("лидируем", own=1, coverage={"a.ru": 5}),
        make_keyword("глубоко", own=None, coverage={"a.ru": 45}),
    ]

    gaps = build_gaps(keywords)
    by_keyword = {gap.keyword: gap for gap in gaps}

    assert set(by_keyword) == {"нет сайта", "отстаём", "в топ-10 но ниже"}
    assert by_keyword["нет сайта"].gap_type == "missing"
    assert by_keyword["нет сайта"].competitors_in_top == 2
    assert by_keyword["нет сайта"].best_competitor_position == 2
    assert by_keyword["нет сайта"].covered_by == ["a.ru", "b.ru"]
    assert by_keyword["отстаём"].gap_type == "weak"
    assert by_keyword["в топ-10 но ниже"].gap_type == "strong"
    assert all(
        gap.best_competitor_position is not None and gap.best_competitor_position <= GAP_DEPTH for gap in gaps
    )


def test_gaps_sorted_by_priority_score() -> None:
    keywords = [
        make_keyword("низкий", own=None, coverage={"a.ru": 1}, priority_score=10.0),
        make_keyword("высокий", own=None, coverage={"a.ru": 1}, priority_score=90.0),
        make_keyword("средний", own=None, coverage={"a.ru": 1}, priority_score=50.0),
    ]

    assert [gap.keyword for gap in build_gaps(keywords)] == ["высокий", "средний", "низкий"]


def test_stem_token_reduces_word_forms() -> None:
    assert stem_token("пластиковые") == stem_token("пластиковых")
    assert stem_token("окна") == "окн"
    assert stem_token("стол") == "стол"


def test_clusters_group_by_shared_stem() -> None:
    keywords = [
        make_keyword("пластиковые окна", volume=12000, coverage={"a.ru": 1}),
        make_keyword("пластиковых окон цена", volume=5400, coverage={"a.ru": 2}),
        make_keyword("монтаж окон", volume=2500, coverage={"b.ru": 2}),
    ]

    clusters = build_clusters(keywords)

    assert clusters
    names = {item.keyword for cluster in clusters for item in cluster.keywords}
    assert names == {"пластиковые окна", "пластиковых окон цена", "монтаж окон"}
    assert clusters[0].id == "cluster-1"
    assert clusters[0].main_keyword == "пластиковые окна"
    assert clusters[0].total_volume >= 12000
    assert clusters[0].competitors_covering


def test_clusters_split_unrelated_keywords() -> None:
    keywords = [
        make_keyword("монтаж окон", volume=2500),
        make_keyword("доставка пиццы", volume=8000),
    ]

    clusters = build_clusters(keywords)

    assert len(clusters) == 2
    assert clusters[0].main_keyword == "доставка пиццы"


def test_clusters_merge_by_domain_overlap() -> None:
    shared: dict[str, int | None] = {"a.ru": 1, "b.ru": 4}
    keywords = [
        make_keyword("доставка пиццы", volume=9000, coverage=shared),
        make_keyword("роллы суши", volume=3000, coverage=shared),
    ]

    clusters = build_clusters(keywords)

    assert len(clusters) == 1
    assert clusters[0].main_keyword == "доставка пиццы"
    assert len(clusters[0].keywords) == 2


def test_clusters_mark_question_cluster_as_faq() -> None:
    keywords = [
        make_keyword("как выбрать окна", volume=500, intent="informational"),
        make_keyword("почему потеют окна", volume=400, intent="informational"),
    ]

    clusters = build_clusters(keywords)

    assert clusters[0].page_type == "faq"
    assert clusters[0].dominant_intent == "informational"


def test_page_type_follows_intent_and_catalog_markers() -> None:
    commercial = [make_keyword("окна цена", volume=100, intent="commercial")]
    catalog = [make_keyword("купить окна", volume=100, intent="transactional")]
    questions = [make_keyword("как выбрать окна", volume=100, intent="informational")]
    navigational = [make_keyword("личный кабинет", volume=100, intent="navigational")]
    informational = [make_keyword("обзор рынка окон", volume=100, intent="informational")]

    assert classify_page_type("commercial", commercial) == "service"
    assert classify_page_type("transactional", catalog) == "category"
    assert classify_page_type("informational", informational) == "article"
    assert classify_page_type("navigational", navigational) == "landing"
    assert classify_page_type("informational", questions) == "faq"


def test_is_long_tail_by_words_and_volume() -> None:
    assert is_long_tail("окна пвх в рассрочку без переплат", 5000) is True
    assert is_long_tail("окна пвх", 50) is True
    assert is_long_tail("окна пвх", None) is False
    assert is_long_tail("окна пвх", 500) is False


def test_classify_url_page() -> None:
    assert classify_url_page("https://site.ru/") == "main"
    assert classify_url_page("https://site.ru") == "main"
    assert classify_url_page(None) == "service"
    assert classify_url_page("https://site.ru/blog/kak-vybrat") == "article"
    assert classify_url_page("https://site.ru/2026/01/okna") == "article"
    assert classify_url_page("https://site.ru/catalog/okna") == "category"
    assert classify_url_page("https://site.ru/montazh-okon") == "service"


def test_serp_patterns_measure_top_results() -> None:
    data: dict[str, Any] = {
        "params": {"query": "пластиковые окна"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://a.ru/",
                    "domain": "a.ru",
                    "title": "Пластиковые окна купить недорого",
                    "description": "Монтаж окон с гарантией",
                },
                {
                    "position": 2,
                    "url": "https://a.ru/okna",
                    "domain": "a.ru",
                    "title": "Пластиковые окна — цены",
                    "description": "Каталог окон",
                },
                {
                    "position": 3,
                    "url": "https://b.ru/blog/okna",
                    "domain": "b.ru",
                    "title": "Как выбрать пластиковые окна",
                    "description": "Инструкция по выбору",
                },
            ],
            "paa": ["Сколько стоит окно?"],
            "related_searches": ["окна цена"],
        },
    }

    patterns = build_serp_patterns(data, query="пластиковые окна")

    assert patterns.top_size == 3
    assert patterns.median_title_length is not None
    assert patterns.avg_title_length is not None
    assert patterns.avg_description_length is not None
    assert patterns.commercial_share + patterns.informational_share <= 1.0
    assert patterns.keyword_in_title_share == 1.0
    assert patterns.page_types == {"article": 1, "main": 1, "service": 1}
    assert patterns.repeated_domains == ["a.ru"]
    assert "пластиковые окна" in {term.term for term in patterns.frequent_title_terms}
    assert patterns.questions == ["Сколько стоит окно?"]
    assert patterns.related_searches == ["окна цена"]


def test_serp_patterns_handle_gaps_in_data() -> None:
    patterns = build_serp_patterns({}, query=None)

    assert patterns.top_size == 0
    assert patterns.avg_title_length is None
    assert patterns.median_title_length is None
    assert patterns.commercial_share == 0.0
    assert patterns.keyword_in_title_share == 0.0
    assert patterns.frequent_title_terms == []
    assert patterns.serp_features == []
    assert patterns.paa_present is None
    assert patterns.ai_overview_present is None


def test_build_analysis_merges_snapshot_sources() -> None:
    data: dict[str, Any] = {
        "params": {"query": "пластиковые окна"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "Пластиковые окна под ключ",
                    "description": "Монтаж пластиковых окон",
                }
            ],
            "paa": [],
            "related_searches": [],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "own": {
            "domain": "example.ru",
            "position": 12,
            "keywords": [{"keyword": "Пластиковые окна", "position": 12, "volume": 3000}],
        },
        "keywords_union": [
            {
                "keyword": "пластиковые окна",
                "volume": 12000,
                "difficulty": 62,
                "covered_by": [
                    {"domain": "site1.ru", "position": 1},
                    {"domain": "site2.ru", "position": 3},
                ],
            },
            {
                "keyword": "монтаж пластиковых окон",
                "volume": 2500,
                "covered_by": [{"domain": "site2.ru", "position": 2}],
            },
        ],
        "missed": [
            {
                "keyword": "ремонт пластиковых окон",
                "volume": 300,
                "source": "keysso",
                "covered_by": ["site1.ru"],
            },
        ],
    }

    result = build_analysis(data)
    by_keyword = {item.keyword: item for item in result.keywords}

    assert result.query == "пластиковые окна"
    assert result.own_domain == "example.ru"
    assert result.competitors == ["site1.ru", "site2.ru"]
    assert len(result.keywords) == 3
    windows = by_keyword["пластиковые окна"]
    assert windows.volume == 12000
    assert windows.difficulty == 62
    assert windows.own_position == 12
    assert windows.coverage == {"site1.ru": 1, "site2.ru": 3}
    assert windows.competitors_count == 2
    assert windows.relevance > 0.5
    assert windows.is_relevant is True
    assert by_keyword["ремонт пластиковых окон"].coverage == {"site1.ru": None}
    assert result.coverage_matrix.own_domain == "example.ru"
    assert sorted(result.coverage_matrix.domains) == ["site1.ru", "site2.ru"]
    assert 3 <= len(result.summary.insights) <= 7


def test_build_analysis_excludes_off_topic_keywords() -> None:
    data: dict[str, Any] = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "ИИ-агенты для бизнеса",
                    "description": "Разработка и внедрение ИИ-агентов",
                }
            ],
            "paa": [],
            "related_searches": [],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "внедрение ии в бизнес",
                "volume": 800,
                "covered_by": [{"domain": "site1.ru", "position": 3}, {"domain": "site2.ru", "position": 7}],
            },
            {
                "keyword": "алиса аи",
                "volume": 660109,
                "covered_by": [{"domain": "site1.ru", "position": 10}],
            },
            {
                "keyword": "тильда вход",
                "volume": 9000,
                "covered_by": [{"domain": "site2.ru", "position": 4}],
            },
            {
                "keyword": "почему не открывается",
                "volume": 287439,
                "covered_by": [{"domain": "site2.ru", "position": 29}],
            },
            {
                "keyword": "не работает сайт",
                "volume": 157352,
                "covered_by": [
                    {"domain": "site1.ru", "position": 26},
                    {"domain": "site2.ru", "position": 23},
                ],
            },
            {
                "keyword": "ии",
                "volume": None,
                "covered_by": [],
            },
        ],
        "missed": [{"keyword": "ии агенты", "volume": 57690, "source": "serpapi", "covered_by": []}],
    }

    result = build_analysis(data)
    relevant = {item.keyword for item in result.keywords}
    excluded = {item.keyword: item.reason for item in result.excluded_keywords}

    assert "внедрение ии в бизнес" in relevant
    assert "ии агенты" in relevant
    assert "алиса аи" not in relevant
    assert excluded["алиса аи"] == "navigational_brand"
    assert excluded["тильда вход"] == "navigational_brand"
    assert excluded["почему не открывается"] == "single_competitor_noise"
    assert excluded["не работает сайт"] == "off_topic"
    assert result.summary.excluded_count == 4
    assert result.summary.adjacent_count == 1
    assert all(item.relevance < RELEVANCE_THRESHOLD for item in result.excluded_keywords)
    assert [item.keyword for item in result.keywords if item.topic_fit == "adjacent"] == ["ии"]
    assert any("Отсеяно" in line for line in result.summary.insights)


def test_build_analysis_handles_empty_snapshot() -> None:
    result = build_analysis({})

    assert result.query is None
    assert result.own_domain is None
    assert result.competitors == []
    assert result.keywords == []
    assert result.excluded_keywords == []
    assert result.gaps == []
    assert result.clusters == []
    assert result.coverage_matrix.rows == []
    assert result.summary.total_keywords == 0
    assert len(result.summary.insights) >= 3
    assert json.dumps(to_analysis_payload(result), ensure_ascii=False)


def test_analysis_payload_is_json_serialisable() -> None:
    data: dict[str, Any] = {
        "params": {"query": "окна"},
        "keywords_union": [
            {"keyword": "окна цена", "volume": 100, "covered_by": [{"domain": "a.ru", "position": 1}]},
        ],
        "missed": [],
        "competitors": [{"domain": "a.ru"}],
        "serp": {"organic": []},
    }

    payload = to_analysis_payload(build_analysis(data))
    encoded = json.dumps(payload, ensure_ascii=False)

    assert json.loads(encoded)["summary"]["total_keywords"] == 1
    assert set(payload) == {
        "query",
        "own_domain",
        "own_position",
        "competitors",
        "keywords",
        "excluded_keywords",
        "opportunities",
        "pipeline",
        "gaps",
        "clusters",
        "coverage_matrix",
        "serp_patterns",
        "summary",
        "degradation",
        "quick_wins",
    }


def test_detect_intent_marks_commercial_business_markers() -> None:
    for keyword in (
        "внедрение ии агентов",
        "ии компании",
        "агентство ии",
        "интеграция ии",
        "разработка ии агентов",
        "услуги внедрения ии",
        "автоматизация бизнеса с ии",
    ):
        assert detect_intent(keyword) == "commercial", keyword
    for keyword in ("заказать ии агента", "ии агент под ключ", "купить ии"):
        assert detect_intent(keyword) == "transactional", keyword
    for keyword in ("сколько стоит ии агент", "ии агент цена"):
        assert detect_intent(keyword) == "commercial", keyword
    for keyword in ("как создать ии агента", "что такое ии агент"):
        assert detect_intent(keyword) == "informational", keyword


def test_clusters_merge_canonical_synonyms() -> None:
    keywords = [
        make_keyword("ии агенты", volume=50_000, priority_score=40.0),
        make_keyword("ai агент", volume=10_000, priority_score=38.0),
        make_keyword("ии для бизнеса", volume=7_000, priority_score=35.0),
        make_keyword("ai бизнес", volume=4_000, priority_score=33.0),
        make_keyword("ai для бизнеса", volume=3_000, priority_score=31.0),
    ]

    clusters = build_clusters(keywords)
    by_keyword = {item.keyword: cluster for cluster in clusters for item in cluster.keywords}

    assert by_keyword["ии агенты"].id == by_keyword["ai агент"].id
    assert by_keyword["ии для бизнеса"].id == by_keyword["ai бизнес"].id
    assert by_keyword["ии для бизнеса"].id == by_keyword["ai для бизнеса"].id
    assert by_keyword["ии агенты"].id != by_keyword["ии для бизнеса"].id
    assert {cluster.main_keyword for cluster in clusters} == {"ии агенты", "ии для бизнеса"}


def test_cluster_page_type_follows_commercial_volume() -> None:
    keywords = [
        make_keyword("внедрение ии агентов", volume=900, intent="commercial"),
        make_keyword("внедрение ии в бизнес", volume=800, intent="commercial"),
        make_keyword("заказать ии агента", volume=75, intent="transactional"),
    ]

    cluster = build_clusters(keywords)[0]

    assert cluster.dominant_intent == "commercial"
    assert cluster.page_type == "service"


def test_oversized_cluster_splits_by_specific_stem() -> None:
    keywords: list[AnalysisKeyword] = []
    for keyword in ("внедрение", "разработка", "создание"):
        for index in range(10):
            keywords.append(
                make_keyword(f"{keyword} ии агентов n{index}", volume=100, priority_score=40.0 - index)
            )

    clusters = build_clusters(keywords)

    assert len(clusters) >= 2
    assert all(len(cluster.keywords) <= 25 for cluster in clusters)
    for cluster in clusters:
        markers = {stem for item in cluster.keywords for stem in _distinguishing_stems(item.keyword)}
        assert len(markers) <= 1, (cluster.main_keyword, markers)


def _distinguishing_stems(keyword: str) -> set[str]:
    from research_panel.services.keyword_analysis import _relevance_stems

    return {
        stem for stem in _relevance_stems(keyword) if stem in {"внедрени", "разработк", "созда", "создат"}
    }


def test_clusters_never_mix_intent_groups() -> None:
    payload = to_analysis_payload(build_analysis(fixture_json("analysis_run1.json")))
    intents = {item["keyword"].lower(): item["intent"] for item in payload["keywords"]}

    for cluster in payload["clusters"]:
        groups = {intent_group(intents[item["keyword"].lower()]) for item in cluster["keywords"]}
        assert len(groups) == 1, (cluster["main_keyword"], groups)

    cluster_of = {
        item["keyword"].lower(): cluster for cluster in payload["clusters"] for item in cluster["keywords"]
    }
    assert cluster_of["кто такие ии агенты"]["id"] != cluster_of["внедрение ии агентов"]["id"]
    assert cluster_of["как создать ии агента"]["id"] != cluster_of["внедрение ии агентов"]["id"]
    assert intent_group(intents["кто такие ии агенты"]) == "informational"
    assert intent_group(intents["внедрение ии агентов"]) == "commercial"


def test_brand_navigation_is_excluded_and_software_is_adjacent() -> None:
    payload = to_analysis_payload(build_analysis(fixture_json("analysis_run1.json")))
    relevant = {item["keyword"].lower() for item in payload["keywords"] if item["topic_fit"] == "core"}
    adjacent = {item["keyword"].lower() for item in payload["keywords"] if item["topic_fit"] == "adjacent"}
    excluded = {item["keyword"].lower(): item["reason"] for item in payload["excluded_keywords"]}

    for keyword in ("ai агент claude", "ии агент для авито", "ии-агент алиса", "ии-агенты яндекс"):
        assert keyword not in relevant
        assert keyword not in adjacent
        assert excluded[keyword] == "navigational_brand"

    assert "ии-агент скачать" in adjacent
    assert "ии-агент скачать" not in relevant

    assert all(cluster["dominant_intent"] != "navigational" for cluster in payload["clusters"])
    assert all(
        cluster["page_type"] != "landing" or cluster["dominant_intent"] in {"commercial", "transactional"}
        for cluster in payload["clusters"]
    )


def test_diy_intent_stays_informational() -> None:
    payload = to_analysis_payload(build_analysis(fixture_json("analysis_run1.json")))
    intents = {item["keyword"].lower(): item["intent"] for item in payload["keywords"]}
    cluster_of = {
        item["keyword"].lower(): cluster for cluster in payload["clusters"] for item in cluster["keywords"]
    }

    assert intents["создать ии агента"] == "informational"
    assert intents["как создать ии агента"] == "informational"
    assert cluster_of["создать ии агента"]["id"] == cluster_of["как создать ии агента"]["id"]
    assert intents["заказать ии агента"] == "transactional"
    assert intents["разработка ai агентов"] == "commercial"


def test_commercial_cluster_splits_service_modifiers() -> None:
    keywords = [make_keyword("ии агенты", volume=50_000, priority_score=40.0)] + [
        make_keyword("ai агент", volume=10_000, priority_score=38.0),
        make_keyword("ии агенты для бизнеса", volume=8_000, priority_score=36.0),
        make_keyword("ии агенты цена", volume=5_000, priority_score=34.0),
        make_keyword("ии агенты отзывы", volume=4_000, priority_score=33.0),
        make_keyword("внедрение ии агентов", volume=900, priority_score=32.0),
        make_keyword("разработка ии агентов", volume=800, priority_score=31.0),
        make_keyword("заказать ии агента", volume=700, priority_score=30.0),
        make_keyword("ии агенты под ключ", volume=600, priority_score=29.0),
    ]

    clusters = build_clusters(keywords)
    cluster_of = {item.keyword: cluster for cluster in clusters for item in cluster.keywords}

    assert cluster_of["ии агенты"].id != cluster_of["внедрение ии агентов"].id
    assert cluster_of["разработка ии агентов"].id == cluster_of["внедрение ии агентов"].id
    assert cluster_of["заказать ии агента"].id == cluster_of["внедрение ии агентов"].id
    assert cluster_of["ии агенты цена"].id == cluster_of["ии агенты"].id
    assert cluster_of["внедрение ии агентов"].page_type in {"service", "landing"}


def test_untapped_demand_becomes_opportunity() -> None:
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "ИИ-агенты для бизнеса",
                    "description": "Разработка и внедрение",
                }
            ],
            "paa": [],
            "related_searches": [],
            "queries": ["ии агенты для бизнеса"],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "внедрение ии в бизнес",
                "volume": 800,
                "covered_by": [{"domain": "site1.ru", "position": 3}],
            }
        ],
        "missed": [],
        "demand": [
            {
                "keyword": "ии агенты для маркетплейсов",
                "volume": 900,
                "source": "semrush_fullsearch",
                "difficulty": 12,
            },
            {"keyword": "ии агенты", "volume": 5000, "source": "serp_suggest"},
        ],
    }

    result = build_analysis(data)
    opportunities = {item.keyword: item for item in result.opportunities}

    assert "ии агенты для маркетплейсов" in {item.keyword for item in result.keywords}
    assert opportunities["ии агенты для маркетплейсов"].sources == ["semrush_fullsearch"]
    assert opportunities["ии агенты для маркетплейсов"].volume == 900
    assert "ии агенты" in opportunities
    assert "внедрение ии в бизнес" not in opportunities
    assert result.summary.untapped_count == len(result.opportunities)
    assert any("не покрыт ни конкурентами" in line for line in result.summary.insights)


def test_untapped_skips_brand_navigation_and_low_volume() -> None:
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [
            {"keyword": "ии агенты алиса", "volume": 4000, "source": "semrush_fullsearch"},
            {"keyword": "ии агенты для склада", "volume": 10, "source": "semrush_fullsearch"},
            {"keyword": "ии агенты для склада и логистики", "volume": 300, "source": "keysso_similar"},
        ],
    }

    result = build_analysis(data)
    oppportunity_names = {item.keyword for item in result.opportunities}

    assert "ии агенты алиса" not in oppportunity_names
    assert "ии агенты для склада" not in oppportunity_names
    assert "ии агенты для склада и логистики" in oppportunity_names


def test_keyword_metrics_merge_from_all_sources() -> None:
    data = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": ["пластиковые окна"]},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [
            {
                "keyword": "пластиковые окна",
                "volume": 12000,
                "difficulty": 40,
                "cpc": 0.9,
                "competition": 0.3,
                "source": "keysso",
                "covered_by": [{"domain": "site1.ru", "position": 3}],
            }
        ],
        "missed": [],
        "demand": [
            {
                "keyword": "пластиковые окна",
                "volume": 12000,
                "difficulty": 20,
                "cpc": 0.5,
                "competition": 0.1,
                "source": "semrush_fullsearch",
            }
        ],
    }

    result = build_analysis(data)
    keyword = next(item for item in result.keywords if item.keyword == "пластиковые окна")

    assert keyword.difficulty == 40
    assert keyword.cpc == 0.9
    assert keyword.competition == 0.3
    assert keyword.sources == ["keysso_competitor", "semrush_fullsearch"]


def test_keyword_without_metrics_keeps_null_fields() -> None:
    data = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [],
        "keywords_union": [],
        "missed": [{"keyword": "пластиковые окна цена", "volume": 3000, "source": "serp_paa"}],
        "demand": [],
    }

    result = build_analysis(data)
    keyword = next(item for item in result.keywords if item.keyword == "пластиковые окна цена")

    assert keyword.difficulty is None
    assert keyword.cpc is None
    assert keyword.competition is None
    assert keyword.sources == ["serp_paa"]


def test_topic_fit_requires_strong_stem() -> None:
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "ИИ-агенты для бизнеса",
                    "description": "Внедрение ИИ-агентов под ключ",
                }
            ],
            "paa": [],
            "related_searches": [],
            "queries": ["ии агенты для бизнеса"],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "ии агенты",
                "volume": 5000,
                "sources": ["keysso_competitor", "semrush_competitor"],
                "covered_by": [{"domain": "site1.ru", "position": 3}, {"domain": "site2.ru", "position": 7}],
            }
        ],
        "missed": [],
        "demand": [
            {"keyword": "ии агенты под ключ", "volume": 300, "source": "semrush_fullsearch"},
            {"keyword": "принципал и агент", "volume": 900, "source": "semrush_fullsearch"},
            {"keyword": "комедии про шпионов и агентов", "volume": 800, "source": "semrush_fullsearch"},
        ],
    }

    result = build_analysis(data)
    fits = {item.keyword: item.topic_fit for item in result.keywords}
    excluded = {item.keyword: item.reason for item in result.excluded_keywords}

    assert fits["ии агенты"] == "core"
    assert fits["ии агенты под ключ"] == "core"
    assert "принципал и агент" not in fits
    assert excluded["принципал и агент"] in {"off_topic", "single_competitor_noise", "ambiguous_stem"}
    assert excluded["комедии про шпионов и агентов"] in {
        "off_topic",
        "single_competitor_noise",
        "ambiguous_stem",
    }


def test_strong_stems_are_derived_from_query() -> None:
    data = {
        "params": {"query": "пластиковые окна для дачи"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "Пластиковые окна для дачи",
                    "description": "Монтаж окон пвх под ключ",
                }
            ],
            "paa": [],
            "related_searches": [],
            "queries": ["пластиковые окна для дачи"],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "пластиковые окна цена",
                "volume": 9000,
                "covered_by": [{"domain": "site1.ru", "position": 2}, {"domain": "site2.ru", "position": 5}],
            }
        ],
        "missed": [],
        "demand": [
            {"keyword": "окна в европу", "volume": 700, "source": "semrush_fullsearch"},
            {"keyword": "пластиковые окна цена", "volume": 9000, "source": "semrush_fullsearch"},
        ],
    }

    result = build_analysis(data)
    fits = {item.keyword: item.topic_fit for item in result.keywords}
    excluded = {item.keyword: item.reason for item in result.excluded_keywords}
    strong = _strong_stems(data, query="пластиковые окна для дачи")

    assert {"окн", "пластиков", "дач"} <= strong
    assert fits["пластиковые окна цена"] in {"core", "adjacent"}
    assert "окна в европу" not in fits
    assert excluded["окна в европу"] in {"off_topic", "single_competitor_noise", "ambiguous_stem"}


def test_topic_synonyms_setting_extends_strong_stems() -> None:
    plain = _strong_stems({"params": {"query": "пластиковые окна"}}, query="пластиковые окна")
    extended = _strong_stems(
        {"params": {"query": "пластиковые окна"}, "topic_synonyms": {"окна": ["евроокна"]}},
        query="пластиковые окна",
    )

    assert "евроокн" not in plain
    assert "евроокн" in extended


def _ambiguous_demand_rows() -> list[dict[str, Any]]:
    noise = [
        "принципал и агент",
        "принципалы и агенты",
        "агент по недвижимости",
        "страховой агент вакансии",
        "агент дин сериал",
        "агенты щит смотреть",
        "снять квартиру без агентов",
        "касперский агент установка",
        "агент 007 фильм",
        "иностранный агент список",
    ]
    return [
        *({"keyword": keyword, "volume": 900, "source": "semrush_fullsearch"} for keyword in noise),
        {"keyword": "ии агент для продаж", "volume": 400, "source": "semrush_fullsearch"},
        {"keyword": "нейросети для бизнеса", "volume": 300, "source": "semrush_fullsearch"},
    ]


def test_excluded_sample_keeps_every_reason() -> None:
    loud = [
        {"keyword": f"алиса ии вариант {index}", "volume": 100_000 - index, "source": "serp_suggest"}
        for index in range(120)
    ]
    quiet = [
        {"keyword": keyword, "volume": 3, "source": "semrush_fullsearch"}
        for keyword in (
            "принципал и агент",
            "агент по недвижимости",
            "страховой агент вакансии",
            "агент дин сериал",
            "казино автоматы ии",
        )
    ]
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [*loud, *quiet],
    }

    result = build_analysis(data)
    reasons = {item.reason for item in result.excluded_keywords}
    low_volume = {item.keyword for item in result.excluded_keywords if item.volume == 3}

    assert len(result.excluded_keywords) == 100
    assert len(reasons) >= 2
    assert "принципал и агент" in low_volume
    assert result.summary.excluded_by_reason["ambiguous_stem"] >= 1
    assert sum(result.summary.excluded_by_reason.values()) == result.summary.excluded_count


def test_excluded_by_reason_counts_full_set() -> None:
    demand = [
        {"keyword": "алиса ии", "volume": 90_000, "source": "serp_suggest"},
        {"keyword": "ии агенты", "volume": 5_000, "source": "keysso_similar"},
        {"keyword": "принципал и агент", "volume": 7, "source": "semrush_fullsearch"},
        {"keyword": "агент по недвижимости", "volume": 6, "source": "semrush_fullsearch"},
    ]
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "ии агенты",
                "volume": 5_000,
                "covered_by": [{"domain": "site1.ru", "position": 3}, {"domain": "site2.ru", "position": 9}],
            }
        ],
        "missed": [],
        "demand": demand,
    }

    result = build_analysis(data)
    totals = result.summary.excluded_by_reason

    assert totals["navigational_brand"] == 1
    assert totals["ambiguous_stem"] == 2
    assert sum(totals.values()) == result.summary.excluded_count
    assert result.summary.excluded_count == 3


def test_ambiguous_stem_is_excluded_as_off_topic() -> None:
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/",
                    "domain": "site1.ru",
                    "title": "ИИ-агенты для бизнеса",
                    "description": "Внедрение ИИ-агентов и нейросетей под ключ",
                }
            ],
            "paa": [],
            "related_searches": [],
            "queries": ["ии агенты для бизнеса"],
        },
        "competitors": [{"domain": "site1.ru"}, {"domain": "site2.ru"}],
        "keywords_union": [
            {
                "keyword": "ии агенты",
                "volume": 5000,
                "covered_by": [{"domain": "site1.ru", "position": 3}, {"domain": "site2.ru", "position": 7}],
            }
        ],
        "missed": [],
        "demand": _ambiguous_demand_rows(),
    }

    result = build_analysis(data)
    fits = {item.keyword: item.topic_fit for item in result.keywords}
    excluded = {item.keyword: item.reason for item in result.excluded_keywords}
    strong = _strong_stems(data, query="ии агенты для бизнеса")
    ambiguous = _ambiguous_stems(data, strong_stems=strong)

    assert "агент" in strong
    assert ambiguous == frozenset({"агент"})
    assert "принципал и агент" not in fits
    assert excluded["принципал и агент"] == "ambiguous_stem"
    assert fits["ии агент для продаж"] in {"core", "adjacent"}
    assert fits["нейросети для бизнеса"] in {"core", "adjacent"}


def test_untapped_accepts_serp_suggestions_without_volume() -> None:
    data = {
        "params": {"query": "пластиковые окна"},
        "serp": {
            "organic": [],
            "paa": [],
            "related_searches": [],
            "suggestions": ["пластиковые окна для дачи"],
            "queries": ["пластиковые окна"],
        },
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [
            {"keyword": "пластиковые окна для дачи", "volume": None, "source": "serp_suggest"},
            {
                "keyword": "пластиковые окна для бани",
                "volume": 0,
                "difficulty": 21,
                "cpc": 0.4,
                "source": "semrush_fullsearch",
            },
            {"keyword": "пластиковые окна без монтажа", "volume": 0, "source": "keysso_competitor"},
        ],
    }

    result = build_analysis(data)
    opportunities = {item.keyword: item for item in result.opportunities}

    assert "пластиковые окна для дачи" in opportunities
    assert opportunities["пластиковые окна для дачи"].volume is None
    assert "подсказками" in opportunities["пластиковые окна для дачи"].reason
    assert "пластиковые окна для бани" in opportunities
    assert opportunities["пластиковые окна для бани"].difficulty == 21
    assert "пластиковые окна без монтажа" not in opportunities


def test_semrush_tail_reaches_keywords_with_metrics() -> None:
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": ["ии агенты для бизнеса"]},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [
            {
                "keyword": "нейросеть для бизнеса",
                "volume": 0,
                "difficulty": 0,
                "cpc": 0.62,
                "competition": 0.86,
                "source": "semrush_fullsearch",
            }
        ],
    }

    result = build_analysis(data)
    keyword = next(item for item in result.keywords if item.keyword == "нейросеть для бизнеса")
    opportunity = next(item for item in result.opportunities if item.keyword == "нейросеть для бизнеса")

    assert keyword.topic_fit == "core"
    assert keyword.difficulty == 0
    assert keyword.cpc == 0.62
    assert keyword.competition == 0.86
    assert "semrush_fullsearch" in keyword.sources
    assert opportunity.cpc == 0.62


def test_demand_rows_survive_row_limit() -> None:
    union = [
        {
            "keyword": f"ии агенты вариант {index}",
            "volume": 200_000,
            "source": "keysso",
            "covered_by": [{"domain": "site1.ru", "position": 3}],
        }
        for index in range(1600)
    ]
    data = {
        "params": {"query": "ии агенты для бизнеса"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": union,
        "missed": [],
        "demand": [
            {
                "keyword": "ии агенты для склада",
                "volume": 90,
                "difficulty": 15,
                "cpc": 0.3,
                "source": "semrush_fullsearch",
            }
        ],
    }

    result = build_analysis(data)
    keywords = {item.keyword: item for item in result.keywords}

    assert "ии агенты для склада" in keywords
    assert keywords["ии агенты для склада"].sources == ["semrush_fullsearch"]
    assert keywords["ии агенты для склада"].difficulty == 15
    assert any("keysso_competitor" in item.sources for item in result.keywords)


def test_legacy_demand_source_is_normalised() -> None:
    data = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [],
        "keywords_union": [],
        "missed": [{"keyword": "пластиковые окна недорого", "volume": 2000, "source": "keysso"}],
        "demand": [],
    }

    result = build_analysis(data)
    keyword = next(item for item in result.keywords if item.keyword == "пластиковые окна недорого")

    assert keyword.sources == ["keysso_similar"]


def test_opportunities_carry_provider_metrics() -> None:
    data = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [
            {
                "keyword": "пластиковые окна для дачи",
                "volume": 900,
                "difficulty": 18,
                "cpc": 0.42,
                "competition": 0.12,
                "source": "semrush_fullsearch",
            }
        ],
    }

    result = build_analysis(data)
    opportunity = result.opportunities[0]

    assert opportunity.difficulty == 18
    assert opportunity.cpc == 0.42
    assert opportunity.competition == 0.12
    assert opportunity.sources == ["semrush_fullsearch"]


def test_pipeline_stages_are_parsed_from_snapshot() -> None:
    data = {
        "params": {"query": "окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": ["окна"]},
        "competitors": [],
        "keywords_union": [],
        "missed": [],
        "demand": [],
        "pipeline": [
            {
                "name": "demand",
                "source": "semrush+keysso",
                "status": "success",
                "items": 12,
                "duration_ms": 40,
                "notes": "сиды: окна",
            },
            {
                "name": "serp",
                "source": "serpapi",
                "status": "partial",
                "items": 3,
                "duration_ms": 15,
                "notes": None,
            },
        ],
    }

    result = build_analysis(data)
    payload = to_analysis_payload(result)

    assert [stage.name for stage in result.pipeline] == ["demand", "serp"]
    assert result.pipeline[0].items == 12
    assert result.pipeline[0].notes == "сиды: окна"
    assert result.pipeline[1].status == "partial"
    assert payload["pipeline"][0]["source"] == "semrush+keysso"


def test_real_snapshot_excerpt_filters_visibility_noise() -> None:
    """Эталонная выжимка реального прогона: мусор видимости крупных доменов отсеивается."""
    payload = to_analysis_payload(build_analysis(fixture_json("analysis_run1.json")))
    relevant = {item["keyword"].lower() for item in payload["keywords"]}
    excluded = {item["keyword"].lower(): item["reason"] for item in payload["excluded_keywords"]}

    for noise in ("алиса аи", "алиса ай", "яндекс ии", "тильда вход"):
        assert noise not in relevant
        assert excluded[noise] == "navigational_brand"
    for noise in ("почему не открывается", "админок", "создать данные"):
        assert noise not in relevant
        assert excluded[noise] == "single_competitor_noise"

    for topic in ("ии агенты", "внедрение ии в бизнес", "разработка ии агентов для бизнеса"):
        assert topic in relevant, topic
        item = next(entry for entry in payload["keywords"] if entry["keyword"].lower() == topic)
        assert item["relevance"] >= RELEVANCE_THRESHOLD
        assert item["is_relevant"] is True

    top = payload["keywords"][:5]
    assert any("ии агент" in item["keyword"].lower() for item in top)
    assert payload["summary"]["excluded_count"] > len(payload["keywords"])
    assert all(item["priority"] in {"high", "medium", "low"} for item in payload["keywords"])
    assert payload["clusters"]
    assert payload["clusters"][0]["page_type"] in {"service", "landing", "category", "article", "faq"}
    assert any("Страницы под первоочередную работу" in line for line in payload["summary"]["insights"])


def test_real_snapshot_excerpt_keeps_adjacent_and_merges_synonyms() -> None:
    """Приёмка второго раунда: синонимы склеены, интенты верные, смежные отделены от отсева."""
    payload = to_analysis_payload(build_analysis(fixture_json("analysis_run1.json")))
    adjacent = {
        item["keyword"].lower(): item for item in payload["keywords"] if item["topic_fit"] == "adjacent"
    }
    excluded = {item["keyword"].lower(): item["reason"] for item in payload["excluded_keywords"]}
    clusters = payload["clusters"]
    cluster_of = {item["keyword"].lower(): cluster for cluster in clusters for item in cluster["keywords"]}

    assert cluster_of["ии агенты"]["id"] == cluster_of["ai агент"]["id"]
    for keyword in ("ии для бизнеса", "ai бизнес", "ai для бизнеса"):
        if keyword in cluster_of:
            assert cluster_of[keyword]["id"] == cluster_of["ии для бизнеса"]["id"]

    intents = {item["keyword"].lower(): item["intent"] for item in payload["keywords"]}
    assert intents["внедрение ии в бизнес"] == "commercial"
    assert intents["заказать ии агента"] == "transactional"
    assert intents["ии для бизнеса под ключ"] == "transactional"
    assert intents["ии компании"] == "commercial"
    service_clusters = {
        cluster["main_keyword"]
        for cluster in clusters
        if cluster["dominant_intent"] in {"commercial", "transactional"}
    }
    assert service_clusters
    assert all(
        cluster["page_type"] in {"service", "landing", "category"}
        for cluster in clusters
        if cluster["dominant_intent"] in {"commercial", "transactional"}
    )

    for keyword in ("ии бот", "ai боты", "ии ассистент"):
        assert keyword in adjacent, keyword
        assert adjacent[keyword]["is_relevant"] is False
        assert keyword not in cluster_of
        assert keyword not in excluded
    for keyword in ("алиса аи", "тильда вход", "ии бесплатно", "бесплатные ии"):
        if keyword in excluded:
            assert keyword not in adjacent

    singleton_count = sum(1 for cluster in clusters if len(cluster["keywords"]) == 1)
    assert singleton_count <= 3
    assert any(len(cluster["keywords"]) >= 3 for cluster in clusters)
    assert payload["summary"]["adjacent_count"] == len(adjacent)
    assert any("смежными" in line for line in payload["summary"]["insights"])


def test_analysis_keeps_v4_fields_and_aggregates_serp_features() -> None:
    domain_keywords = {
        "site1.ru": {
            "пластиковые окна цена": DomainKeyword(
                keyword="пластиковые окна цена",
                position=4,
                volume=900,
                volume_source="google",
                url="https://site1.ru/montazh",
                traffic=120.0,
                traffic_source="semrush",
                source="semrush",
                difficulty=41,
                cpc=1.2,
                competition=0.35,
                results=99000,
                intents=["commercial"],
                position_previous=6,
                position_change=-2,
                serp_features=["sitelinks", "people_also_ask"],
                trends=[10, 20, 30],
                paa=True,
                ai_overview=False,
            ),
        }
    }
    union = build_keywords_union(domain_keywords, own_domain="own.ru")
    demand_items = demand_from_keywords(
        [
            DemandKeyword(
                keyword="пластиковые окна под ключ",
                volume=3000,
                source="semrush_fullsearch",
                difficulty=52,
                cpc=0.9,
                competition=0.4,
                results=55000,
                serp_intent="commercial",
                intents=["commercial", "informational"],
                position_previous=5,
                position_change=-1,
                serp_features=["ai_overview"],
                trends=[11, 22, 33],
                traffic=150,
                paa=True,
                ai_overview=True,
            )
        ],
        source="semrush_fullsearch",
    )
    missed = compute_missed(
        demand_items,
        domain_keywords,
        main_query="пластиковые окна",
        own_domain="own.ru",
    )
    data: dict[str, Any] = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": ["пластиковые окна"]},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [asdict(item) for item in union],
        "missed": [asdict(item) for item in missed],
        "demand": [],
    }

    result = build_analysis(data)
    union_keyword = next(item for item in result.keywords if item.keyword == "пластиковые окна цена")
    assert union_keyword.intents == ["commercial"]
    assert union_keyword.position_previous == 6
    assert union_keyword.traffic == 120
    assert union_keyword.serp_features == ["sitelinks", "people_also_ask"]
    assert union_keyword.trends == [10, 20, 30]
    assert union_keyword.difficulty == 41
    assert union_keyword.cpc == 1.2
    assert union_keyword.competition == 0.35
    missed_keyword = next(item for item in result.keywords if item.keyword == "пластиковые окна под ключ")
    assert missed_keyword.intents == ["commercial", "informational"]
    assert missed_keyword.position_previous == 5
    assert missed_keyword.traffic == 150
    assert missed_keyword.serp_features == ["ai_overview"]
    assert missed_keyword.trends == [11, 22, 33]
    assert missed_keyword.difficulty == 52
    assert missed_keyword.cpc == 0.9
    assert missed_keyword.competition == 0.4
    assert result.serp_patterns.serp_features == [
        "ai_overview",
        "people_also_ask",
        "sitelinks",
    ]
    assert result.serp_patterns.paa_present is True
    assert result.serp_patterns.ai_overview_present is True


def test_build_analysis_applies_saved_keyword_metrics() -> None:
    data: dict[str, Any] = {
        "params": {"query": "пластиковые окна"},
        "serp": {"organic": [], "paa": [], "related_searches": [], "queries": []},
        "competitors": [{"domain": "site1.ru"}],
        "keywords_union": [],
        "missed": [],
        "demand": [
            {
                "keyword": "пластиковые окна",
                "volume": None,
                "source": "semrush_fullsearch",
                "difficulty": None,
            }
        ],
    }
    metrics = {
        "пластиковые окна": {
            "keyword_difficulty": 10,
            "search_volume": 12000,
            "cpc": 0.7,
            "intents": ["commercial"],
            "trends": [1, 2, 3],
            "serp_features": ["people_also_ask"],
        }
    }

    baseline = build_analysis(data)
    enriched = build_analysis(data, keyword_metrics=metrics)
    base_keyword = next(item for item in baseline.keywords if item.keyword == "пластиковые окна")
    keyword = next(item for item in enriched.keywords if item.keyword == "пластиковые окна")

    assert keyword.difficulty == 10
    assert keyword.volume == 12000
    assert keyword.cpc == 0.7
    assert keyword.intents == ["commercial"]
    assert keyword.trends == [1, 2, 3]
    assert keyword.serp_features == ["people_also_ask"]
    assert keyword.priority_score > base_keyword.priority_score


def _semrush_snapshot() -> dict[str, Any]:
    return {
        "params": {"query": "пластиковые окна"},
        "serp": {
            "organic": [
                {
                    "position": 1,
                    "url": "https://site1.ru/okna",
                    "domain": "site1.ru",
                    "title": "Пластиковые окна под ключ",
                    "description": "Монтаж пластиковых окон",
                }
            ],
            "paa": [],
            "related_searches": [],
        },
        "competitors": [{"domain": "site1.ru"}],
        "own": {
            "domain": "own.ru",
            "keywords": [
                {"keyword": "пластиковые окна", "position": 12, "volume": 12000},
            ],
        },
        "keywords_union": [
            {
                "keyword": "пластиковые окна",
                "volume": 12000,
                "covered_by": [{"domain": "site1.ru", "position": 2}],
            },
            {
                "keyword": "монтаж пластиковых окон",
                "volume": 2100,
                "covered_by": [{"domain": "site1.ru", "position": 3}],
            },
        ],
        "missed": [],
        "demand": [],
    }


def _semrush_insights() -> dict[str, list[dict[str, Any]]]:
    return {
        "gap": [
            {
                "competitor": "site1.ru",
                "own_domain": "own.ru",
                "gap_type": "missing",
                "month": "2026-12",
                "limit": 50,
                "offset": 0,
                "items": [
                    {
                        "keyword": "монтаж пластиковых окон",
                        "gap_type": "missing",
                        "competitor_position": 3,
                        "own_position": None,
                        "competitor_url": "https://site1.ru/okna",
                        "own_url": None,
                        "volume": 2100,
                        "keyword_difficulty": 47,
                        "intents": ["commercial"],
                    },
                    {
                        "keyword": "установка пластиковых окон",
                        "gap_type": "missing",
                        "competitor_position": 4,
                        "own_position": None,
                        "competitor_url": "https://site1.ru/montazh",
                        "own_url": None,
                        "volume": 1800,
                        "keyword_difficulty": 25,
                        "intents": ["commercial", "informational"],
                    },
                    {
                        "keyword": "пластиковые окна",
                        "gap_type": "common",
                        "competitor_position": 2,
                        "own_position": 12,
                        "volume": 12000,
                        "competitor_url": "https://site1.ru/okna",
                        "own_url": "https://own.ru/okna",
                    },
                    {
                        "keyword": "чужая тема",
                        "gap_type": "missing",
                        "competitor_position": 3,
                        "own_position": None,
                        "volume": 900,
                    },
                ],
            }
        ],
        "pages": [
            {
                "domain": "own.ru",
                "month": "2026-12",
                "limit": 100,
                "offset": 0,
                "items": [
                    {
                        "url": "https://own.ru/uslugi/пластиковые-окна",
                        "organic_positions": 120,
                        "organic_traffic": 2500,
                        "traffic_percent": 12.5,
                        "intent_breakdown": {"commercial": 4},
                    },
                    {
                        "url": "https://own.ru/монтаж-пластиковых-окон",
                        "organic_positions": 45,
                        "organic_traffic": 4000,
                        "traffic_percent": 20.0,
                        "intent_breakdown": {"commercial": 2},
                    },
                    {
                        "url": "https://own.ru/установка-пластиковых-окон",
                        "organic_positions": 30,
                        "organic_traffic": 900,
                        "traffic_percent": 4.5,
                        "intent_breakdown": {"commercial": 1},
                    },
                    {
                        "url": "https://own.ru/пластиковые-окна-цена",
                        "organic_positions": 20,
                        "organic_traffic": 500,
                        "traffic_percent": 2.5,
                        "intent_breakdown": {"commercial": 1},
                    },
                    {
                        "url": "https://own.ru/пластиковые-окна-под-ключ",
                        "organic_positions": 15,
                        "organic_traffic": 300,
                        "traffic_percent": 1.5,
                        "intent_breakdown": {"commercial": 1},
                    },
                    {
                        "url": "https://own.ru/пластиковые-окна-недорого",
                        "organic_positions": 12,
                        "organic_traffic": 200,
                        "traffic_percent": 1.0,
                        "intent_breakdown": {"commercial": 1},
                    },
                    {
                        "url": "https://own.ru/blog/kak-vybrat",
                        "organic_positions": 10,
                        "organic_traffic": 100,
                        "traffic_percent": 0.5,
                        "intent_breakdown": {"informational": 1},
                    },
                ],
            }
        ],
        "url_keywords": [
            {
                "url": "https://own.ru/uslugi/пластиковые-окна",
                "month": "2026-12",
                "limit": 100,
                "offset": 0,
                "items": [
                    {"keyword": "пластиковые окна", "position": 5},
                    {"keyword": "монтаж пластиковых окон", "position": 8},
                ],
            }
        ],
        "changes_keywords": [
            {
                "kind": "keywords",
                "domain": "own.ru",
                "month": "2026-12",
                "limit": 100,
                "offset": 0,
                "items": [
                    {
                        "keyword": "монтаж пластиковых окон",
                        "url": "https://own.ru/montazh",
                        "position": 12,
                        "position_previous": 18,
                        "change": "rise",
                    },
                    {
                        "keyword": "пластиковые окна",
                        "url": "https://own.ru/okna",
                        "position": 9,
                        "position_previous": None,
                        "change": "new",
                    },
                    {
                        "keyword": "окна пвх",
                        "position": 25,
                        "position_previous": 20,
                        "change": "rise",
                    },
                ],
            }
        ],
    }


def test_semrush_gap_merges_and_enriches_analysis() -> None:
    data = _semrush_snapshot()
    baseline = build_analysis(data)
    enriched = build_analysis(data, semrush=_semrush_insights())
    base_gaps = {gap.keyword: gap for gap in baseline.gaps}
    gaps = {gap.keyword: gap for gap in enriched.gaps}
    keywords = {item.keyword for item in enriched.keywords}

    assert "установка пластиковых окон" not in {item.keyword for item in baseline.keywords}
    assert "установка пластиковых окон" in keywords
    assert "установка пластиковых окон" in gaps
    assert "чужая тема" not in gaps
    assert gaps["пластиковые окна"].source == "snapshot"
    assert gaps["пластиковые окна"].competitor_url is None
    assert gaps["пластиковые окна"].own_url is None
    assert base_gaps["монтаж пластиковых окон"].source == "snapshot"
    assert "монтаж пластиковых окон" in gaps
    enriched_gap = gaps["монтаж пластиковых окон"]
    assert enriched_gap.source == "semrush_gap"
    assert enriched_gap.competitor_url == "https://site1.ru/okna"
    assert enriched_gap.keyword_difficulty == 47
    assert enriched_gap.intents == ["commercial"]
    added = gaps["установка пластиковых окон"]
    assert added.source == "semrush_gap"
    assert added.best_competitor_position == 4
    assert added.keyword_difficulty == 25
    assert added.intents == ["commercial", "informational"]
    assert added.own_url is None


def test_semrush_pages_map_clusters_and_flag_cannibalization() -> None:
    data = _semrush_snapshot()
    baseline = build_analysis(data)
    enriched = build_analysis(data, semrush=_semrush_insights())

    assert all(not cluster.target_pages for cluster in baseline.clusters)
    assert all(not cluster.cannibalization for cluster in baseline.clusters)
    cluster = next(item for item in enriched.clusters if item.main_keyword == "пластиковые окна")
    assert [page.url for page in cluster.target_pages] == [
        "https://own.ru/uslugi/пластиковые-окна",
        "https://own.ru/пластиковые-окна-цена",
        "https://own.ru/пластиковые-окна-под-ключ",
    ]
    assert cluster.target_pages[0].organic_traffic == 2500
    assert cluster.target_pages[0].intent_breakdown == {"commercial": 4}
    assert any(
        entry.url == "https://own.ru/uslugi/пластиковые-окна" and "пластиковые окна" in entry.keywords
        for entry in cluster.cannibalization
    )


def test_semrush_quick_wins_selects_8_20_and_sorts_by_volume() -> None:
    data = _semrush_snapshot()
    baseline = build_analysis(data)
    enriched = build_analysis(
        data,
        keyword_metrics={"окна пвх": {"search_volume": 5000}},
        semrush=_semrush_insights(),
    )

    assert baseline.quick_wins == []
    assert [item.keyword for item in enriched.quick_wins] == [
        "пластиковые окна",
        "монтаж пластиковых окон",
    ]
    assert enriched.quick_wins[0].position == 9
    assert enriched.quick_wins[0].volume == 12000
    assert enriched.quick_wins[1].position_previous == 18
    assert all(item.source == "semrush" for item in enriched.quick_wins)
    assert all(8 <= (item.position or 0) <= 20 for item in enriched.quick_wins)
