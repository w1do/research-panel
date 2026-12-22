"""SerpAPI adapter: Google and Yandex organic results, PAA and suggestions."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

import httpx

from research_panel.models.enums import Device, SearchEngine
from research_panel.modules.manifest import DEFAULT_SERPAPI_BASE_URL
from research_panel.providers.base import (
    CheckResult,
    CreditMeter,
    ProviderError,
    ProviderKind,
    SerpItem,
    SerpResult,
    code_for_provider_error,
    extract_domain,
)
from research_panel.providers.cache import Cache
from research_panel.providers.http import (
    ConcurrencyLimiter,
    HttpTransport,
    RateLimiter,
    Sleep,
    create_http_client,
)
from research_panel.providers.redaction import redact_text
from research_panel.services.regions import Region

NAME = "serpapi"
TIMEOUT = 60.0
_NO_RETRY_429 = frozenset({500, 502, 503, 504})


class SerpApiProvider:
    """Search engine results through SerpAPI."""

    name = NAME

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_SERPAPI_BASE_URL,
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
        cache: Cache | None = None,
        cache_ttl: int = 0,
        use_cache: bool = True,
        sleep: Sleep = asyncio.sleep,
        limiter: RateLimiter | None = None,
        concurrency: ConcurrencyLimiter | None = None,
        meter: CreditMeter | None = None,
        project_id: int | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = client or create_http_client(timeout=TIMEOUT, proxy_url=proxy_url)
        self._transport = HttpTransport(
            self._client,
            provider=NAME,
            cache=cache,
            cache_ttl=cache_ttl,
            use_cache=use_cache,
            sleep=sleep,
            limiter=limiter,
            concurrency=concurrency,
            meter=meter,
            project_id=project_id,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def search(
        self,
        query: str,
        *,
        engine: SearchEngine,
        region: Region,
        device: Device,
    ) -> SerpResult:
        """Fetch organic results, PAA and related searches for a query."""
        params = self._search_params(query, engine=engine, region=region, device=device)
        response = await self._transport.get(
            f"{self._base_url}/search.json",
            params=params,
            request_timeout=TIMEOUT,
            retry_statuses=_NO_RETRY_429,
            cache_validator=_is_successful_payload,
        )
        self._raise_for_status(response)
        data = _parse_json(response)
        error = data.get("error")
        if error:
            message = redact_text(str(error))
            if "hasn't returned any results" in message or "didn't return any results" in message:
                return SerpResult()
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                f"SerpAPI отклонил запрос: {message}",
                provider=NAME,
                status_code=response.status_code,
            )
        metadata = data.get("search_metadata") or {}
        if metadata.get("status") != "Success":
            message = "SerpAPI вернул ответ без статуса Success"
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                message,
                provider=NAME,
                status_code=response.status_code,
            )
        organic: list[SerpItem] = []
        for index, item in enumerate(data.get("organic_results") or []):
            if len(organic) >= 10:
                break
            link = str(item.get("link") or "").strip()
            if not link:
                continue
            position = item.get("position")
            organic.append(
                SerpItem(
                    position=int(position) if isinstance(position, int) else index + 1,
                    url=link,
                    domain=extract_domain(link),
                    title=str(item.get("title") or ""),
                    description=str(item.get("snippet") or ""),
                )
            )
        paa = [
            str(question["question"])
            for question in data.get("related_questions") or []
            if question.get("question")
        ]
        related = [
            str(search["query"]) for search in data.get("related_searches") or [] if search.get("query")
        ]
        return SerpResult(organic=organic, paa=paa, related_searches=related)

    async def autocomplete(self, query: str, *, region: Region, language: str) -> list[str]:
        """Fetch Google autocomplete suggestions."""
        params = {
            "api_key": self._api_key,
            "engine": "google_autocomplete",
            "q": query,
            "gl": region.google.gl,
            "hl": language,
        }
        response = await self._transport.get(
            f"{self._base_url}/search.json",
            params=params,
            request_timeout=TIMEOUT,
            retry_statuses=_NO_RETRY_429,
            cache_validator=_is_successful_payload,
        )
        self._raise_for_status(response)
        data = _parse_json(response)
        return [
            str(suggestion["value"])
            for suggestion in data.get("suggestions") or []
            if suggestion.get("value")
        ]

    async def check_connection(self) -> CheckResult:
        """Check the API key and report the remaining searches."""
        try:
            response = await self._transport.get(
                f"{self._base_url}/account.json",
                params={"api_key": self._api_key},
                request_timeout=TIMEOUT,
                retry_statuses=_NO_RETRY_429,
                use_cache=False,
            )
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        if response.status_code == 401:
            return CheckResult(status="error", message="Неверный ключ SerpAPI", code="auth_failed")
        if response.status_code in {402, 429}:
            return CheckResult(
                status="error",
                message="Закончились поисковые запросы SerpAPI",
                code="quota_exceeded",
            )
        if response.status_code != 200:
            return CheckResult(
                status="error",
                message=f"SerpAPI недоступен (HTTP {response.status_code})",
                code="unavailable",
            )
        try:
            data = _parse_json(response)
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        left = data.get("total_searches_left") or data.get("plan_searches_left")
        if isinstance(left, int):
            return CheckResult(status="ok", message=f"Остаток поисков: {left}")
        return CheckResult(status="ok", message="Ключ SerpAPI принят")

    def _search_params(
        self,
        query: str,
        *,
        engine: SearchEngine,
        region: Region,
        device: Device,
    ) -> dict[str, Any]:
        if engine is SearchEngine.YANDEX:
            return {
                "api_key": self._api_key,
                "engine": "yandex",
                "text": query,
                "lr": region.yandex.lr,
                "yandex_domain": region.yandex.yandex_domain,
                "lang": region.yandex.lang,
            }
        return {
            "api_key": self._api_key,
            "engine": "google",
            "q": query,
            "location": region.google.location,
            "gl": region.google.gl,
            "hl": region.google.hl,
            "google_domain": region.google.google_domain,
            "device": device.value,
            "num": 10,
        }

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status == 401:
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SerpAPI",
                provider=NAME,
                status_code=status,
            )
        if status == 429:
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились поисковые запросы SerpAPI",
                provider=NAME,
                status_code=status,
            )
        if status == 400:
            message = _error_message(response) or "некорректный запрос"
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                f"SerpAPI отклонил запрос: {redact_text(message)}",
                provider=NAME,
                status_code=status,
            )
        if status >= 500:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"SerpAPI недоступен (HTTP {status})",
                provider=NAME,
                status_code=status,
            )
        if status != 200:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"SerpAPI вернул неожиданный статус {status}",
                provider=NAME,
                status_code=status,
            )


def _parse_json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError) as error:
        message = "SerpAPI вернул некорректный JSON"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME) from error
    if not isinstance(data, dict):
        message = "SerpAPI вернул неожиданный формат ответа"
        raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME)
    return data


def _error_message(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(data, dict) and data.get("error"):
        return str(data["error"])
    return None


def _is_successful_payload(response: httpx.Response) -> bool:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return False
    if not isinstance(data, Mapping):
        return False
    metadata = data.get("search_metadata")
    return isinstance(metadata, Mapping) and metadata.get("status") == "Success" and "error" not in data
