"""OpenCode Go (OpenAI-compatible) LLM client tests."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.llm import (
    LIST_TIMEOUT,
    REQUEST_TIMEOUT,
    LlmModelNotFoundError,
    LlmProvider,
)
from tests.conftest import fixture_json
from tests.provider_utils import RecordingSleep, json_response, mock_client, text_response


async def test_successful_json_response() -> None:
    payload = fixture_json("llm_recommendation.json")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="deepseek-v4.1-flash")

    assert result["title"].startswith("Пластиковые окна")
    request = captured[0]
    assert request.headers["Authorization"] == "Bearer key"
    assert request.headers["x-opencode-session"]
    assert request.headers["User-Agent"].startswith("research-panel/")
    body = json.loads(request.content)
    assert body["model"] == "deepseek-v4.1-flash"
    assert body["max_tokens"] == 12000
    assert body["temperature"] == 0.4
    assert body["response_format"] == {"type": "json_object"}


async def test_missing_session_error_is_not_retried() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"error": {"code": "MissingSessionID", "message": "no session"}}, 400)

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.BAD_REQUEST
    assert "сессию OpenCode Go" in error.value.message
    assert len(calls) == 1


async def test_bad_request_retries_without_response_format() -> None:
    payload = fixture_json("llm_recommendation.json")
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            return json_response({"error": {"message": "response_format is not supported"}}, 400)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result["h1"]
    assert len(bodies) == 2
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]


async def test_auth_error_message() -> None:
    async with mock_client(lambda request: json_response({"error": "bad key"}, 401)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Неверный ключ OpenCode Go"


async def test_entitlement_error_message() -> None:
    payload = {"error": {"type": "EntitlementError", "message": "subscription required"}}

    async with mock_client(lambda request: json_response(payload, 403)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.AUTH
    assert error.value.message == "Нужна подписка OpenCode Go"


async def test_non_json_content_is_invalid_response() -> None:
    payload = {"choices": [{"message": {"content": "not json"}}]}

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.INVALID_RESPONSE


async def test_check_connection_warns_about_unknown_model() -> None:
    payload = {"data": [{"id": "other-model"}]}

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = LlmProvider(
            "key",
            base_url="https://llm.test/v1",
            model="deepseek-v4.1-flash",
            client=client,
        )
        result = await provider.check_connection()

    assert result.status == "warning"
    assert "deepseek-v4.1-flash" in result.message


async def test_check_connection_uses_usage_endpoint_for_opencode() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response({"usage": 10})

    async with mock_client(handler) as client:
        provider = LlmProvider(
            "key",
            base_url="https://opencode.ai/inference/go/openai/v1",
            client=client,
        )
        result = await provider.check_connection()

    assert result.status == "ok"
    assert captured[0].url.path == "/inference/go/v1/usage"


async def test_check_connection_cloudflare_block_is_unavailable() -> None:
    async with mock_client(lambda request: text_response("error code: 1010", 403)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.code == "unavailable"
    assert "Cloudflare" in result.message


async def test_check_connection_subscription_403_is_forbidden() -> None:
    async with mock_client(
        lambda request: json_response({"error": {"type": "AuthError", "message": "no plan"}}, 403)
    ) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.check_connection()

    assert result.status == "error"
    assert result.code == "forbidden"


async def test_cloudflare_html_403_is_unavailable_on_completion() -> None:
    async with mock_client(
        lambda request: text_response(
            "<html><title>Attention Required! | Cloudflare</title></html>",
            403,
            headers={"content-type": "text/html"},
        )
    ) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.UNAVAILABLE
    assert "Cloudflare" in error.value.message


async def test_check_connection_sends_user_agent() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return json_response({"data": [{"id": "deepseek-v4.1-flash"}]})

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        await provider.check_connection()

    assert captured[0].headers["User-Agent"].startswith("research-panel/")


async def test_fenced_json_is_parsed() -> None:
    content = '```json\n{"title": "ok", "nested": {"value": 1}}\n```'
    payload = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result == {"title": "ok", "nested": {"value": 1}}
    assert len(calls) == 1


async def test_invalid_json_is_retried_with_strict_system_reminder() -> None:
    payload = fixture_json("llm_recommendation.json")
    valid = payload["choices"][0]["message"]["content"]
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        content = "not json" if len(bodies) == 1 else valid
        return json_response({"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result["title"]
    assert len(bodies) == 2
    first_messages = bodies[0]["messages"]
    second_messages = bodies[1]["messages"]
    assert isinstance(first_messages, list)
    assert isinstance(second_messages, list)
    assert first_messages[0]["role"] == "user"
    assert second_messages[0]["role"] == "system"
    assert "строгий JSON" in second_messages[0]["content"]


async def test_invalid_json_exhausts_attempts(caplog: pytest.LogCaptureFixture) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return json_response({"choices": [{"message": {"content": "not json"}, "finish_reason": "stop"}]})

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.INVALID_RESPONSE
    assert len(calls) == 4
    assert "attempt 1/4 failed: kind=invalid_json" in caplog.text
    assert "not json" not in caplog.text


async def test_first_balanced_object_is_extracted() -> None:
    content = 'Ответ: {"title": "ok", "nested": {"value": 1}} конец'
    payload = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result == {"title": "ok", "nested": {"value": 1}}


async def test_reasoning_content_is_used_when_content_is_empty() -> None:
    content = '{"title": "ok"}'
    payload = {
        "choices": [{"message": {"content": "", "reasoning_content": content}, "finish_reason": "stop"}]
    }

    async with mock_client(lambda request: json_response(payload)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result == {"title": "ok"}


async def test_truncated_response_is_retried_with_larger_budget() -> None:
    bodies: list[dict[str, Any]] = []
    truncated = {"choices": [{"message": {"content": '{"title": "ok"'}, "finish_reason": "length"}]}
    complete = {"choices": [{"message": {"content": '{"title": "ok"}'}, "finish_reason": "stop"}]}

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return json_response(truncated if len(bodies) == 1 else complete)

    async with mock_client(handler) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        result = await provider.complete("prompt", model="model")

    assert result == {"title": "ok"}
    assert len(bodies) == 2
    assert bodies[1]["max_tokens"] > bodies[0]["max_tokens"]
    messages = bodies[1]["messages"]
    assert isinstance(messages, list)
    assert any("компактнее" in str(item.get("content")) for item in messages if isinstance(item, dict))


async def test_missing_model_reports_hint() -> None:
    payload = {"error": {"message": "model not found", "type": "invalid_request_error"}}

    async with mock_client(lambda request: json_response(payload, 404)) as client:
        provider = LlmProvider("key", base_url="https://llm.test/v1", client=client)
        with pytest.raises(LlmModelNotFoundError) as error:
            await provider.complete("prompt", model="missing-model")

    assert error.value.code == "model_not_found"
    assert "missing-model" in error.value.message
    assert "llm/models" in error.value.message


async def test_network_error_keeps_real_cause() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("read timeout", request=request)

    async with mock_client(handler) as client:
        provider = LlmProvider(
            "key",
            base_url="https://llm.test/v1",
            client=client,
            sleep=RecordingSleep(),
        )
        with pytest.raises(ProviderError) as error:
            await provider.complete("prompt", model="model")

    assert error.value.kind is ProviderKind.TIMEOUT
    assert "ReadTimeout" in error.value.message
    assert len(calls) == 4


@pytest.mark.parametrize("status", [408, 409, 425, 429, 529])
async def test_transient_statuses_are_retried(status: int) -> None:
    calls: list[httpx.Request] = []
    payload = {"choices": [{"message": {"content": '{"title": "ok"}'}, "finish_reason": "stop"}]}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return json_response({"error": "temporary"}, status)
        return json_response(payload)

    async with mock_client(handler) as client:
        provider = LlmProvider(
            "key",
            base_url="https://llm.test/v1",
            client=client,
            sleep=RecordingSleep(),
        )
        result = await provider.complete("prompt", model="model")

    assert result == {"title": "ok"}
    assert len(calls) == 2


def test_llm_uses_separate_connect_and_read_timeouts() -> None:
    assert REQUEST_TIMEOUT.connect == 15.0
    assert REQUEST_TIMEOUT.read == 240.0
    assert LIST_TIMEOUT.read == 30.0
