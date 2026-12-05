"""Region catalogue based on the Keys.so regional bases.

Every entry maps one Keys.so base to the Google and Yandex search parameters
and to the SemRush database used for the same geography. Unknown or empty
project regions fall back to Moscow (``msk``).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GoogleRegion:
    """Google search parameters."""

    location: str
    gl: str
    hl: str
    google_domain: str


@dataclass(frozen=True, slots=True)
class YandexRegion:
    """Yandex search parameters."""

    lr: int
    yandex_domain: str
    lang: str


@dataclass(frozen=True, slots=True)
class Region:
    """Region catalogue entry."""

    code: str
    label: str
    country: str
    keysso_base: str
    semrush_database: str
    google: GoogleRegion
    yandex: YandexRegion


def _ru(
    code: str,
    label: str,
    location: str,
    lr: int,
    *,
    country: str = "RU",
    database: str = "ru",
    google_domain: str = "google.ru",
    hl: str = "ru",
) -> Region:
    return Region(
        code=code,
        label=label,
        country=country,
        keysso_base=code,
        semrush_database=database,
        google=GoogleRegion(
            location=location,
            gl=country.lower(),
            hl=hl,
            google_domain=google_domain,
        ),
        yandex=YandexRegion(lr=lr, yandex_domain="yandex.ru", lang=hl),
    )


REGIONS: tuple[Region, ...] = (
    _ru("msk", "Москва", "Moscow,Russia", 213),
    Region(
        code="gru",
        label="Москва (Google)",
        country="RU",
        keysso_base="gru",
        semrush_database="ru",
        google=GoogleRegion(location="Moscow,Russia", gl="ru", hl="ru", google_domain="google.ru"),
        yandex=YandexRegion(lr=213, yandex_domain="yandex.ru", lang="ru"),
    ),
    Region(
        code="zen",
        label="Дзен",
        country="RU",
        keysso_base="zen",
        semrush_database="ru",
        google=GoogleRegion(location="Russia", gl="ru", hl="ru", google_domain="google.ru"),
        yandex=YandexRegion(lr=225, yandex_domain="yandex.ru", lang="ru"),
    ),
    Region(
        code="gkv",
        label="Киев (Google)",
        country="UA",
        keysso_base="gkv",
        semrush_database="ua",
        google=GoogleRegion(location="Kyiv,Ukraine", gl="ua", hl="ru", google_domain="google.com.ua"),
        # Yandex has no city-level base for Kyiv anymore, country level is used.
        yandex=YandexRegion(lr=187, yandex_domain="yandex.ru", lang="ru"),
    ),
    _ru("rnd", "Ростов-на-Дону", "Rostov-on-Don,Russia", 39),
    _ru("ekb", "Екатеринбург", "Yekaterinburg,Russia", 54),
    _ru("ufa", "Уфа", "Ufa,Russia", 172),
    _ru("sar", "Саратов", "Saratov,Russia", 194),
    _ru("krr", "Краснодар", "Krasnodar,Russia", 35),
    _ru("prm", "Пермь", "Perm,Russia", 50),
    _ru("sam", "Самара", "Samara,Russia", 51),
    _ru("kry", "Красноярск", "Krasnoyarsk,Russia", 62),
    _ru("oms", "Омск", "Omsk,Russia", 66),
    _ru("kzn", "Казань", "Kazan,Russia", 43),
    _ru("che", "Челябинск", "Chelyabinsk,Russia", 56),
    _ru("nsk", "Новосибирск", "Novosibirsk,Russia", 65),
    _ru("nnv", "Нижний Новгород", "Nizhny Novgorod,Russia", 47),
    _ru("vlg", "Волгоград", "Volgograd,Russia", 38),
    _ru("vrn", "Воронеж", "Voronezh,Russia", 193),
    _ru("spb", "Санкт-Петербург", "Saint Petersburg,Russia", 2),
    Region(
        code="mns",
        label="Минск",
        country="BY",
        keysso_base="mns",
        semrush_database="by",
        google=GoogleRegion(location="Minsk,Belarus", gl="by", hl="ru", google_domain="google.by"),
        yandex=YandexRegion(lr=157, yandex_domain="yandex.ru", lang="ru"),
    ),
    _ru("tmn", "Тюмень", "Tyumen,Russia", 55),
    Region(
        code="gmns",
        label="Минск (Google)",
        country="BY",
        keysso_base="gmns",
        semrush_database="by",
        google=GoogleRegion(location="Minsk,Belarus", gl="by", hl="ru", google_domain="google.by"),
        yandex=YandexRegion(lr=157, yandex_domain="yandex.ru", lang="ru"),
    ),
    _ru("tom", "Томск", "Tomsk,Russia", 67),
    Region(
        code="gny",
        label="Нью-Йорк (Google)",
        country="US",
        keysso_base="gny",
        semrush_database="us",
        google=GoogleRegion(
            location="New York,United States",
            gl="us",
            hl="en",
            google_domain="google.com",
        ),
        # Yandex has no US city base, country level is used.
        yandex=YandexRegion(lr=84, yandex_domain="yandex.com", lang="en"),
    ),
)

REGIONS_BY_CODE: dict[str, Region] = {region.code: region for region in REGIONS}
DEFAULT_REGION = REGIONS_BY_CODE["msk"]


def resolve_region(region: str | None, city: str | None = None) -> Region:
    """Resolve a project region by code, then by label, then by city label."""
    if region:
        normalized = region.strip().casefold()
        if normalized:
            by_code = REGIONS_BY_CODE.get(normalized)
            if by_code is not None:
                return by_code
            for entry in REGIONS:
                if entry.label.casefold() == normalized:
                    return entry
    if city:
        normalized_city = city.strip().casefold()
        if normalized_city:
            for entry in REGIONS:
                if entry.label.casefold() == normalized_city:
                    return entry
    return DEFAULT_REGION


def list_regions() -> list[Region]:
    """Return the whole region catalogue."""
    return list(REGIONS)


def region_payload(region: Region) -> dict[str, object]:
    """Serialise a region for snapshot params."""
    return {
        "code": region.code,
        "label": region.label,
        "country": region.country,
        "keysso_base": region.keysso_base,
        "semrush_database": region.semrush_database,
        "google": {
            "location": region.google.location,
            "gl": region.google.gl,
            "hl": region.google.hl,
            "google_domain": region.google.google_domain,
        },
        "yandex": {
            "lr": region.yandex.lr,
            "yandex_domain": region.yandex.yandex_domain,
            "lang": region.yandex.lang,
        },
    }
