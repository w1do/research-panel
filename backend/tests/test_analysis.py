"""Pure analysis helpers."""

from __future__ import annotations

from research_panel.models.enums import SearchEngine
from research_panel.providers.base import DemandKeyword, DomainKeyword
from research_panel.services.analysis import (
    DemandItem,
    build_demand_pool,
    build_keywords_union,
    compute_missed,
    demand_from_keywords,
    keyword_norm,
    merge_domain_keywords,
    visibility_for_position,
)


def domain_keyword(
    keyword: str,
    *,
    position: int | None = None,
    volume: int | None = None,
    source: str = "keysso",
    volume_source: str | None = None,
    traffic: float | None = None,
) -> DomainKeyword:
    return DomainKeyword(
        keyword=keyword,
        position=position,
        volume=volume,
        volume_source=volume_source,
        url=None,
        traffic=traffic,
        traffic_source="semrush" if traffic is not None else None,
        source=source,
    )


def test_keyword_norm_lowercases_trims_and_replaces_yo() -> None:
    assert keyword_norm("  Ёлка   МАЛЕНЬКАЯ ") == "елка маленькая"
    assert keyword_norm("съёмка\tквартир") == "съемка квартир"


def test_demand_keeps_additive_v4_metrics() -> None:
    rows = [
        DemandKeyword(
            "окна",
            100,
            "semrush",
            intents=["commercial"],
            serp_features=["people_also_ask"],
            trends=[1, 2, 3],
            traffic=50,
            paa=True,
        )
    ]

    items = demand_from_keywords(rows, source="semrush_fullsearch")
    merged = build_demand_pool([[items[0]], [DemandItem(keyword="окна", volume=120, source="keysso")]])

    assert items[0].intents == ["commercial"]
    assert items[0].serp_features == ["people_also_ask"]
    assert items[0].trends == [1, 2, 3]
    assert items[0].traffic == 50
    assert items[0].paa is True
    assert merged[0].volume == 120
    assert merged[0].intents == ["commercial"]
    assert merged[0].serp_features == ["people_also_ask"]
    assert merged[0].trends == [1, 2, 3]
    assert merged[0].paa is True


def test_merge_prefers_semrush_for_google() -> None:
    keysso = [domain_keyword("окна", volume=100, volume_source="wordstat")]
    semrush = [
        domain_keyword("Окна", position=4, volume=50, source="semrush", volume_source="google"),
    ]

    merged = merge_domain_keywords(keysso, semrush, engine=SearchEngine.GOOGLE)

    record = merged["окна"]
    assert record.volume == 50
    assert record.volume_source == "google"
    assert record.position == 4
    assert record.source == "mixed"


def test_merge_prefers_wordstat_for_yandex() -> None:
    keysso = [domain_keyword("окна", position=2, volume=100, volume_source="wordstat")]
    semrush = [domain_keyword("окна", volume=50, source="semrush", volume_source="google")]

    merged = merge_domain_keywords(keysso, semrush, engine=SearchEngine.YANDEX)

    assert merged["окна"].volume == 100
    assert merged["окна"].position == 2


def test_demand_pool_dedupes_case_insensitively_and_keeps_max_volume() -> None:
    pool = build_demand_pool(
        [
            demand_from_keywords([DemandKeyword("Пластиковые окна", 100, "keysso")]),
            demand_from_keywords([DemandKeyword("пластиковые  окна", 300, "semrush")]),
            demand_from_keywords([DemandKeyword("окна пвх", 50, "semrush")]),
        ]
    )

    assert len(pool) == 2
    assert pool[0].volume == 300


def test_missed_tail_and_gap_classification() -> None:
    domain_keywords = {
        "site1.ru": {
            "seo аудит": domain_keyword("seo аудит", position=5, volume=500),
            "seo услуги": domain_keyword("seo услуги", position=3, volume=400),
        },
        "site2.ru": {
            "seo аудит": domain_keyword("seo аудит", position=12, volume=500),
        },
        "own.ru": {
            "seo услуги": domain_keyword("seo услуги", position=1, volume=400),
        },
    }
    pool = [
        DemandItem("seo услуги", 400, "keysso"),
        DemandItem("seo аудит", 500, "keysso"),
        DemandItem("seo продвижение сайта", 900, "semrush"),
        DemandItem("аудит сайта", 100, "semrush"),
    ]

    missed = compute_missed(
        pool,
        domain_keywords,
        main_query="seo продвижение",
        own_domain="own.ru",
    )

    kinds = {item.keyword: item.kind for item in missed}
    assert kinds["seo аудит"] == "gap"
    assert kinds["seo продвижение сайта"] == "tail"
    assert kinds["аудит сайта"] == "missed"
    assert "seo услуги" not in kinds
    gap = next(item for item in missed if item.keyword == "seo аудит")
    assert set(gap.covered_by) == {"site1.ru", "site2.ru"}


def test_missed_without_own_site_uses_missed_and_tail_only() -> None:
    domain_keywords = {"site1.ru": {"seo аудит": domain_keyword("seo аудит", position=5)}}
    missed = compute_missed(
        [
            DemandItem("seo аудит", 500, "keysso"),
            DemandItem("seo продвижение сайта", 300, "keysso"),
        ],
        domain_keywords,
        main_query="seo продвижение",
        own_domain=None,
    )

    assert [(item.keyword, item.kind) for item in missed] == [("seo продвижение сайта", "tail")]


def test_keywords_union_aggregates_competitors() -> None:
    domain_keywords = {
        "site1.ru": {"окна": domain_keyword("окна", position=3, volume=100)},
        "site2.ru": {"Окна": domain_keyword("Окна", position=7, volume=150)},
        "own.ru": {"окна": domain_keyword("окна", position=1, volume=200)},
    }

    union = build_keywords_union(domain_keywords, own_domain="own.ru")

    assert len(union) == 1
    item = union[0]
    assert item.keyword == "окна" or item.keyword == "Окна"
    assert item.competitors_count == 2
    assert item.best_position == 3
    assert item.volume == 150


def test_visibility_uses_ctr_weights() -> None:
    assert visibility_for_position(1) == 0.31
    assert visibility_for_position(10) == 0.02
    assert visibility_for_position(11) == 0.0
    assert visibility_for_position(None) == 0.0
