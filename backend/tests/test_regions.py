"""Region catalogue and its resolution rules."""

from __future__ import annotations

from research_panel.services.regions import DEFAULT_REGION, REGIONS, REGIONS_BY_CODE, resolve_region


def test_catalogue_contains_all_keysso_bases() -> None:
    expected = {
        "msk",
        "gru",
        "zen",
        "gkv",
        "rnd",
        "ekb",
        "ufa",
        "sar",
        "krr",
        "prm",
        "sam",
        "kry",
        "oms",
        "kzn",
        "che",
        "nsk",
        "nnv",
        "vlg",
        "vrn",
        "spb",
        "mns",
        "tmn",
        "gmns",
        "tom",
        "gny",
    }

    assert {region.code for region in REGIONS} == expected
    assert len(REGIONS) == 25
    assert len({region.label for region in REGIONS}) == 25
    assert {region.keysso_base for region in REGIONS} == expected


def test_known_yandex_regions() -> None:
    assert REGIONS_BY_CODE["msk"].yandex.lr == 213
    assert REGIONS_BY_CODE["spb"].yandex.lr == 2
    assert REGIONS_BY_CODE["kzn"].yandex.lr == 43
    assert REGIONS_BY_CODE["ekb"].yandex.lr == 54
    assert REGIONS_BY_CODE["nsk"].yandex.lr == 65


def test_semrush_database_by_country() -> None:
    assert REGIONS_BY_CODE["msk"].semrush_database == "ru"
    assert REGIONS_BY_CODE["gkv"].semrush_database == "ua"
    assert REGIONS_BY_CODE["mns"].semrush_database == "by"
    assert REGIONS_BY_CODE["gny"].semrush_database == "us"


def test_resolve_by_code_is_case_insensitive() -> None:
    assert resolve_region("MSK").code == "msk"
    assert resolve_region(" spb ").code == "spb"


def test_resolve_by_label() -> None:
    assert resolve_region("Санкт-Петербург").code == "spb"
    assert resolve_region("москва").code == "msk"


def test_city_is_used_only_when_it_matches_a_label() -> None:
    assert resolve_region(None, "Казань").code == "kzn"
    assert resolve_region("Москва", "Казань").code == "msk"
    assert resolve_region(None, "Неизвестный город") is DEFAULT_REGION
    assert resolve_region(None, "MSK") is DEFAULT_REGION


def test_unknown_region_falls_back_to_moscow() -> None:
    assert resolve_region("Атлантида") is DEFAULT_REGION
    assert resolve_region(None) is DEFAULT_REGION
