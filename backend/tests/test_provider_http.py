"""HTTP transport: retries, cache and credential redaction."""

from __future__ import annotations

import httpx
import pytest

from research_panel.core.logging import RedactionFilter
from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.cache import MemoryCache, build_cache_key
from research_panel.providers.http import HttpTransport, create_http_client, operation_for_path
from research_panel.providers.redaction import redact_params, redact_text
from tests.provider_utils import RecordingSleep, json_response, mock_client


async def test_transient_error_is_retried() -> None:
    calls: list[httpx.Request] = []
    sleep = RecordingSleep()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"error": "temporary"}, 503)
        return json_response({"ok": True})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", sleep=sleep)
        response = await transport.get("https://api.test/data", params={}, request_timeout=5)

    assert response.status_code == 200
    assert len(calls) == 2
    assert len(sleep.calls) == 1
    assert 0 < sleep.calls[0] <= 2


async def test_auth_error_is_not_retried() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": "unauthorized"}, 401)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test")
        response = await transport.get("https://api.test/data", params={}, request_timeout=5)

    assert response.status_code == 401
    assert len(calls) == 1


async def test_retry_after_is_capped_at_30_seconds() -> None:
    sleep = RecordingSleep()
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"error": "slow"}, 429, headers={"Retry-After": "1000"})
        return json_response({"ok": True})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", sleep=sleep)
        await transport.get("https://api.test/data", params={}, request_timeout=5)

    assert sleep.calls == [30.0]


async def test_timeout_is_retried_then_reported() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("timeout", request=request)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", sleep=RecordingSleep())
        with pytest.raises(ProviderError) as error:
            await transport.get("https://api.test/data", params={}, request_timeout=5)

    assert error.value.kind is ProviderKind.TIMEOUT
    assert len(calls) == 3


async def test_connection_error_is_reported_as_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", sleep=RecordingSleep())
        with pytest.raises(ProviderError) as error:
            await transport.get("https://api.test/data", params={}, request_timeout=5)

    assert error.value.kind is ProviderKind.UNAVAILABLE


async def test_cache_hit_skips_http_call() -> None:
    calls: list[httpx.Request] = []
    cache = MemoryCache()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"value": 1})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", cache=cache, cache_ttl=60)
        first = await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5)
        second = await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5)

    assert first.text == second.text
    assert len(calls) == 1


async def test_errors_are_not_cached() -> None:
    calls: list[httpx.Request] = []
    cache = MemoryCache()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": "unauthorized"}, 401)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", cache=cache, cache_ttl=60)
        await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5)
        await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5)

    assert len(calls) == 2


async def test_use_cache_false_bypasses_cache() -> None:
    calls: list[httpx.Request] = []
    cache = MemoryCache()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"value": 1})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", cache=cache, cache_ttl=60)
        await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5, use_cache=False)
        await transport.get("https://api.test/data", params={"q": "x"}, request_timeout=5, use_cache=False)

    assert len(calls) == 2


async def test_cache_validator_prevents_caching_errors() -> None:
    calls: list[httpx.Request] = []
    cache = MemoryCache()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": "hasn't returned any results"})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", cache=cache, cache_ttl=60)
        validator = lambda response: "error" not in response.text  # noqa: E731
        await transport.get(
            "https://api.test/data",
            params={"q": "x"},
            request_timeout=5,
            cache_validator=validator,
        )
        await transport.get(
            "https://api.test/data",
            params={"q": "x"},
            request_timeout=5,
            cache_validator=validator,
        )

    assert len(calls) == 2


def test_cache_key_hides_credentials() -> None:
    first = build_cache_key("serpapi", "/search.json", {"api_key": "one", "q": "pizza"})
    second = build_cache_key("serpapi", "/search.json", {"api_key": "two", "q": "pizza"})
    other_query = build_cache_key("serpapi", "/search.json", {"api_key": "one", "q": "sushi"})

    assert first == second
    assert first != other_query


def test_redaction_masks_credentials_in_text() -> None:
    text = "GET https://serpapi.com/search.json?api_key=secret123&q=pizza key=other"

    redacted = redact_text(text)

    assert "secret123" not in redacted
    assert "other" not in redacted
    assert "api_key=***" in redacted


def test_redaction_masks_proxy_password() -> None:
    text = "using proxy socks5://user:secret-password@proxy.local:1080"

    redacted = redact_text(text)

    assert "secret-password" not in redacted
    assert "socks5://user:***@proxy.local:1080" in redacted


def test_redaction_masks_apikey_header() -> None:
    header = redact_text("Authorization: Apikey secret-v4-key\nApikey another-secret")

    assert "secret-v4-key" not in header
    assert "another-secret" not in header
    assert "Apikey ***" in header


def test_operation_for_path_maps_v4_endpoints() -> None:
    assert (
        operation_for_path(
            "semrush",
            "/apis/v4/keywords/v1/metrics",
            {"keyword": "seo"},
        )
        == "v4_keyword_metrics"
    )
    assert (
        operation_for_path(
            "semrush",
            "/apis/v4/domain-analytics/v1/organic-search/keywords/monthly",
            {"country": "ru"},
        )
        == "v4_domain_keywords"
    )
    assert (
        operation_for_path(
            "semrush",
            "/apis/v4/domain-analytics/v1/keywords/gap/monthly",
            {},
        )
        == "v4_keyword_gap"
    )
    assert (
        operation_for_path(
            "semrush",
            "/apis/v4/domain-analytics/v1/meta/countries",
            {},
        )
        == "v4_check"
    )
    assert operation_for_path("semrush", "/", {"type": "domain_organic"}) == "domain_organic"


def test_redact_params_masks_known_names() -> None:
    params = redact_params({"api_key": "secret", "key": "secret", "q": "pizza"})

    assert params == {"api_key": "***", "key": "***", "q": "pizza"}


def test_logging_filter_masks_credentials() -> None:
    import logging

    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        __file__,
        1,
        "HTTP Request: GET https://serpapi.com/search.json?api_key=secret&q=x",
        None,
        None,
    )

    assert RedactionFilter().filter(record) is True
    assert "secret" not in record.getMessage()


async def test_http_client_sets_default_user_agent() -> None:
    client = create_http_client(timeout=1.0)
    try:
        assert client.headers["User-Agent"].startswith("research-panel/")
    finally:
        await client.aclose()


async def test_max_elapsed_stops_retries() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"error": "unavailable"}, 503)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="test", sleep=RecordingSleep())
        with pytest.raises(ProviderError) as error:
            await transport.get(
                "https://api.test/data",
                params={},
                request_timeout=5,
                max_elapsed=0.001,
            )

    assert error.value.kind is ProviderKind.TIMEOUT
    assert "бюджет" in error.value.message
