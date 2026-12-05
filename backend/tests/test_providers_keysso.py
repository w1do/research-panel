"""Keys.so adapter: parsing, retries and error mapping."""

from __future__ import annotations

import httpx
import pytest

from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.http import RateLimiter
from research_panel.providers.keysso import RATE_LIMIT_PERIOD, KeysSoProvider
from tests.conftest import fixture_json
from tests.provider_utils import RecordingSleep, json_response, mock_client


class RecordingLimiter(RateLimiter):
    """Rate limiter that records acquisitions instead of waiting."""

    def __init__(self) -> None:
        super().__init__(1, 0.0)
        self.calls = 0

    async def acquire(self) -> None:
        self.calls += 1


async def test_organic_keywords_are_parsed() -> None:
    payload = fixture_json("keysso_organic.json")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        keywords = await provider.organic_keywords("example.ru", base="msk", limit=100)

    assert len(keywords) == 3
    assert keywords[0].keyword == "ecco remote отзывы"
    assert keywords[0].position is None
    assert keywords[0].volume == 14791338
    assert keywords[0].volume_source == "wordstat"
    assert keywords[0].url == "/catalog/464638/detail.aspx"
    assert keywords[1].position == 3
    assert keywords[2].position == 12
    request = captured[0]
    assert request.headers["X-Keyso-TOKEN"] == "token"
    assert request.url.params["base"] == "msk"
    assert request.url.params["domain"] == "example.ru"
    assert request.url.params["page"] == "1"
    assert request.url.params["per_page"] == "100"
    assert request.url.params["sort"] == "ws|desc"


async def test_dashboard_is_parsed() -> None:
    payload = fixture_json("keysso_dashboard.json")

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        dashboard = await provider.keyword_dashboard("пластиковые окна", base="msk")

    assert dashboard.volume == 31497995
    assert [item.domain for item in dashboard.top] == ["vekamoscow.ru", "okna.ru"]
    assert [item.position for item in dashboard.top] == [1, 2]
    assert dashboard.top[0].url == "/windows-calc/"


async def test_similar_keys_are_parsed() -> None:
    payload = fixture_json("keysso_similar.json")

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        keywords = await provider.similar_keys("пластиковые окна", base="msk", limit=100)

    assert [item.keyword for item in keywords] == [
        "как сделать ремонт на балконе",
        "пластиковые окна цена",
        "окна пвх купить",
    ]
    assert keywords[0].volume == 14791338
    assert keywords[0].source == "keysso"


async def test_similar_keys_limit_is_sent_as_per_page() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(fixture_json("keysso_similar.json"))

    async with mock_client(handler) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        await provider.similar_keys("пластиковые окна", base="msk", limit=500)

    assert captured[0].url.params["per_page"] == "500"
    assert captured[0].url.params["page"] == "1"


async def test_requests_are_throttled_by_the_limiter() -> None:
    limiter = RecordingLimiter()

    async with mock_client(lambda request: json_response(fixture_json("keysso_organic.json"))) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            limiter=limiter,
        )
        await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert limiter.calls == 1


async def test_outdated_session_is_auth_error() -> None:
    payload = {"code": 403, "message": "Сессия устарела.."}

    async with mock_client(lambda request: json_response(payload, 403)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert error.value.kind is ProviderKind.AUTH
    assert "Сессия Keys.so устарела" in error.value.message


async def test_invalid_token_is_auth_error() -> None:
    async with mock_client(lambda request: json_response({"message": "Unauthorized"}, 401)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.similar_keys("окна", base="msk", limit=10)

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.status_code == 401


async def test_bad_request_keeps_the_documented_message() -> None:
    payload = {"code": 400, "message": "Не передан обязательный параметр keyword"}

    async with mock_client(lambda request: json_response(payload, 400)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.keyword_dashboard("   ", base="msk")

    assert error.value.kind is ProviderKind.BAD_REQUEST
    assert error.value.message == "Не передан обязательный параметр keyword"


async def test_server_error_is_unavailable() -> None:
    async with mock_client(
        lambda request: json_response({"message": "Внутренняя ошибка сервера"}, 500),
    ) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=RecordingSleep(),
        )
        with pytest.raises(ProviderError) as error:
            await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert error.value.status_code == 500


async def test_rate_limit_is_retried_with_retry_after() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()
    payload = fixture_json("keysso_organic.json")

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"message": "slow down"}, 429, headers={"Retry-After": "1"})
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=sleep,
        )
        keywords = await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert len(calls) == 2
    assert sleep.calls == [1.0]
    assert len(keywords) == 3


async def test_rate_limit_without_retry_after_waits_the_documented_window() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()
    payload = fixture_json("keysso_organic.json")

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"message": "slow down"}, 429)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=sleep,
        )
        await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert sleep.calls == [RATE_LIMIT_PERIOD]


async def test_retry_after_is_capped() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()
    payload = fixture_json("keysso_organic.json")

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"message": "slow down"}, 429, headers={"Retry-After": "1000"})
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=sleep,
        )
        await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert sleep.calls == [30.0]


async def test_preparing_dashboard_is_retried() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()
    payload = fixture_json("keysso_dashboard.json")

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(202, json={"status": "building"})
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=sleep,
        )
        dashboard = await provider.keyword_dashboard("пластиковые окна", base="msk")

    assert len(calls) == 2
    assert sleep.calls == [2.0]
    assert dashboard.volume == 31497995


async def test_dashboard_still_preparing_is_unavailable() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(202, json={"status": "building"})

    async with mock_client(handler) as client:
        provider = KeysSoProvider(
            "token",
            base_url="https://keysso.test",
            client=client,
            sleep=sleep,
        )
        with pytest.raises(ProviderError) as error:
            await provider.keyword_dashboard("пластиковые окна", base="msk")

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert error.value.status_code == 202
    assert len(calls) == 3
    assert sleep.calls == [2.0, 2.0]


async def test_missing_report_is_empty() -> None:
    async with mock_client(lambda request: json_response({"message": "not found"}, 404)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        keywords = await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert keywords == []


async def test_missing_keyword_gives_empty_dashboard() -> None:
    async with mock_client(lambda request: json_response({"message": "not found"}, 404)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        dashboard = await provider.keyword_dashboard("несуществующий запрос", base="msk")

    assert dashboard.volume is None
    assert dashboard.top == []


async def test_missing_similar_report_is_empty() -> None:
    async with mock_client(lambda request: json_response({"message": "not found"}, 404)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        keywords = await provider.similar_keys("несуществующий запрос", base="msk", limit=10)

    assert keywords == []


async def test_quota_error() -> None:
    async with mock_client(lambda request: json_response({"message": "no money"}, 402)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.organic_keywords("example.ru", base="msk", limit=10)

    assert error.value.kind is ProviderKind.QUOTA


async def test_check_connection_reports_api_limit() -> None:
    payload = fixture_json("keysso_limits.json")

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        result = await provider.check_connection()

    assert result.status == "ok"
    assert "25000" in result.message


async def test_competitor_domains_are_parsed() -> None:
    payload = fixture_json("keysso_competitors.json")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = KeysSoProvider("token", base_url="https://keysso.test", client=client)
        competitors = await provider.competitor_domains("example.ru", base="msk", top=10, limit=50)

    assert [item.domain for item in competitors] == ["competitor.ru", "small.ru"]
    assert competitors[0].common_keywords == 479138
    assert competitors[0].theme == 34.7
    assert competitors[0].pages_in_index == 117711
    assert competitors[0].visibility == 110373
    assert competitors[0].top_positions["it10"] == 742944
    request = captured[0]
    assert request.url.params["base"] == "msk"
    assert request.url.params["domain"] == "example.ru"
    assert request.url.params["top"] == "10"
    assert request.url.params["sort"] == "cnt|desc"
    assert request.url.params["per_page"] == "50"
