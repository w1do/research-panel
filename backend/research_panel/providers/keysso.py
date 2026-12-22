"""Keys.so adapter: domain keywords, keyword dashboard and similar keys."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

import httpx

from research_panel.modules.manifest import DEFAULT_KEYSSO_BASE_URL
from research_panel.providers.base import (
    CheckResult,
    CompetitorDomain,
    CreditMeter,
    DashboardItem,
    DemandKeyword,
    DomainKeyword,
    KeywordDashboard,
    ProviderError,
    ProviderKind,
    code_for_provider_error,
)
from research_panel.providers.cache import Cache
from research_panel.providers.http import HttpTransport, RateLimiter, Sleep, create_http_client
from research_panel.providers.redaction import redact_text

NAME = "keysso"
BASE_URL = DEFAULT_KEYSSO_BASE_URL
TIMEOUT = 30.0
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_EMPTY_STATUSES = frozenset({404})
# Keys.so allows 10 API requests in a 10 second window (spec tag "Описание").
RATE_LIMIT_CALLS = 10
RATE_LIMIT_PERIOD = 10.0


class KeysSoProvider:
    """Keys.so API client.

    Requests are throttled to ``RATE_LIMIT_CALLS`` per ``RATE_LIMIT_PERIOD``
    seconds and retried on rate limiting with the documented pause.
    """

    name = NAME
    rate_limit_calls = RATE_LIMIT_CALLS
    rate_limit_period = RATE_LIMIT_PERIOD

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
        cache: Cache | None = None,
        cache_ttl: int = 0,
        use_cache: bool = True,
        sleep: Sleep = asyncio.sleep,
        limiter: RateLimiter | None = None,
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
            limiter=limiter
            if limiter is not None
            else RateLimiter(self.rate_limit_calls, self.rate_limit_period),
            meter=meter,
            project_id=project_id,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def organic_keywords(self, domain: str, *, base: str, limit: int) -> list[DomainKeyword]:
        """Return organic keywords of a domain."""
        data = await self._get(
            "/report/simple/organic/keywords",
            {
                "base": base,
                "domain": domain,
                "page": 1,
                "per_page": limit,
                "sort": "ws|desc",
            },
        )
        if data is None:
            return []
        keywords: list[DomainKeyword] = []
        for row in _rows(data):
            word = str(row.get("word") or "").strip()
            if not word:
                continue
            position = row.get("pos")
            keywords.append(
                DomainKeyword(
                    keyword=word,
                    position=position if isinstance(position, int) and position > 0 else None,
                    volume=_as_int(row.get("ws")),
                    volume_source="wordstat",
                    url=_as_str(row.get("url")),
                    traffic=None,
                    traffic_source=None,
                    source=NAME,
                )
            )
        return keywords

    async def keyword_dashboard(self, keyword: str, *, base: str) -> KeywordDashboard:
        """Return keyword volume and the top domains from the dashboard."""
        data = await self._get(
            "/report/simple/keyword_dashboard",
            {"base": base, "keyword": keyword},
        )
        if data is None:
            return KeywordDashboard(keyword=keyword, volume=None)
        top: list[DashboardItem] = []
        for row in data.get("top") or []:
            domain = str(row.get("domain") or "").strip()
            if not domain:
                continue
            position = row.get("pos")
            top.append(
                DashboardItem(
                    domain=domain.lower().removeprefix("www."),
                    position=position if isinstance(position, int) and position > 0 else None,
                    url=_as_str(row.get("url")),
                )
            )
        return KeywordDashboard(keyword=keyword, volume=_as_int(data.get("ws")), top=top)

    async def similar_keys(self, keyword: str, *, base: str, limit: int) -> list[DemandKeyword]:
        """Return demand keywords similar to the given one.

        The Keys.so spec has no upper bound on ``per_page``, so the caller's
        ``limit`` is sent as the page size of the first result page.
        """
        data = await self._get(
            "/report/simple/similarkeys",
            {
                "base": base,
                "keyword": keyword,
                "page": 1,
                "per_page": limit,
                "sort": "ws|desc",
            },
        )
        if data is None:
            return []
        keys: list[DemandKeyword] = []
        for row in _rows(data):
            word = str(row.get("word") or "").strip()
            if not word:
                continue
            keys.append(DemandKeyword(keyword=word, volume=_as_int(row.get("ws")), source=NAME))
        return keys

    async def competitor_domains(
        self,
        domain: str,
        *,
        base: str,
        top: int = 10,
        limit: int = 50,
    ) -> list[CompetitorDomain]:
        """Return competitor domains for a domain by shared organic keywords."""
        data = await self._get(
            "/report/simple/organic/concurents",
            {
                "base": base,
                "domain": domain,
                "top": 50 if top == 50 else 10,
                "sort": "cnt|desc",
                "page": 1,
                "per_page": max(1, min(limit, 100)),
            },
        )
        if data is None:
            return []
        competitors: list[CompetitorDomain] = []
        for row in _rows(data):
            name = str(row.get("name") or "").strip().lower().removeprefix("www.")
            if not name:
                continue
            positions = {
                f"it{position}": value
                for position in (1, 3, 5, 10, 50)
                if (value := _as_int(row.get(f"it{position}"))) is not None
            }
            competitors.append(
                CompetitorDomain(
                    domain=name,
                    source=NAME,
                    common_keywords=_as_int(row.get("cnt")),
                    theme=_as_float(row.get("theme")),
                    organic_keywords=_as_int(row.get("cnt")),
                    visibility=_as_int(row.get("vis")),
                    pages_in_index=_as_int(row.get("pagesinindex")),
                    percent=_as_float(row.get("perc")),
                    top_positions=positions,
                )
            )
        return competitors

    async def check_connection(self) -> CheckResult:
        """Check the token and report the remaining API limit."""
        try:
            response = await self._transport.get(
                f"{self._base_url}/limits/all",
                params={},
                headers=self._headers(),
                request_timeout=TIMEOUT,
                retry_statuses=RETRY_STATUSES,
                empty_statuses=_EMPTY_STATUSES,
                use_cache=False,
            )
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        if response.status_code in {401, 403}:
            return CheckResult(
                status="error",
                message="Неверный или просроченный токен Keys.so",
                code="auth_failed",
            )
        if response.status_code == 402:
            return CheckResult(
                status="error",
                message="Закончились лимиты Keys.so",
                code="quota_exceeded",
            )
        if response.status_code == 429:
            return CheckResult(
                status="error",
                message="Keys.so ограничил частоту запросов",
                code="unavailable",
            )
        if response.status_code != 200:
            return CheckResult(
                status="error",
                message=f"Keys.so недоступен (HTTP {response.status_code})",
                code="unavailable",
            )
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError):
            return CheckResult(
                status="error",
                message="Keys.so вернул некорректный ответ",
                code="invalid_response",
            )
        if not isinstance(data, dict):
            return CheckResult(
                status="error",
                message="Keys.so вернул некорректный ответ",
                code="invalid_response",
            )
        api_request = data.get("apiRequest") or {}
        limit = _as_int(api_request.get("limit"))
        used = _as_int(api_request.get("usedLimit")) or 0
        if limit is not None:
            return CheckResult(status="ok", message=f"Остаток запросов Keys.so: {limit - used}")
        return CheckResult(status="ok", message="Токен Keys.so принят")

    def _headers(self) -> dict[str, str]:
        return {"X-Keyso-TOKEN": self._api_key, "Accept": "application/json"}

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any] | None:
        response = await self._transport.get(
            f"{self._base_url}{path}",
            params=params,
            headers=self._headers(),
            request_timeout=TIMEOUT,
            retry_statuses=RETRY_STATUSES,
            rate_limit_retry_delay=RATE_LIMIT_PERIOD,
            retry_202=True,
            empty_statuses=_EMPTY_STATUSES,
            cache_validator=_is_json_payload,
        )
        if response.status_code == 404:
            return None
        self._raise_for_status(response)
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError) as error:
            message = "Keys.so вернул некорректный JSON"
            raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME) from error
        if not isinstance(data, dict):
            message = "Keys.so вернул неожиданный формат ответа"
            raise ProviderError(ProviderKind.INVALID_RESPONSE, message, provider=NAME)
        return data

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status in {401, 403}:
            raise ProviderError(
                ProviderKind.AUTH,
                "Сессия Keys.so устарела — обновите токен в настройках",
                provider=NAME,
                status_code=status,
            )
        if status == 402:
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились лимиты Keys.so",
                provider=NAME,
                status_code=status,
            )
        if status == 429:
            raise ProviderError(
                ProviderKind.RATE_LIMIT,
                "Keys.so ограничил частоту запросов, попробуйте позже",
                provider=NAME,
                status_code=status,
            )
        if status == 202:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                "Keys.so не успел подготовить отчёт, попробуйте позже",
                provider=NAME,
                status_code=status,
            )
        if status >= 500:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"Keys.so недоступен (HTTP {status})",
                provider=NAME,
                status_code=status,
            )
        if status != 200:
            message = _error_message(response) or f"Keys.so вернул статус {status}"
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                redact_text(message),
                provider=NAME,
                status_code=status,
            )


def _rows(data: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    rows = data.get("data")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, Mapping)]


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _error_message(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(data, Mapping) and data.get("message"):
        return str(data["message"])
    return None


def _is_json_payload(response: httpx.Response) -> bool:
    try:
        data = response.json()
    except (json.JSONDecodeError, ValueError):
        return False
    return isinstance(data, Mapping)
