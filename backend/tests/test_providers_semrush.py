"""SemRush adapter: CSV parsing, demand metrics and error mapping."""

from __future__ import annotations

import logging

import httpx
import pytest

from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.semrush import GEO_BLOCKED_MESSAGE, SemRushProvider
from tests.conftest import fixture_text
from tests.provider_utils import RecordingSleep, json_response, mock_client, text_response


async def test_domain_organic_csv_is_parsed() -> None:
    csv_text = fixture_text("semrush_domain_organic.csv")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(csv_text)

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keywords = await provider.domain_organic("example.ru", database="ru", limit=50)

    assert len(keywords) == 3
    assert keywords[0].keyword == "переводчик"
    assert keywords[0].position == 1
    assert keywords[0].volume == 37200000
    assert keywords[0].traffic == 4.37
    assert keywords[0].url is not None
    assert keywords[0].url.startswith("https://translate.yandex.ru/")
    assert keywords[0].source == "semrush"
    params = captured[0].url.params
    assert params["type"] == "domain_organic"
    assert params["database"] == "ru"
    assert params["display_limit"] == "50"
    assert params["export_columns"] == "Ph,Po,Nq,Ur,Tr,Cp"


async def test_code_style_headers_are_parsed() -> None:
    csv_text = "Ph;Po;Nq;Ur;Tr;Cp\nпластиковые окна;3;120000;/windows/;12.5;0.4\n"

    async with mock_client(lambda request: text_response(csv_text)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keywords = await provider.domain_organic("example.ru", database="ru", limit=50)

    assert len(keywords) == 1
    assert keywords[0].keyword == "пластиковые окна"
    assert keywords[0].position == 3
    assert keywords[0].volume == 120000
    assert keywords[0].traffic == 12.5


async def test_bom_is_stripped() -> None:
    csv_text = "\ufeffKeyword;Position;Search Volume;Url;Traffic (%);CPC\nокна;2;5000;/okna/;1.5;0.2\n"

    async with mock_client(lambda request: text_response(csv_text)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keywords = await provider.domain_organic("example.ru", database="ru", limit=10)

    assert [item.keyword for item in keywords] == ["окна"]
    assert keywords[0].position == 2


async def test_related_request_uses_documented_parameters() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_related.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        await provider.phrase_related("пластиковые окна", database="ru", limit=30)

    params = captured[0].url.params
    assert params["type"] == "phrase_related"
    assert params["database"] == "ru"
    assert params["phrase"] == "пластиковые окна"
    assert params["export_columns"] == "Ph,Nq,Cp,Kd,Co,Nr,In"
    assert params["display_limit"] == "30"
    assert "display_filter" not in params


async def test_related_nothing_found_is_empty_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    body = fixture_text("semrush_nothing_found.txt")

    async with mock_client(lambda request: text_response(body)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        related = await provider.phrase_related("ии агенты для бизнеса", database="ru", limit=150)

    assert related == []
    assert "phrase_related" in caplog.text
    assert "nothing_found=True" in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        '{"error": "report is not available for the current plan"}',
        "<html><body>maintenance</body></html>",
    ],
)
async def test_unexpected_200_body_is_invalid_response(body: str) -> None:
    async with mock_client(lambda request: text_response(body)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_related("ии агенты", database="ru", limit=30)

    assert error.value.kind is ProviderKind.INVALID_RESPONSE


async def test_related_csv_keeps_demand_metrics() -> None:
    async with mock_client(lambda request: text_response(fixture_text("semrush_related.csv"))) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        related = await provider.phrase_related("пластиковые окна", database="ru", limit=30)

    assert [item.keyword for item in related] == ["окна", "фсин окно", "окна пластиковые"]
    assert related[0].volume == 27100
    assert related[0].difficulty == 39
    assert related[0].cpc == 0.82
    assert related[0].competition == 0.4
    assert related[0].results == 0
    assert related[0].serp_intent == "3"
    assert related[2].serp_intent == "1,0"


async def test_questions_csv_is_parsed() -> None:
    async with mock_client(lambda request: text_response(fixture_text("semrush_questions.csv"))) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        questions = await provider.phrase_questions("пластиковые окна", database="ru", limit=20)

    assert [item.keyword for item in questions] == [
        "как отрегулировать пластиковое окно",
        "как регулировать пластиковые окна",
        "как отрегулировать пластиковые окна",
    ]
    assert questions[0].volume == 2400
    assert questions[0].difficulty == 13
    assert questions[0].serp_intent == "1"


async def test_fullsearch_requests_broad_match_sorted_by_volume() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_fullsearch.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keywords = await provider.phrase_fullsearch("пластиковые окна", database="ru", limit=300)

    params = captured[0].url.params
    assert params["type"] == "phrase_fullsearch"
    assert params["database"] == "ru"
    assert params["phrase"] == "пластиковые окна"
    assert params["export_columns"] == "Ph,Nq,Cp,Kd,Co,Nr,In"
    assert params["display_limit"] == "300"
    assert params["display_sort"] == "nq_desc"
    assert [item.keyword for item in keywords] == [
        "пластиковые окна",
        "окна пластиковые",
        "пластиковые окна цена",
    ]
    assert keywords[0].volume == 18100
    assert keywords[0].difficulty == 47
    assert keywords[0].cpc == 0.87
    assert keywords[0].competition == 0.97
    assert keywords[0].results == 180
    assert keywords[0].serp_intent == "0"


@pytest.mark.parametrize(("requested", "expected"), [(1000, "500"), (500, "500"), (300, "300"), (0, "1")])
async def test_fullsearch_limit_is_capped(requested: int, expected: str) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_fullsearch.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        await provider.phrase_fullsearch("окна", database="ru", limit=requested)

    assert captured[0].url.params["display_limit"] == expected


async def test_phrase_this_returns_demand_metrics() -> None:
    async with mock_client(lambda request: text_response(fixture_text("semrush_phrase_this.csv"))) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keyword = await provider.phrase_this("пластиковые окна", database="ru")

    assert keyword is not None
    assert keyword.keyword == "пластиковые окна"
    assert keyword.volume == 18100
    assert keyword.difficulty == 47
    assert keyword.cpc == 0.87
    assert keyword.competition == 0.97
    assert keyword.results == 180
    assert keyword.serp_intent == "0"


async def test_nothing_found_is_empty() -> None:
    async with mock_client(lambda request: text_response("ERROR 50 :: NOTHING FOUND")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        keywords = await provider.domain_organic("example.ru", database="ru", limit=50)
        fullsearch = await provider.phrase_fullsearch("ии агенты для бизнеса", database="ru", limit=50)

    assert keywords == []
    assert fullsearch == []


async def test_empty_response_is_invalid() -> None:
    async with mock_client(lambda request: text_response("")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_fullsearch("окна", database="ru", limit=10)

    assert error.value.kind is ProviderKind.INVALID_RESPONSE


@pytest.mark.parametrize("error_text", ["ERROR 120 :: WRONG KEY", "ERROR 122 :: INVALID KEY"])
async def test_invalid_key_is_auth_error(error_text: str) -> None:
    async with mock_client(lambda request: text_response(error_text)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.AUTH


@pytest.mark.parametrize(
    "error_text",
    [
        "ERROR 130 :: LIMIT EXCEEDED",
        "ERROR 131 :: NOT ENOUGH UNITS",
        "ERROR 132 :: API UNITS BALANCE IS ZERO",
    ],
)
async def test_limit_errors_are_quota_errors(error_text: str) -> None:
    async with mock_client(lambda request: text_response(error_text)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.QUOTA


@pytest.mark.parametrize(
    "error_text",
    [
        "ERROR 135 :: WRONG EXPORT COLUMNS",
        "ERROR 605 :: Invalid display_offset parameter",
        "ERROR 70 :: WRONG PARAMETER",
    ],
)
async def test_request_errors_are_bad_request(error_text: str) -> None:
    async with mock_client(lambda request: text_response(error_text)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_fullsearch("окна", database="ru", limit=10)

    assert error.value.kind is ProviderKind.BAD_REQUEST


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (448, "Blocked request"),
        (200, "<html><title>Attention Required! | Cloudflare</title></html>"),
    ],
)
async def test_geo_blocking_is_reported(status: int, body: str) -> None:
    async with mock_client(lambda request: text_response(body, status)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.GEO_BLOCKED
    assert error.value.message == GEO_BLOCKED_MESSAGE


async def test_rate_limit_is_retried_with_retry_after() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return text_response("Too many requests", 429, headers={"Retry-After": "2"})
        return text_response(fixture_text("semrush_fullsearch.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client, sleep=sleep)
        keywords = await provider.phrase_fullsearch("окна", database="ru", limit=10)

    assert len(calls) == 2
    assert sleep.calls == [2.0]
    assert len(keywords) == 3


async def test_server_error_is_retried() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return text_response("Internal error", 503)
        return text_response(fixture_text("semrush_related.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client, sleep=sleep)
        related = await provider.phrase_related("окна", database="ru", limit=10)

    assert len(calls) == 2
    assert len(sleep.calls) == 1
    assert len(related) == 3


async def test_server_error_is_unavailable_after_retries() -> None:
    sleep = RecordingSleep()

    async with mock_client(lambda request: text_response("boom", 500)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client, sleep=sleep)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert len(sleep.calls) == 2


async def test_timeout_is_reported_separately() -> None:
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client, sleep=sleep)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_related("окна", database="ru", limit=10)

    assert error.value.kind is ProviderKind.TIMEOUT
    assert len(sleep.calls) == 2


async def test_connection_error_is_unavailable() -> None:
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client, sleep=sleep)
        with pytest.raises(ProviderError) as error:
            await provider.phrase_questions("окна", database="ru", limit=10)

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert error.value.status_code is None


async def test_check_connection_reports_rate_limit() -> None:
    async with mock_client(lambda request: text_response("Too many requests", 429)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.code == "unavailable"
    assert "частоту" in result.message


async def test_check_connection_reports_units() -> None:
    async with mock_client(lambda request: text_response("12345")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()

    assert result.status == "ok"
    assert "12345" in result.message


async def test_check_connection_reports_invalid_key() -> None:
    payload = {"errors": [{"field": "key", "message": "invalid api key"}]}

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.message == "Неверный ключ SemRush"


async def test_check_connection_reports_geo_block() -> None:
    async with mock_client(lambda request: text_response("Blocked request", 448)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.message == GEO_BLOCKED_MESSAGE


SECRET_IN_BODY = "sk-live-secret-key-123"


async def test_invalid_key_json_at_400_is_auth_without_key(caplog: pytest.LogCaptureFixture) -> None:
    payload = {"errors": [{"field": "key", "message": f"invalid api key: {SECRET_IN_BODY}"}]}
    async with mock_client(lambda request: json_response(payload, 400)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Неверный ключ SemRush"
    assert SECRET_IN_BODY not in error.value.message
    assert SECRET_IN_BODY not in caplog.text


async def test_error_122_at_400_is_auth() -> None:
    body = "ERROR 122 :: WRONG FORMAT OR EMPTY KEY"
    async with mock_client(lambda request: text_response(body, 400)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Неверный ключ SemRush"


@pytest.mark.parametrize("status", [200, 400])
async def test_error_120_is_auth_at_any_status(status: int) -> None:
    body = "ERROR 120 :: WRONG KEY - ID PAIR"
    async with mock_client(lambda request: text_response(body, status)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Неверный ключ SemRush"


@pytest.mark.parametrize("status", [200, 400])
async def test_error_132_is_quota(status: int) -> None:
    body = "ERROR 132 :: API UNITS BALANCE IS ZERO"
    async with mock_client(lambda request: text_response(body, status)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.domain_organic("example.ru", database="ru", limit=50)

    assert error.value.kind is ProviderKind.QUOTA


async def test_domain_organic_organic_csv_is_parsed() -> None:
    csv_text = fixture_text("semrush_domain_organic_organic.csv")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(csv_text)

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        competitors = await provider.domain_organic_organic("example.ru", database="ru", limit=50)

    assert [item.domain for item in competitors] == ["competitor.ru", "small.ru"]
    assert competitors[0].common_keywords == 120
    assert competitors[0].organic_keywords == 4500
    assert competitors[0].organic_traffic == 7800
    params = captured[0].url.params
    assert params["type"] == "domain_organic_organic"
    assert params["export_columns"] == "Dn,Cr,Np,Or,Ot"
    assert params["display_limit"] == "50"


async def test_domain_organic_organic_nothing_found_is_empty() -> None:
    async with mock_client(lambda request: text_response("ERROR 50 :: NOTHING FOUND")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        competitors = await provider.domain_organic_organic("example.ru", database="ru", limit=50)

    assert competitors == []


async def test_phrase_organic_csv_is_parsed() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return text_response(fixture_text("semrush_phrase_organic.csv"))

    async with mock_client(handler) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        competitors = await provider.phrase_organic("разработка ии агентов", database="ru", limit=100)

    assert [(item.domain, item.position) for item in competitors] == [
        ("competitor.ru", 1),
        ("small.ru", 5),
        ("weak.ru", 15),
    ]
    assert competitors[0].url == "https://competitor.ru/services"
    assert competitors[0].source == "semrush"
    params = captured[0].url.params
    assert params["type"] == "phrase_organic"
    assert params["database"] == "ru"
    assert params["phrase"] == "разработка ии агентов"
    assert params["export_columns"] == "Po,Ur,Dn"
    assert params["display_limit"] == "100"


async def test_phrase_organic_nothing_found_is_empty() -> None:
    async with mock_client(lambda request: text_response("ERROR 50 :: NOTHING FOUND")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        competitors = await provider.phrase_organic("нет такого запроса", database="ru", limit=50)

    assert competitors == []


def test_phrase_organic_has_spend_rate() -> None:
    from research_panel.models.app_settings import DEFAULT_PROVIDER_SPEND_RATES

    assert DEFAULT_PROVIDER_SPEND_RATES["semrush"]["phrase_organic"] == 1.0
