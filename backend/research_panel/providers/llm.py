"""OpenAI-compatible LLM client with structured JSON output."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx

from research_panel.modules.manifest import DEFAULT_LLM_BASE_URL, DEFAULT_LLM_MODEL
from research_panel.providers.base import (
    CheckResult,
    CreditMeter,
    ProviderError,
    ProviderKind,
    code_for_provider_error,
)
from research_panel.providers.http import USER_AGENT, HttpTransport, Sleep, create_http_client
from research_panel.providers.redaction import redact_text

NAME = "llm"
CONNECT_TIMEOUT = 15.0
READ_TIMEOUT = 240.0
LIST_READ_TIMEOUT = 30.0
WRITE_TIMEOUT = 60.0
POOL_TIMEOUT = 15.0
MAX_TOKENS = 12000
COMPACT_MAX_TOKENS = 24000
TEMPERATURE = 0.4
MAX_ATTEMPTS = 4
RETRY_BUDGET = 600.0
DEFAULT_BASE_URL = DEFAULT_LLM_BASE_URL
DEFAULT_MODEL = DEFAULT_LLM_MODEL
RETRY_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})
REQUEST_TIMEOUT = httpx.Timeout(
    connect=CONNECT_TIMEOUT,
    read=READ_TIMEOUT,
    write=WRITE_TIMEOUT,
    pool=POOL_TIMEOUT,
)
LIST_TIMEOUT = httpx.Timeout(
    connect=CONNECT_TIMEOUT,
    read=LIST_READ_TIMEOUT,
    write=WRITE_TIMEOUT,
    pool=POOL_TIMEOUT,
)
CLOUDFLARE_BLOCK_MESSAGE = "Запрос заблокирован Cloudflare — проверьте User-Agent или прокси"
MODEL_HINT = "Выберите модель из списка /api/settings/services/llm/models"
STRICT_JSON_REMINDER = "Верни только строгий JSON-объект без markdown, пояснений и текста вокруг."
logger = logging.getLogger(__name__)


class LlmModelNotFoundError(ProviderError):
    """The configured model is not available for this key."""

    code = "model_not_found"

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(ProviderKind.BAD_REQUEST, message, provider=NAME, status_code=status_code)


class LlmProvider:
    """LLM client working with OpenCode Go and other OpenAI-compatible APIs."""

    name = NAME

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
        meter: CreditMeter | None = None,
        project_id: int | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._client = client or create_http_client(timeout=REQUEST_TIMEOUT, proxy_url=proxy_url)
        self._transport = HttpTransport(
            self._client,
            provider=NAME,
            use_cache=False,
            sleep=sleep,
            max_attempts=MAX_ATTEMPTS,
            meter=meter,
            project_id=project_id,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def complete(self, prompt: str, *, model: str) -> dict[str, Any]:
        """Ask the model for a JSON object described by the prompt."""
        deadline = time.monotonic() + RETRY_BUDGET
        last_reason = "unknown"
        last_kind = "invalid_json"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            body = self._body(prompt, model)
            if attempt > 1:
                body["messages"] = [
                    {"role": "system", "content": STRICT_JSON_REMINDER},
                    *body["messages"],
                ]
            response = await self._post(body, max_elapsed=remaining)
            if response.status_code == 400 and not _is_missing_session(response):
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    retry_body = self._body(prompt, model, response_format=False)
                    if attempt > 1:
                        retry_body["messages"] = [
                            {"role": "system", "content": STRICT_JSON_REMINDER},
                            *retry_body["messages"],
                        ]
                    response = await self._post(retry_body, max_elapsed=remaining)
            self._raise_for_status(response, model=model)
            try:
                choice = _first_choice(response)
                if _finish_reason(choice) == "length":
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    compact = self._body(prompt, model, max_tokens=COMPACT_MAX_TOKENS)
                    compact["messages"] = [
                        *([{"role": "system", "content": STRICT_JSON_REMINDER}] if attempt > 1 else []),
                        *compact["messages"],
                        {
                            "role": "user",
                            "content": "Ответ обрезан. Верни ответ компактнее: только JSON без пояснений.",
                        },
                    ]
                    response = await self._post(compact, max_elapsed=remaining)
                    self._raise_for_status(response, model=model)
                    choice = _first_choice(response)
                content = _message_text(choice)
            except ProviderError as error:
                if error.kind is not ProviderKind.INVALID_RESPONSE:
                    raise
                last_kind = "invalid_payload"
                last_reason = "invalid_payload"
            else:
                payload = _parse_json_object(content)
                if payload is not None:
                    return payload
                last_kind = "invalid_json"
                last_reason = _finish_reason(choice) or "unknown"
            logger.warning(
                "LLM attempt %s/%s failed: kind=%s",
                attempt,
                MAX_ATTEMPTS,
                last_kind,
            )
            if attempt >= MAX_ATTEMPTS or time.monotonic() >= deadline:
                break
        message = f"Модель вернула ответ без корректного JSON ({last_reason})"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME)

    def _body(
        self,
        prompt: str,
        model: str,
        *,
        max_tokens: int = MAX_TOKENS,
        response_format: bool = True,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": TEMPERATURE,
        }
        if response_format:
            body["response_format"] = {"type": "json_object"}
        return body

    async def list_models(self) -> list[dict[str, str]]:
        """Return models advertised by the OpenAI-compatible endpoint."""
        response = await self._transport.get(
            f"{self._base_url}/models",
            params={},
            headers=self._headers(),
            request_timeout=LIST_TIMEOUT,
            retry_statuses=RETRY_STATUSES,
            empty_statuses=frozenset(),
            use_cache=False,
            max_elapsed=RETRY_BUDGET,
        )
        self._raise_for_status(response)
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError) as error:
            message = "OpenCode Go вернул некорректный ответ"
            raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME) from error
        items = data.get("data") if isinstance(data, dict) else None
        if not isinstance(items, list):
            message = "OpenCode Go вернул ответ без списка моделей"
            raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME)
        models: list[dict[str, str]] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            model_id = str(item["id"])
            name = str(item.get("name") or model_id)
            models.append({"id": model_id, "name": name})
        return models

    async def check_connection(self) -> CheckResult:
        """Check the key and, when possible, the configured model."""
        host = (urlparse(self._base_url).hostname or "").casefold()
        if host == "opencode.ai":
            url = "https://opencode.ai/inference/go/v1/usage"
            models_url = False
        else:
            url = f"{self._base_url}/models"
            models_url = True
        try:
            response = await self._transport.get(
                url,
                params={},
                headers=self._headers(),
                request_timeout=LIST_TIMEOUT,
                retry_statuses=RETRY_STATUSES,
                empty_statuses=frozenset(),
                use_cache=False,
                max_elapsed=RETRY_BUDGET,
            )
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        if response.status_code == 401:
            return CheckResult(status="error", message="Неверный ключ OpenCode Go", code="auth_failed")
        if response.status_code == 403:
            if _is_cloudflare_block(response):
                return CheckResult(
                    status="error",
                    message=CLOUDFLARE_BLOCK_MESSAGE,
                    code="unavailable",
                )
            return CheckResult(
                status="error",
                message="Нужна подписка OpenCode Go",
                code="forbidden",
            )
        if response.status_code == 402:
            return CheckResult(
                status="error",
                message="Закончились лимиты OpenCode Go",
                code="quota_exceeded",
            )
        if response.status_code == 429:
            return CheckResult(
                status="error",
                message="OpenCode Go ограничил частоту запросов",
                code="unavailable",
            )
        if response.status_code != 200:
            return CheckResult(
                status="error",
                message=f"OpenCode Go недоступен (HTTP {response.status_code})",
                code="unavailable",
            )
        if models_url:
            try:
                data = response.json()
            except (json.JSONDecodeError, ValueError):
                return CheckResult(
                    status="error",
                    message="OpenCode Go вернул некорректный ответ",
                    code="invalid_response",
                )
            models = _model_ids(data)
            if models and self._model not in models:
                return CheckResult(
                    status="warning",
                    message=f"Модель {self._model} не найдена в списке доступных",
                    code="model_not_found",
                )
        return CheckResult(status="ok", message="Ключ OpenCode Go принят")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "x-opencode-session": str(uuid.uuid4()),
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }

    async def _post(self, body: dict[str, Any], *, max_elapsed: float = RETRY_BUDGET) -> httpx.Response:
        return await self._transport.post(
            f"{self._base_url}/chat/completions",
            json_body=body,
            headers=self._headers(),
            request_timeout=REQUEST_TIMEOUT,
            retry_statuses=RETRY_STATUSES,
            max_elapsed=max_elapsed,
        )

    def _raise_for_status(self, response: httpx.Response, *, model: str | None = None) -> None:
        status = response.status_code
        if model is not None and (status == 404 or _is_model_missing(response)):
            message = f"Модель {model} не найдена — {MODEL_HINT}"
            raise LlmModelNotFoundError(message, status_code=status)
        if status == 401:
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ OpenCode Go",
                provider=NAME,
                status_code=status,
            )
        if status == 403:
            if _is_cloudflare_block(response):
                raise ProviderError(
                    ProviderKind.UNAVAILABLE,
                    CLOUDFLARE_BLOCK_MESSAGE,
                    provider=NAME,
                    status_code=status,
                )
            raise ProviderError(
                ProviderKind.AUTH,
                "Нужна подписка OpenCode Go",
                provider=NAME,
                status_code=status,
            )
        if status == 400:
            if _is_missing_session(response):
                message = "Не удалось установить сессию OpenCode Go"
            else:
                message = f"OpenCode Go отклонил запрос: {_error_message(response)}"
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                redact_text(message),
                provider=NAME,
                status_code=status,
            )
        if status == 429:
            raise ProviderError(
                ProviderKind.RATE_LIMIT,
                "OpenCode Go ограничил частоту запросов, попробуйте позже",
                provider=NAME,
                status_code=status,
            )
        if status >= 500:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"OpenCode Go недоступен (HTTP {status})",
                provider=NAME,
                status_code=status,
            )
        if status != 200:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"OpenCode Go вернул неожиданный статус {status}",
                provider=NAME,
                status_code=status,
            )


def _is_cloudflare_block(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "").casefold()
    text = response.text.casefold()
    return "text/html" in content_type or "error code: 10" in text or "cloudflare" in text


JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _first_choice(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError) as error:
        message = "OpenCode Go вернул некорректный ответ"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME) from error
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        message = "OpenCode Go вернул ответ без choices"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME)
    return choices[0]


def _finish_reason(choice: dict[str, Any]) -> str | None:
    reason = choice.get("finish_reason")
    return reason if isinstance(reason, str) else None


def _message_text(choice: dict[str, Any]) -> str:
    message = choice.get("message")
    if not isinstance(message, dict):
        message = {}
    content = _text_value(message.get("content"))
    if not content:
        content = _text_value(message.get("reasoning_content"))
    if not content:
        message_text = "OpenCode Go вернул ответ без содержимого"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message_text, provider=NAME)
    return content


def _text_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts).strip()
    return ""


def _parse_json_object(text: str) -> dict[str, Any] | None:
    candidates: list[str] = [text.strip()]
    candidates.extend(match.group(1).strip() for match in JSON_FENCE.finditer(text))
    for candidate in candidates:
        parsed = _load_object(candidate)
        if parsed is not None:
            return parsed
    balanced = _first_balanced_object(text)
    return _load_object(balanced) if balanced is not None else None


def _load_object(candidate: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(candidate)
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _first_balanced_object(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def _is_model_missing(response: httpx.Response) -> bool:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    error = data.get("error")
    message = ""
    code = ""
    if isinstance(error, dict):
        message = str(error.get("message") or "")
        code = str(error.get("code") or error.get("type") or "")
    else:
        message = str(error or data.get("message") or "")
    text = f"{message} {code}".casefold()
    return any(
        marker in text
        for marker in ("model_not_found", "model not found", "unknown model", "invalid model", "model is not")
    )


def _is_missing_session(response: httpx.Response) -> bool:
    try:
        body = response.text
    except (UnicodeDecodeError, httpx.HTTPError):
        return False
    return "MissingSessionID" in body


def _error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return response.text[:300]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])
        if error:
            return str(error)
        if data.get("message"):
            return str(data["message"])
    return "некорректный запрос"


def _model_ids(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return []
    items = data.get("data")
    if not isinstance(items, list):
        return []
    return [str(item.get("id")) for item in items if isinstance(item, dict) and item.get("id")]
