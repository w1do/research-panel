"""SemRush API v4: JSON reports, parameter mapping, billing, cache and errors."""

from __future__ import annotations

import json
import re

import httpx
import pytest

from research_panel.models.app_settings import DEFAULT_PROVIDER_SPEND_RATES
from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.cache import MemoryCache
from research_panel.providers.semrush import SemRushProvider
from research_panel.providers.semrush_v4 import SemRushV4Client, country_from_database
from tests.conftest import fixture_text
from tests.provider_utils import RecordingSleep, json_response, mock_client, text_response

V4_KEY = "v4-secret-key-1234"
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


class RecordingMeter:
    def __init__(self) -> None:
        self.checks: list[tuple[str, str, float]] = []
        self.charges: list[tuple[str, str, float]] = []

    async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
        self.checks.append((provider, operation, projected))

    async def charge(self, provider: str, operation: str, *, credits: float) -> None:
        self.charges.append((provider, operation, credits))


async def test_v4_domain_organic_parses_json_and_maps_parameters() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_domain_organic.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        keywords = await provider.domain_organic("example.ru", database="ru", limit=50, device="mobile")

    assert len(keywords) == 2
    first = keywords[0]
    assert first.keyword == "пластиковые окна"
    assert first.position == 3
    assert first.volume == 120000
    assert first.url == "https://example.ru/okna"
    assert first.traffic == 1850.0
    assert first.source == "semrush"
    assert first.difficulty == 72
    assert first.cpc == 5.25
    assert first.competition == 0.85
    assert first.results == 1250000000
    assert first.intents == ["informational", "commercial"]
    assert first.position_previous == 4
    assert first.position_change == 1
    assert first.serp_features == ["featured_snippet", "people_also_ask"]
    assert len(first.trends) == 12
    assert first.paa is True
    assert first.ai_overview is False
    assert keywords[1].paa is False
    assert keywords[1].ai_overview is True

    request = captured[0]
    params = request.url.params
    assert request.url.path == "/apis/v4/domain-analytics/v1/organic-search/keywords/monthly"
    assert request.headers["Authorization"] == f"Apikey {V4_KEY}"
    assert params["url"] == "example.ru"
    assert params["scope"] == "ROOT_DOMAIN"
    assert params["country"] == "ru"
    assert params["device_type"] == "MOBILE"
    assert params["position_type"] == "ORGANIC"
    assert params["limit"] == "50"
    assert params["offset"] == "0"
    assert MONTH_RE.match(params["month"])
    assert "keyword" in params["fields"]
    assert "key" not in params
    assert V4_KEY not in str(request.url)


@pytest.mark.parametrize(
    ("database", "device", "expected_country", "expected_device"),
    [
        ("msk", "desktop", "ru", "DESKTOP"),
        ("spb", "mobile", "ru", "MOBILE"),
        ("ua", "desktop", "ua", "DESKTOP"),
        ("by", "desktop", "by", "DESKTOP"),
        ("mobile-us", "mobile", "us", "MOBILE"),
        ("unknown", None, "ru", "DESKTOP"),
    ],
)
async def test_v4_country_and_device_mapping(
    database: str,
    device: str | None,
    expected_country: str,
    expected_device: str,
) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_domain_organic.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        await provider.domain_organic(
            "example.ru",
            database=database,
            limit=10,
            device=device or "desktop",
        )

    params = captured[0].url.params
    assert params["country"] == expected_country
    assert params["device_type"] == expected_device


def test_country_from_database_normalizes_mobile_prefix() -> None:
    assert country_from_database("ru") == "ru"
    assert country_from_database("mobile-us") == "us"
    assert country_from_database("") == "ru"
    assert country_from_database(None) == "ru"
    assert country_from_database("gkv") == "ru"


async def test_v4_phrase_reports_parse_and_sort() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path.endswith("/ideas/related"):
            return text_response(fixture_text("semrush_v4_related.json"))
        if request.url.params.get("is_question") == "true":
            return text_response(fixture_text("semrush_v4_questions.json"))
        return text_response(fixture_text("semrush_v4_broad_match.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        fullsearch = await provider.phrase_fullsearch("пластиковые окна", database="mobile-us", limit=1000)
        related = await provider.phrase_related("пластиковые окна", database="ru", limit=30)
        questions = await provider.phrase_questions("пластиковые окна", database="ru", limit=20)

    assert [item.keyword for item in fullsearch] == ["пластиковые окна", "окна пластиковые"]
    assert fullsearch[0].volume == 18100
    assert fullsearch[0].difficulty == 47
    assert fullsearch[0].cpc == 0.87
    assert fullsearch[0].competition == 0.97
    assert fullsearch[0].results == 180
    assert fullsearch[0].serp_intent == "commercial"
    assert fullsearch[0].intents == ["commercial"]
    assert fullsearch[0].serp_features == ["sitelinks", "people_also_ask"]
    assert fullsearch[0].paa is True
    assert fullsearch[0].ai_overview is False
    assert fullsearch[1].intents == ["commercial", "transactional"]
    assert len(related) == 2
    assert related[0].keyword == "окна"
    assert related[0].cpc == 0.82
    assert related[0].difficulty == 39
    assert related[0].competition == 0.4
    assert related[1].ai_overview is True
    assert len(questions) == 1
    assert questions[0].keyword == "как отрегулировать пластиковое окно"
    assert questions[0].difficulty == 13
    assert questions[0].paa is True

    broad_params = captured[0].url.params
    assert captured[0].url.path.endswith("/apis/v4/keywords/v1/ideas/broad-match")
    assert broad_params["keyword"] == "пластиковые окна"
    assert broad_params["country"] == "us"
    assert broad_params["limit"] == "500"
    assert broad_params["offset"] == "0"
    assert broad_params["order_by"] == "search_volume"
    assert broad_params["direction"] == "DESC"
    assert captured[0].headers["Authorization"] == f"Apikey {V4_KEY}"
    assert captured[1].url.path.endswith("/apis/v4/keywords/v1/ideas/related")
    assert captured[1].url.params["limit"] == "30"
    assert captured[2].url.path.endswith("/apis/v4/keywords/v1/ideas/broad-match")
    assert captured[2].url.params["is_question"] == "true"
    assert captured[2].url.params["limit"] == "20"


async def test_v4_phrase_this_parses_metrics_and_empty_returns_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["keyword"] == "пластиковые окна":
            return text_response(fixture_text("semrush_v4_metrics.json"))
        return text_response(fixture_text("semrush_v4_metrics_empty.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        keyword = await provider.phrase_this("пластиковые окна", database="ru")
        missing = await provider.phrase_this("нет такого запроса", database="ru")

    assert keyword is not None
    assert keyword.keyword == "пластиковые окна"
    assert keyword.volume == 18100
    assert keyword.difficulty == 47
    assert keyword.cpc == 0.87
    assert keyword.competition == 0.97
    assert keyword.results == 180
    assert keyword.serp_intent == "commercial"
    assert keyword.intents == ["commercial", "informational"]
    assert keyword.serp_features == ["sitelinks", "people_also_ask", "ai_overview"]
    assert keyword.paa is True
    assert keyword.ai_overview is True
    assert len(keyword.trends) == 12
    assert missing is None


async def test_v4_domain_competitors_and_phrase_organic() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path.endswith("/serp-results/monthly"):
            return text_response(fixture_text("semrush_v4_phrase_organic.json"))
        return text_response(fixture_text("semrush_v4_domain_competitors.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        competitors = await provider.domain_organic_organic("example.ru", database="ru", limit=50)
        phrase = await provider.phrase_organic("пластиковые окна", database="ru", limit=100)

    assert [item.domain for item in competitors] == ["competitor.ru", "small.ru"]
    assert competitors[0].common_keywords == 120
    assert competitors[0].organic_keywords == 4500
    assert competitors[0].organic_traffic == 7800
    assert competitors[0].competition_density == 68.5
    assert [item.domain for item in phrase] == ["competitor.ru", "small.ru"]
    assert phrase[0].position == 1
    assert phrase[0].url == "https://competitor.ru/okna"
    assert phrase[0].traffic == 2500
    assert phrase[0].serp_features == ["people_also_ask"]

    competitor_params = captured[0].url.params
    assert captured[0].url.path == "/apis/v4/domain-analytics/v1/organic-search/competitors/monthly"
    assert competitor_params["domain"] == "example.ru"
    assert competitor_params["country"] == "ru"
    assert competitor_params["device_type"] == "DESKTOP"
    assert competitor_params["limit"] == "50"
    assert competitor_params["offset"] == "0"
    assert "common_keywords" in competitor_params["fields"]
    phrase_params = captured[1].url.params
    assert captured[1].url.path == "/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly"
    assert phrase_params["keyword"] == "пластиковые окна"
    assert phrase_params["position_type"] == "ORGANIC"
    assert phrase_params["limit"] == "100"
    assert "keyword_serp_features" in phrase_params["fields"]


async def test_v4_empty_list_returns_empty() -> None:
    async with mock_client(lambda request: text_response(fixture_text("semrush_v4_empty.json"))) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        assert await provider.domain_organic("example.ru", database="ru", limit=50) == []
        assert await provider.phrase_fullsearch("окна", database="ru", limit=50) == []
        assert await provider.phrase_organic("окна", database="ru", limit=50) == []
        assert await provider.domain_organic_organic("example.ru", database="ru", limit=50) == []


@pytest.mark.parametrize(
    ("status", "payload", "kind"),
    [
        (401, {"meta": {"success": False, "status_code": 401}, "error": {"code": 401}}, ProviderKind.AUTH),
        (403, {"meta": {"success": False, "status_code": 403}, "error": {"code": 403}}, ProviderKind.AUTH),
        (402, {"meta": {"success": False, "status_code": 402}, "error": {"code": 402}}, ProviderKind.QUOTA),
        (
            448,
            {"meta": {"success": False, "status_code": 448}, "error": {"code": 448}},
            ProviderKind.GEO_BLOCKED,
        ),
        (
            400,
            {"meta": {"success": False}, "error": {"code": 400, "message": "keyword is required"}},
            ProviderKind.BAD_REQUEST,
        ),
    ],
)
async def test_v4_error_statuses(status: int, payload: dict[str, object], kind: ProviderKind) -> None:
    async with mock_client(lambda request: json_response(payload, status)) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is kind
    assert V4_KEY not in error.value.message


async def test_v4_rate_limit_is_retried_then_reported_without_cooldown_kind() -> None:
    sleep = RecordingSleep()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({"meta": {"success": False}, "error": {"code": 429}}, 429)

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client, sleep=sleep)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_fullsearch("окна", database="ru", limit=10)

    assert error.value.kind is ProviderKind.RATE_LIMIT
    assert calls == 3
    assert len(sleep.calls) == 2


async def test_v4_server_error_is_retried_then_unavailable() -> None:
    sleep = RecordingSleep()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({"error": "boom"}, 500)

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client, sleep=sleep)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=10)

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert calls == 3
    assert len(sleep.calls) == 2


@pytest.mark.parametrize("body", ["", "<html>bad gateway</html>", "not json"])
async def test_v4_invalid_response_is_not_retried(body: str) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return text_response(body)

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=10)

    assert error.value.kind is ProviderKind.INVALID_RESPONSE
    assert calls == 1


async def test_v4_invalid_structure_is_invalid_response() -> None:
    payload = {"meta": {"success": True}, "data": "oops"}
    async with mock_client(lambda request: json_response(payload)) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=10)
    assert error.value.kind is ProviderKind.INVALID_RESPONSE


async def test_v4_error_payload_does_not_leak_key() -> None:
    payload = {
        "meta": {"success": False, "status_code": 400},
        "error": {"code": 400, "message": f"invalid api key: {V4_KEY}"},
    }
    async with mock_client(lambda request: json_response(payload, 400)) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=10)

    assert error.value.kind is ProviderKind.AUTH
    assert V4_KEY not in error.value.message


async def test_v4_check_connection_uses_auth_header_and_reports_ok() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_meta_countries.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        result = await provider.check_connection()

    assert result.status == "ok"
    assert result.message == "Ключ SemRush v4 принят"
    assert result.code is None
    request = captured[0]
    assert request.url.path == "/apis/v4/domain-analytics/v1/meta/countries"
    assert request.headers["Authorization"] == f"Apikey {V4_KEY}"
    assert V4_KEY not in str(request.url)


@pytest.mark.parametrize(
    ("status", "payload", "code"),
    [
        (401, {"meta": {"success": False}, "error": {"code": 401}}, "auth_failed"),
        (402, {"meta": {"success": False}, "error": {"code": 402}}, "quota_exceeded"),
        (429, {"meta": {"success": False}, "error": {"code": 429}}, "unavailable"),
        (448, {"meta": {"success": False}, "error": {"code": 448}}, "geo_blocked"),
        (500, {"meta": {"success": False}, "error": {"code": 500}}, "unavailable"),
    ],
)
async def test_v4_check_connection_error_codes(
    status: int,
    payload: dict[str, object],
    code: str,
) -> None:
    async with mock_client(lambda request: json_response(payload, status)) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        result = await provider.check_connection()
    assert result.status == "error"
    assert result.code == code
    assert V4_KEY not in result.message


async def test_v4_check_connection_invalid_json() -> None:
    async with mock_client(lambda request: text_response("not json")) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        result = await provider.check_connection()
    assert result.status == "error"
    assert result.code == "invalid_response"


async def test_v4_version_selection() -> None:
    async with mock_client(
        lambda request: text_response(fixture_text("semrush_v4_meta_countries.json"))
    ) as client:
        auto_v3 = SemRushProvider("v3-key", client=client)
        assert auto_v3._mode == "v3"

    async with mock_client(
        lambda request: text_response(fixture_text("semrush_v4_domain_organic.json"))
    ) as client:
        auto_v4 = SemRushProvider("v3-key", api_key_v4=V4_KEY, client=client)
        assert auto_v4._mode == "v4"
        forced_v3 = SemRushProvider(
            "v3-key",
            api_key_v4=V4_KEY,
            api_version="v3",
            client=client,
        )
        assert forced_v3._mode == "v3"

    async with mock_client(lambda request: json_response({})) as client:
        forced_v4_missing = SemRushProvider(
            "v3-key",
            api_version="v4",
            client=client,
        )
        assert forced_v4_missing._mode is None
        result = await forced_v4_missing.check_connection()
        assert result.status == "warning"
        assert result.code == "not_configured"


async def test_v4_cache_hit_skips_http_and_billing() -> None:
    cache = MemoryCache()
    meter = RecordingMeter()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return text_response(fixture_text("semrush_v4_domain_organic.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(
            V4_KEY,
            base_url="https://semrush.test",
            client=client,
            cache=cache,
            cache_ttl=60,
            meter=meter,
        )
        first = await v4.domain_organic("example.ru", database="ru", limit=10)
        second = await v4.domain_organic("example.ru", database="ru", limit=10)
        await v4.domain_organic("example.ru", database="ru", limit=10, device="mobile")
        await v4.domain_organic("example.ru", database="us", limit=10)

    assert len(first) == len(second) == 2
    assert calls == 3
    assert meter.checks == [
        ("semrush", "v4_domain_keywords", 100.0),
        ("semrush", "v4_domain_keywords", 100.0),
        ("semrush", "v4_domain_keywords", 100.0),
    ]
    assert meter.charges == [
        ("semrush", "v4_domain_keywords", 20.0),
        ("semrush", "v4_domain_keywords", 20.0),
        ("semrush", "v4_domain_keywords", 20.0),
    ]


async def test_v4_cache_key_differs_by_params() -> None:
    cache = MemoryCache()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return text_response(fixture_text("semrush_v4_domain_organic.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(
            V4_KEY,
            base_url="https://semrush.test",
            client=client,
            cache=cache,
            cache_ttl=60,
        )
        await v4.domain_organic("example.ru", database="ru", limit=10, month="2026-01")
        await v4.domain_organic("example.ru", database="ru", limit=10, month="2026-02")
        await v4.domain_organic("example.ru", database="ru", limit=20, month="2026-01")
        await v4.phrase_organic("окна", database="ru", limit=10, month="2026-01")
        await v4.domain_organic_organic("example.ru", database="ru", limit=10, month="2026-01")

    assert calls == 5


async def test_v4_billing_and_errors_do_not_charge() -> None:
    meter = RecordingMeter()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.path.endswith("/metrics"):
            return text_response(fixture_text("semrush_v4_metrics.json"))
        return json_response({"meta": {"success": False}, "error": {"code": 401}}, 401)

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        keyword = await v4.phrase_this("пластиковые окна", database="ru")
        assert keyword is not None
        with pytest.raises(ProviderError):
            await v4.domain_organic("example.ru", database="ru", limit=10)

    assert meter.checks == [
        ("semrush", "v4_keyword_metrics", 20.0),
        ("semrush", "v4_domain_keywords", 100.0),
    ]
    assert meter.charges == [("semrush", "v4_keyword_metrics", 20.0)]


async def test_v4_empty_rows_callback_charges_nothing() -> None:
    meter = RecordingMeter()

    async with mock_client(lambda request: text_response(fixture_text("semrush_v4_empty.json"))) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        assert await v4.domain_organic("example.ru", database="ru", limit=10) == []

    assert meter.checks == [("semrush", "v4_domain_keywords", 100.0)]
    assert meter.charges == []


async def test_v4_rate_override_applies_to_projected_and_actual() -> None:
    meter = RecordingMeter()
    async with mock_client(
        lambda request: text_response(fixture_text("semrush_v4_domain_organic.json"))
    ) as client:
        v4 = SemRushV4Client(
            V4_KEY,
            base_url="https://semrush.test",
            client=client,
            meter=meter,
            rates={"v4_domain_keywords": 5.0},
        )
        await v4.domain_organic("example.ru", database="ru", limit=10)

    assert meter.checks == [("semrush", "v4_domain_keywords", 50.0)]
    assert meter.charges == [("semrush", "v4_domain_keywords", 10.0)]


def test_v4_default_spend_rates_match_documented_units() -> None:
    rates = DEFAULT_PROVIDER_SPEND_RATES["semrush"]
    assert rates["v4_keyword_metrics"] == 20.0
    assert rates["v4_domain_summaries"] == 10.0
    assert rates["v4_domain_trend"] == 10.0
    assert rates["v4_backlinks_overview"] == 45.0
    assert rates["v4_keyword_gap"] == 20.0
    assert rates["v4_domain_pages"] == 10.0
    assert rates["v4_domain_keywords"] == 10.0
    assert rates["v4_keyword_changes"] == 20.0
    assert rates["v4_page_changes"] == 20.0
    assert rates["v4_serp_results"] == 10.0
    assert rates["v4_keyword_ideas_broad"] == 40.0
    assert rates["v4_keyword_ideas_related"] == 40.0
    assert rates["v4_domain_competitors"] == 40.0
    assert rates["v4_check"] == 0.0
    assert rates["domain_organic"] == 1.0


def test_v4_fixtures_are_valid_json() -> None:
    for name in (
        "semrush_v4_domain_organic.json",
        "semrush_v4_phrase_organic.json",
        "semrush_v4_domain_competitors.json",
        "semrush_v4_metrics.json",
        "semrush_v4_metrics_empty.json",
        "semrush_v4_broad_match.json",
        "semrush_v4_questions.json",
        "semrush_v4_related.json",
        "semrush_v4_meta_countries.json",
        "semrush_v4_empty.json",
        "semrush_v4_gap.json",
        "semrush_v4_pages.json",
        "semrush_v4_url_keywords.json",
        "semrush_v4_changes_keywords.json",
        "semrush_v4_changes_pages.json",
    ):
        assert isinstance(json.loads(fixture_text(name)), dict)


async def test_v4_keyword_gap_parses_and_filters_type() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_gap.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        rows = await provider.keyword_gap(
            "competitor.ru",
            "own.ru",
            database="ru",
            gap_type="missing",
            limit=50,
            offset=10,
            month="2026-12",
        )

    assert [row.keyword for row in rows] == ["монтаж пластиковых окон", "пластиковые окна цена"]
    first = rows[0]
    assert first.gap_type == "missing"
    assert first.competitor_position == 3
    assert first.own_position is None
    assert first.competitor_url == "https://competitor.ru/okna"
    assert first.volume == 3200
    assert first.keyword_difficulty == 47
    assert first.intents == ["commercial", "informational"]
    assert rows[1].gap_type == "strong"
    request = captured[0]
    params = request.url.params
    assert request.url.path == "/apis/v4/domain-analytics/v1/keywords/gap/monthly"
    assert params["url"] == "own.ru"
    assert params["competitor"] == "competitor.ru"
    assert params["gap_type"] == "MISSING"
    assert params["limit"] == "50"
    assert params["offset"] == "10"
    assert params["month"] == "2026-12"
    assert "gap_type" in params["fields"]


async def test_v4_domain_pages_parses_and_maps_scope() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_pages.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        rows = await provider.domain_pages(
            "example.ru",
            database="ru",
            limit=100,
            offset=20,
            month="2026-12",
        )

    assert len(rows) == 2
    first = rows[0]
    assert first.url == "https://example.ru/okna"
    assert first.organic_positions == 120
    assert first.organic_traffic == 2500
    assert first.traffic_percent == 12.5
    assert first.intent_breakdown == {"commercial": 4, "informational": 1}
    request = captured[0]
    params = request.url.params
    assert request.url.path == "/apis/v4/domain-analytics/v1/organic-search/pages/monthly"
    assert params["url"] == "example.ru"
    assert params["scope"] == "ROOT_DOMAIN"
    assert params["limit"] == "100"
    assert params["offset"] == "20"
    assert params["month"] == "2026-12"


async def test_v4_url_keywords_uses_page_scope_and_parses_rows() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_url_keywords.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        rows = await provider.url_keywords(
            "https://example.ru/okna",
            database="ru",
            limit=100,
            offset=0,
            month="2026-12",
        )

    assert [row.keyword for row in rows] == ["пластиковые окна", "окна пвх"]
    first = rows[0]
    assert first.position == 3
    assert first.position_previous == 5
    assert first.volume == 12000
    assert first.keyword_difficulty == 47
    assert first.intents == ["commercial"]
    assert first.traffic == 450
    assert first.url == "https://example.ru/okna"
    request = captured[0]
    params = request.url.params
    assert request.url.path == "/apis/v4/domain-analytics/v1/organic-search/keywords/monthly"
    assert params["url"] == "https://example.ru/okna"
    assert params["scope"] == "PAGE"
    assert params["limit"] == "100"
    assert params["offset"] == "0"


async def test_v4_position_changes_maps_kind_change_and_path() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path.endswith("/pages/changes/monthly"):
            return text_response(fixture_text("semrush_v4_changes_pages.json"))
        return text_response(fixture_text("semrush_v4_changes_keywords.json"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("", api_key_v4=V4_KEY, client=client)
        keyword_rows = await provider.position_changes(
            "keywords",
            "example.ru",
            database="ru",
            change="rise",
            limit=100,
            offset=0,
            month="2026-12",
        )
        page_rows = await provider.position_changes(
            "pages",
            "example.ru",
            database="ru",
            limit=50,
            offset=0,
            month="2026-12",
        )

    assert [row.change for row in keyword_rows] == ["rise", "new", "lost"]
    assert keyword_rows[0].keyword == "монтаж пластиковых окон"
    assert keyword_rows[0].position == 12
    assert keyword_rows[0].position_previous == 18
    assert [row.change for row in page_rows] == ["rise", "new"]
    assert page_rows[0].url == "https://example.ru/okna"
    keyword_request = captured[0]
    assert keyword_request.url.path == "/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly"
    assert keyword_request.url.params["change_type"] == "RISE"
    page_request = captured[1]
    assert page_request.url.path == "/apis/v4/domain-analytics/v1/organic-search/pages/changes/monthly"
    assert "change_type" not in page_request.url.params


async def test_v4_keyword_metrics_batch_parses_and_bills_one_request() -> None:
    captured: list[httpx.Request] = []
    meter = RecordingMeter()

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_metrics_batch.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        rows = await v4.keyword_metrics(
            ["пластиковые окна", "монтаж окон"],
            database="ru",
            month="2026-12",
        )

    assert [row.keyword for row in rows] == ["пластиковые окна", "монтаж окон"]
    first = rows[0]
    assert first.month == "2026-12"
    assert first.search_volume == 18100
    assert first.cpc == 0.87
    assert first.keyword_difficulty == 47
    assert first.competitive_density == 0.97
    assert first.intents == ["commercial", "informational"]
    assert first.trends[0] == 82
    assert first.serp_features == ["sitelinks", "people_also_ask", "ai_overview"]
    assert first.paa is True
    assert first.ai_overview is True
    assert rows[1].paa is True
    assert rows[1].ai_overview is False

    request = captured[0]
    assert request.url.path == "/apis/v4/keywords/v1/metrics"
    assert request.headers["Authorization"] == f"Apikey {V4_KEY}"
    assert request.url.params["keyword"] == "пластиковые окна,монтаж окон"
    assert request.url.params["country"] == "ru"
    assert request.url.params["month"] == "2026-12"
    assert V4_KEY not in str(request.url)
    assert meter.checks == [("semrush", "v4_keyword_metrics", 20.0)]
    assert meter.charges == [("semrush", "v4_keyword_metrics", 20.0)]


async def test_v4_keyword_metrics_empty_metrics_return_empty() -> None:
    meter = RecordingMeter()
    async with mock_client(
        lambda request: text_response(fixture_text("semrush_v4_metrics_empty.json"))
    ) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        rows = await v4.keyword_metrics(["пластиковые окна"], database="ru")

    assert rows == []
    assert meter.charges == [("semrush", "v4_keyword_metrics", 20.0)]


async def test_v4_domain_summary_and_trend_parse_fixtures() -> None:
    captured: list[httpx.Request] = []
    meter = RecordingMeter()

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path.endswith("/domain-summaries/trend/monthly"):
            return text_response(fixture_text("semrush_v4_domain_trend.json"))
        return text_response(fixture_text("semrush_v4_domain_summaries.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        summary = await v4.domain_summary("example.ru", database="ru", month="2026-12")
        trend = await v4.domain_trend(
            "example.ru",
            database="ru",
            date_from="2026-10",
            date_to="2026-11",
        )

    assert summary is not None
    assert summary.month == "2026-12"
    assert summary.rank == 12
    assert summary.organic_positions == 4500
    assert summary.organic_traffic == 120000
    assert summary.positions_top3 == 120
    assert summary.positions_top4_10 == 450
    assert summary.positions_top11_20 == 600
    assert summary.new_keywords == 80
    assert summary.lost_keywords == 30
    assert summary.branded_traffic == 15000
    assert [item.month for item in trend] == ["2026-10", "2026-11"]
    assert trend[1].organic_traffic == 110000

    summary_request = captured[0]
    assert summary_request.url.path == "/apis/v4/domain-analytics/v1/domain-summaries/monthly"
    assert summary_request.url.params["url"] == "example.ru"
    assert summary_request.url.params["scope"] == "ROOT_DOMAIN"
    assert summary_request.url.params["month"] == "2026-12"
    assert "organic_positions_1_3" in summary_request.url.params["fields"]
    trend_request = captured[1]
    assert trend_request.url.path == "/apis/v4/domain-analytics/v1/domain-summaries/trend/monthly"
    assert trend_request.url.params["date_from"] == "2026-10"
    assert trend_request.url.params["date_to"] == "2026-11"
    assert meter.checks == [
        ("semrush", "v4_domain_summaries", 10.0),
        ("semrush", "v4_domain_trend", 20.0),
    ]
    assert meter.charges == [
        ("semrush", "v4_domain_summaries", 10.0),
        ("semrush", "v4_domain_trend", 20.0),
    ]


async def test_v4_domain_backlinks_parses_fixture() -> None:
    meter = RecordingMeter()
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_backlinks.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        data = await v4.domain_backlinks("example.ru")

    assert data.score == 42.5
    assert data.backlinks_count == 1200
    assert data.domains_count == 150
    assert data.follows == 900
    assert data.nofollows == 300
    assert data.new_backlinks == 45
    assert data.lost_backlinks == 10
    request = captured[0]
    assert request.url.path == "/apis/v4/backlinks/v1/overview"
    assert request.url.params["scope"] == "ROOT_DOMAIN"
    assert "domains_count" in request.url.params["fields"]
    assert meter.checks == [("semrush", "v4_backlinks_overview", 45.0)]
    assert meter.charges == [("semrush", "v4_backlinks_overview", 45.0)]


async def test_v4_serp_results_parses_fixture() -> None:
    meter = RecordingMeter()
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_v4_serp_results.json"))

    async with mock_client(handler) as client:
        v4 = SemRushV4Client(V4_KEY, base_url="https://semrush.test", client=client, meter=meter)
        rows = await v4.serp_results("пластиковые окна", database="ru", limit=2, month="2026-12")

    assert [row.position for row in rows] == [1, 2]
    assert rows[0].domain == "competitor.ru"
    assert rows[0].url == "https://competitor.ru/okna"
    assert rows[0].traffic == 2500
    assert rows[0].keyword_serp_features == ["people_also_ask"]
    assert rows[0].serp_feature is None
    assert rows[1].serp_feature == "ai_overview"
    request = captured[0]
    assert request.url.path.endswith(
        "/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly"
    )
    assert request.url.params["keyword"] == "пластиковые окна"
    assert request.url.params["position_type"] == "ORGANIC"
    assert request.url.params["limit"] == "2"
    assert request.url.params["offset"] == "0"
    assert meter.checks == [("semrush", "v4_serp_results", 20.0)]
    assert meter.charges == [("semrush", "v4_serp_results", 20.0)]


def test_v4_new_fixtures_are_valid_json() -> None:
    for name in (
        "semrush_v4_metrics_batch.json",
        "semrush_v4_domain_summaries.json",
        "semrush_v4_domain_trend.json",
        "semrush_v4_backlinks.json",
        "semrush_v4_serp_results.json",
    ):
        assert isinstance(json.loads(fixture_text(name)), dict)
