"""SerpAPI adapter: parsing, request parameters and error mapping."""

from __future__ import annotations

import httpx
import pytest

from research_panel.models.enums import Device, SearchEngine
from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.serpapi import SerpApiProvider
from research_panel.services.regions import REGIONS_BY_CODE
from tests.conftest import fixture_json
from tests.provider_utils import json_response, mock_client

REGION = REGIONS_BY_CODE["msk"]


async def test_google_serp_is_parsed() -> None:
    payload = fixture_json("serpapi_google.json")

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = SerpApiProvider("test-key", base_url="https://serpapi.test", client=client)
        result = await provider.search(
            "пицца",
            engine=SearchEngine.GOOGLE,
            region=REGION,
            device=Device.DESKTOP,
        )

    assert len(result.organic) == 3
    first = result.organic[0]
    assert first.position == 1
    assert first.domain == "tripadvisor.com"
    assert first.url.startswith("https://www.tripadvisor.com")
    assert first.title
    assert first.description
    assert result.paa == ["Какая пицца самая популярная?", "Сколько калорий в пицце?"]
    assert result.related_searches == ["пицца на дом", "пицца меню"]


async def test_google_request_uses_region_parameters() -> None:
    payload = fixture_json("serpapi_google.json")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = SerpApiProvider("test-key", base_url="https://serpapi.test", client=client)
        await provider.search(
            "пицца",
            engine=SearchEngine.GOOGLE,
            region=REGION,
            device=Device.MOBILE,
        )

    params = captured[0].url.params
    assert params["engine"] == "google"
    assert params["q"] == "пицца"
    assert params["location"] == "Moscow,Russia"
    assert params["gl"] == "ru"
    assert params["hl"] == "ru"
    assert params["google_domain"] == "google.ru"
    assert params["device"] == "mobile"
    assert params["num"] == "10"


async def test_yandex_request_uses_lr() -> None:
    payload = fixture_json("serpapi_yandex.json")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = SerpApiProvider("test-key", base_url="https://serpapi.test", client=client)
        result = await provider.search(
            "пицца",
            engine=SearchEngine.YANDEX,
            region=REGION,
            device=Device.DESKTOP,
        )

    params = captured[0].url.params
    assert params["engine"] == "yandex"
    assert params["text"] == "пицца"
    assert params["lr"] == "213"
    assert params["yandex_domain"] == "yandex.ru"
    domains = [item.domain for item in result.organic]
    assert "pizzamusic.ru" in domains
    assert result.paa == []


async def test_autocomplete_returns_suggestions() -> None:
    payload = fixture_json("serpapi_autocomplete.json")

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = SerpApiProvider("test-key", base_url="https://serpapi.test", client=client)
        suggestions = await provider.autocomplete("пицца", region=REGION, language="ru")

    assert len(suggestions) == 3
    assert all(isinstance(value, str) for value in suggestions)


async def test_auth_error_is_mapped() -> None:
    async with mock_client(lambda request: json_response({"error": "Invalid API key"}, 401)) as client:
        provider = SerpApiProvider("bad-key", base_url="https://serpapi.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.search("q", engine=SearchEngine.GOOGLE, region=REGION, device=Device.DESKTOP)

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Неверный ключ SerpAPI"


async def test_quota_error_is_not_retried() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": "Your account has run out of searches."}, 429)

    async with mock_client(handler) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.search("q", engine=SearchEngine.GOOGLE, region=REGION, device=Device.DESKTOP)

    assert error.value.kind is ProviderKind.QUOTA
    assert len(calls) == 1


async def test_empty_result_is_not_an_error() -> None:
    payload = {
        "search_metadata": {"status": "Success"},
        "error": "Google hasn't returned any results for this query.",
    }

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.search("q", engine=SearchEngine.GOOGLE, region=REGION, device=Device.DESKTOP)

    assert result.organic == []
    assert result.paa == []


async def test_unavailable_is_retried_then_raised() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": "down"}, 503)

    async with mock_client(handler) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.search("q", engine=SearchEngine.GOOGLE, region=REGION, device=Device.DESKTOP)

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert len(calls) == 3


async def test_check_connection_reports_searches_left() -> None:
    async with mock_client(lambda request: json_response({"total_searches_left": 42})) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()

    assert result.status == "ok"
    assert "42" in result.message


async def test_check_connection_reports_invalid_key() -> None:
    async with mock_client(lambda request: json_response({"error": "Invalid API key"}, 401)) as client:
        provider = SerpApiProvider("bad", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.message == "Неверный ключ SerpAPI"


async def test_error_message_hides_credentials() -> None:
    body = {"error": "Bad request api_key=secret123 for q=pizza"}

    async with mock_client(lambda request: json_response(body, 400)) as client:
        provider = SerpApiProvider("secret123", base_url="https://serpapi.test", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.search("q", engine=SearchEngine.GOOGLE, region=REGION, device=Device.DESKTOP)

    assert "secret123" not in error.value.message
