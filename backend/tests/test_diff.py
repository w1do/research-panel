"""Snapshot diff calculation."""

from __future__ import annotations

from typing import Any

from research_panel.services.diff import build_diff, competitor_domains_from, own_domain_from
from tests.monitoring_data import domain_entry, serp_item, snapshot_data, union_item


def _prev_data() -> dict[str, Any]:
    return snapshot_data(
        competitors=[
            domain_entry("site1.ru", position=5, meta_title="Старый title"),
            domain_entry("site2.ru", position=2),
            domain_entry("gone.ru", position=4),
        ],
        own=domain_entry("own.ru", position=8, meta_title="Наш title"),
        serp=[serp_item("site1.ru", 5), serp_item("site2.ru", 2), serp_item("gone.ru", 4)],
        union=[
            union_item("окна", volume=100, best_position=2, covered_by=[("site2.ru", 2)]),
            union_item("окна пвх", volume=50, best_position=5, covered_by=[("site1.ru", 5)]),
        ],
    )


def _curr_data() -> dict[str, Any]:
    return snapshot_data(
        competitors=[
            domain_entry("site1.ru", position=2, meta_title="Новый title", meta_description="Новое описание"),
            domain_entry("site2.ru", position=2),
            domain_entry("new.ru", position=7),
        ],
        own=domain_entry("own.ru", position=4, meta_title="Наш title"),
        serp=[serp_item("site1.ru", 2), serp_item("site2.ru", 2), serp_item("new.ru", 7)],
        union=[
            union_item("окна", volume=120, best_position=2, covered_by=[("site2.ru", 2)]),
            union_item("окна отзывы", volume=30, best_position=7, covered_by=[("new.ru", 7)]),
        ],
    )


def test_growth_and_decline_are_counted() -> None:
    diff = build_diff(
        _prev_data(),
        _curr_data(),
        own_domain="own.ru",
        competitor_domains={"site1.ru", "site2.ru", "new.ru"},
    )

    by_domain = {item.domain: item for item in diff.positions}
    assert by_domain["site1.ru"].delta == 3
    assert by_domain["own.ru"].delta == 4
    assert by_domain["site2.ru"].delta == 0
    assert diff.summary.improved == 2
    assert diff.summary.declined == 0
    assert diff.summary.unchanged == 1
    assert diff.summary.entered == 1
    assert diff.summary.left == 1
    assert diff.positions[0].domain == "own.ru"
    assert diff.has_changes is True


def test_decline_is_counted() -> None:
    prev = snapshot_data(competitors=[domain_entry("site1.ru", position=2)])
    curr = snapshot_data(competitors=[domain_entry("site1.ru", position=5)])

    diff = build_diff(prev, curr, own_domain=None, competitor_domains={"site1.ru"})

    assert diff.summary.declined == 1
    assert diff.positions[0].delta == -3


def test_identical_snapshots_have_no_changes() -> None:
    data = _prev_data()

    diff = build_diff(data, data, own_domain="own.ru", competitor_domains={"site1.ru", "site2.ru", "gone.ru"})

    assert diff.has_changes is False
    assert diff.summary.improved == 0
    assert diff.summary.declined == 0
    assert diff.summary.entered == 0
    assert diff.summary.left == 0
    assert diff.summary.meta_changed == 0
    assert diff.summary.new_keywords == 0
    assert diff.summary.lost_keywords == 0
    assert diff.summary.unchanged == 4


def test_baseline_has_empty_lists_and_summary() -> None:
    diff = build_diff(None, _curr_data(), own_domain="own.ru", competitor_domains={"site1.ru"})

    assert diff.baseline is True
    assert diff.has_changes is False
    assert diff.positions == []
    assert diff.serp_entered == []
    assert diff.serp_left == []
    assert diff.meta_changes == []
    assert diff.new_keywords == []
    assert diff.lost_keywords == []
    assert diff.summary.improved == 0


def test_serp_entered_and_left() -> None:
    diff = build_diff(
        _prev_data(),
        _curr_data(),
        own_domain="own.ru",
        competitor_domains={"site1.ru"},
    )

    assert [item.domain for item in diff.serp_entered] == ["new.ru"]
    assert [item.domain for item in diff.serp_left] == ["gone.ru"]
    assert diff.serp_entered[0].title == "new.ru title"


def test_meta_changes_include_all_fields() -> None:
    prev = snapshot_data(
        competitors=[
            domain_entry(
                "site1.ru",
                position=1,
                meta_title="Старый",
                meta_description="Старое",
                h1="Старый h1",
            )
        ]
    )
    curr = snapshot_data(
        competitors=[
            domain_entry(
                "site1.ru",
                position=1,
                meta_title="Новый",
                meta_description="Новое",
                h1="Новый h1",
            )
        ]
    )

    diff = build_diff(prev, curr, own_domain=None, competitor_domains={"site1.ru"})

    fields = {(item.field, item.before, item.after) for item in diff.meta_changes}
    assert fields == {
        ("title", "Старый", "Новый"),
        ("description", "Старое", "Новое"),
        ("h1", "Старый h1", "Новый h1"),
    }
    assert diff.summary.meta_changed == 3
    assert diff.has_changes is True


def test_meta_falls_back_to_serp_title() -> None:
    prev = snapshot_data(
        competitors=[domain_entry("site1.ru", title="SERP старый")],
        serp=[serp_item("site1.ru", 1, title="SERP старый")],
    )
    curr = snapshot_data(
        competitors=[domain_entry("site1.ru", title="SERP новый")],
        serp=[serp_item("site1.ru", 1, title="SERP новый")],
    )

    diff = build_diff(prev, curr, own_domain=None, competitor_domains={"site1.ru"})

    assert [(item.field, item.before, item.after) for item in diff.meta_changes] == [
        ("title", "SERP старый", "SERP новый"),
    ]


def test_new_and_lost_keywords() -> None:
    diff = build_diff(
        _prev_data(),
        _curr_data(),
        own_domain="own.ru",
        competitor_domains={"site1.ru", "site2.ru", "new.ru"},
    )

    assert [(item.keyword, item.domain) for item in diff.new_keywords] == [
        ("окна отзывы", "new.ru"),
    ]
    assert [(item.keyword, item.domain) for item in diff.lost_keywords] == [
        ("окна пвх", "site1.ru"),
    ]
    assert diff.summary.new_keywords == 1
    assert diff.summary.lost_keywords == 1


def test_keyword_normalisation_ignores_case_and_spaces() -> None:
    prev = snapshot_data(union=[union_item(" Окна ПВХ ", volume=10)])
    curr = snapshot_data(union=[union_item("окна пвх", volume=10)])

    diff = build_diff(prev, curr, own_domain=None, competitor_domains=set())

    assert diff.summary.new_keywords == 0
    assert diff.summary.lost_keywords == 0


def test_keyword_lists_are_truncated() -> None:
    prev = snapshot_data(union=[union_item(f"key-{index}", volume=index) for index in range(250)])
    curr = snapshot_data()

    diff = build_diff(prev, curr, own_domain=None, competitor_domains=set())

    assert diff.summary.lost_keywords == 250
    assert len(diff.lost_keywords) == 200


def test_domain_helpers() -> None:
    data = _prev_data()

    assert own_domain_from(data) == "own.ru"
    assert competitor_domains_from(data) == {"site1.ru", "site2.ru", "gone.ru"}
