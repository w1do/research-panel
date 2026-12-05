"""Connection check codes of all providers."""

from __future__ import annotations

import httpx
import pytest

from research_panel.providers.keysso import KeysSoProvider
from research_panel.providers.llm import LlmProvider
from research_panel.providers.semrush import SemRushProvider
from research_panel.providers.serpapi import SerpApiProvider
from tests.provider_utils import RecordingSleep, json_response, mock_client, text_response


async def test_serpapi_check_codes() -> None:
    async with mock_client(lambda request: json_response({"error": "bad"}, 401)) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()
    assert result.status == "error"
    assert result.code == "auth_failed"

    async with mock_client(lambda request: json_response({"error": "quota"}, 429)) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()
    assert result.code == "quota_exceeded"

    async with mock_client(lambda request: json_response({}, 503)) as client:
        provider = SerpApiProvider(
            "key",
            base_url="https://serpapi.test",
            client=client,
            sleep=RecordingSleep(),
        )
        result = await provider.check_connection()
    assert result.code == "unavailable"

    async with mock_client(lambda request: httpx.Response(200, text="not json")) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()
    assert result.code == "invalid_response"

    async with mock_client(lambda request: json_response({"total_searches_left": 7})) as client:
        provider = SerpApiProvider("key", base_url="https://serpapi.test", client=client)
        result = await provider.check_connection()
    assert result.status == "ok"
    assert result.code is None


async def test_keysso_check_codes() -> None:
    async with mock_client(lambda request: json_response({"message": "expired"}, 403)) as client:
        provider = KeysSoProvider("key", base_url="https://keysso.test", client=client)
        result = await provider.check_connection()
    assert result.code == "auth_failed"

    async with mock_client(lambda request: json_response({"message": "quota"}, 402)) as client:
        provider = KeysSoProvider("key", base_url="https://keysso.test", client=client)
        result = await provider.check_connection()
    assert result.code == "quota_exceeded"

    async with mock_client(lambda request: httpx.Response(200, text="not json")) as client:
        provider = KeysSoProvider("key", base_url="https://keysso.test", client=client)
        result = await provider.check_connection()
    assert result.code == "invalid_response"

    async with mock_client(
        lambda request: json_response({"apiRequest": {"limit": 100, "usedLimit": 10}})
    ) as client:
        provider = KeysSoProvider("key", base_url="https://keysso.test", client=client)
        result = await provider.check_connection()
    assert result.status == "ok"
    assert result.code is None


async def test_semrush_check_codes() -> None:
    async with mock_client(lambda request: text_response("Blocked request", 448)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "geo_blocked"

    async with mock_client(lambda request: text_response("ERROR 120 :: WRONG KEY")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "auth_failed"

    async with mock_client(
        lambda request: json_response(
            {"errors": [{"field": "key", "message": "invalid api key: sk-live-secret-123"}]},
            400,
        )
    ) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "auth_failed"
    assert result.message == "Неверный ключ SemRush"
    assert "sk-live-secret-123" not in result.message

    async with mock_client(
        lambda request: text_response("ERROR 122 :: WRONG FORMAT OR EMPTY KEY", 400)
    ) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "auth_failed"

    async with mock_client(
        lambda request: text_response("ERROR 132 :: API UNITS BALANCE IS ZERO", 400)
    ) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "quota_exceeded"

    async with mock_client(lambda request: text_response("ERROR 130 :: LIMIT")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "quota_exceeded"

    async with mock_client(lambda request: text_response("boom", 500)) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "unavailable"

    async with mock_client(lambda request: text_response("garbage")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.code == "invalid_response"

    async with mock_client(lambda request: text_response("12345")) as client:
        provider = SemRushProvider("key", base_url="https://semrush.test", client=client)
        result = await provider.check_connection()
    assert result.status == "ok"
    assert result.code is None


async def test_llm_check_codes() -> None:
    async with mock_client(lambda request: json_response({"error": "bad"}, 401)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.check_connection()
    assert result.code == "auth_failed"

    async with mock_client(lambda request: json_response({"error": "entitlement"}, 403)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.check_connection()
    assert result.code == "forbidden"

    async with mock_client(lambda request: json_response({"data": [{"id": "other-model"}]})) as client:
        provider = LlmProvider(
            "key",
            base_url="https://llm.test/v1",
            model="deepseek-v4.1-flash",
            client=client,
        )
        result = await provider.check_connection()
    assert result.status == "warning"
    assert result.code == "model_not_found"

    async with mock_client(lambda request: httpx.Response(200, text="not json")) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.check_connection()
    assert result.code == "invalid_response"


async def test_serpapi_check_does_not_log_api_key(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    from research_panel.core.logging import configure_logging

    configure_logging()
    logging.getLogger().addHandler(caplog.handler)
    caplog.set_level(logging.INFO)
    secret = "super-secret-api-key-1234"

    async with mock_client(lambda request: json_response({"total_searches_left": 1})) as client:
        provider = SerpApiProvider(secret, base_url="https://serpapi.test", client=client)
        await provider.check_connection()

    assert secret not in caplog.text
    assert "api_key=***" in caplog.text
