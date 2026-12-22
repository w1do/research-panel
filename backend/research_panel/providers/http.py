"""HTTP transport with retries, rate limiting and response caching."""

from __future__ import annotations

import asyncio
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import urlparse

import httpx

from research_panel import __version__
from research_panel.core.logging import get_logger
from research_panel.providers.base import CreditMeter, ProviderError, ProviderKind
from research_panel.providers.cache import Cache, build_cache_key
from research_panel.providers.redaction import redact_text

logger = get_logger(__name__)

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER = 30.0
MAX_ATTEMPTS = 3

Sleep = Callable[[float], Awaitable[None]]
RequestTimeout = float | httpx.Timeout
USER_AGENT = f"research-panel/{__version__}"


class RateLimiter:
    """In-process sliding window limiter."""

    def __init__(self, max_calls: int, period: float) -> None:
        self._max_calls = max_calls
        self._period = period
        self._calls: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a call is allowed in the current window."""
        async with self._lock:
            while True:
                now = time.monotonic()
                while self._calls and now - self._calls[0] >= self._period:
                    self._calls.popleft()
                if len(self._calls) < self._max_calls:
                    self._calls.append(now)
                    return
                await asyncio.sleep(max(self._period - (now - self._calls[0]), 0.0))


class ConcurrencyLimiter:
    """Caps the number of simultaneous requests."""

    def __init__(self, limit: int) -> None:
        self._semaphore = asyncio.Semaphore(limit)

    async def acquire(self) -> None:
        await self._semaphore.acquire()

    def release(self) -> None:
        self._semaphore.release()


class HttpTransport:
    """Performs provider requests with retries, limits and caching."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        provider: str,
        cache: Cache | None = None,
        cache_ttl: int = 0,
        use_cache: bool = True,
        sleep: Sleep = asyncio.sleep,
        max_attempts: int = MAX_ATTEMPTS,
        limiter: RateLimiter | None = None,
        concurrency: ConcurrencyLimiter | None = None,
        meter: CreditMeter | None = None,
        project_id: int | None = None,
    ) -> None:
        self._client = client
        self._provider = provider
        self._cache = cache
        self._cache_ttl = cache_ttl
        self._use_cache = use_cache
        self._sleep = sleep
        self._max_attempts = max_attempts
        self._limiter = limiter
        self._concurrency = concurrency
        self._meter = meter
        self._project_id = project_id

    async def get(
        self,
        url: str,
        *,
        params: Mapping[str, Any],
        headers: Mapping[str, str] | None = None,
        request_timeout: RequestTimeout,
        retry_statuses: frozenset[int] = RETRY_STATUSES,
        rate_limit_retry_delay: float | None = None,
        retry_202: bool = False,
        empty_statuses: frozenset[int] = frozenset({404}),
        use_cache: bool | None = None,
        cache_validator: Callable[[httpx.Response], bool] | None = None,
        max_elapsed: float | None = None,
        projected_credits: float | None = None,
        credits_for_response: Callable[[httpx.Response], float] | None = None,
    ) -> httpx.Response:
        """GET a provider endpoint, retrying transient failures."""
        return await self.request(
            "GET",
            url,
            params=params,
            headers=headers,
            request_timeout=request_timeout,
            retry_statuses=retry_statuses,
            rate_limit_retry_delay=rate_limit_retry_delay,
            retry_202=retry_202,
            empty_statuses=empty_statuses,
            use_cache=use_cache,
            cache_validator=cache_validator,
            max_elapsed=max_elapsed,
            projected_credits=projected_credits,
            credits_for_response=credits_for_response,
        )

    async def post(
        self,
        url: str,
        *,
        json_body: Mapping[str, Any],
        headers: Mapping[str, str] | None = None,
        request_timeout: RequestTimeout,
        retry_statuses: frozenset[int] = RETRY_STATUSES,
        max_elapsed: float | None = None,
    ) -> httpx.Response:
        """POST JSON to a provider endpoint, retrying transient failures."""
        return await self.request(
            "POST",
            url,
            json_body=json_body,
            headers=headers,
            request_timeout=request_timeout,
            retry_statuses=retry_statuses,
            use_cache=False,
            max_elapsed=max_elapsed,
        )

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        request_timeout: RequestTimeout,
        retry_statuses: frozenset[int] = RETRY_STATUSES,
        rate_limit_retry_delay: float | None = None,
        retry_202: bool = False,
        empty_statuses: frozenset[int] = frozenset({404}),
        use_cache: bool | None = None,
        cache_validator: Callable[[httpx.Response], bool] | None = None,
        max_elapsed: float | None = None,
        projected_credits: float | None = None,
        credits_for_response: Callable[[httpx.Response], float] | None = None,
    ) -> httpx.Response:
        """Perform a provider request, retrying transient failures."""
        params = params or {}
        enabled = self._use_cache if use_cache is None else use_cache
        v4_billing = projected_credits is not None or credits_for_response is not None
        endpoint = urlparse(url).path
        cache_key: str | None = None
        if method == "GET" and enabled and self._cache is not None and self._cache_ttl > 0:
            cache_key = build_cache_key(self._provider, endpoint, params)
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return httpx.Response(200, text=cached)

        operation = operation_for_path(self._provider, endpoint, params)
        started = time.monotonic()
        attempt = 1
        while True:
            response: httpx.Response | None = None
            if self._meter is not None:
                if v4_billing:
                    await self._meter.check(
                        self._provider,
                        operation,
                        projected=float(projected_credits or 0.0),
                    )
                else:
                    await self._meter.check(self._provider, operation)
            if self._limiter is not None:
                await self._limiter.acquire()
            if self._concurrency is not None:
                await self._concurrency.acquire()
            try:
                response = await self._client.request(
                    method,
                    url,
                    params=dict(params),
                    json=dict(json_body) if json_body is not None else None,
                    headers=dict(headers) if headers else None,
                    timeout=request_timeout,
                )
            except httpx.TimeoutException as error:
                if attempt >= self._max_attempts:
                    message = _error_message(self._provider, error)
                    raise ProviderError(
                        ProviderKind.TIMEOUT,
                        message,
                        provider=self._provider,
                    ) from error
                logger.warning("%s: timeout, retrying attempt %s", self._provider, attempt)
                delay = self._backoff(attempt)
                self._ensure_budget(started, delay, max_elapsed)
                await self._sleep(delay)
                attempt += 1
                continue
            except httpx.HTTPError as error:
                if attempt >= self._max_attempts:
                    message = _error_message(self._provider, error)
                    raise ProviderError(
                        ProviderKind.UNAVAILABLE,
                        message,
                        provider=self._provider,
                    ) from error
                logger.warning("%s: connection error, retrying attempt %s", self._provider, attempt)
                delay = self._backoff(attempt)
                self._ensure_budget(started, delay, max_elapsed)
                await self._sleep(delay)
                attempt += 1
                continue
            finally:
                if self._concurrency is not None:
                    self._concurrency.release()

            if self._meter is not None:
                if v4_billing:
                    if response.status_code == 200 and credits_for_response is not None:
                        amount = float(credits_for_response(response))
                        if amount > 0:
                            await self._meter.charge(self._provider, operation, credits=amount)
                elif response.status_code not in {401, 403}:
                    await self._meter.charge(self._provider, operation, credits=0.0)
            if response.status_code in empty_statuses:
                return response

            if response.status_code == 202 and retry_202 and attempt < self._max_attempts:
                retry_202_delay = self._retry_after(response)
                retry_202_delay = retry_202_delay if retry_202_delay is not None else 2.0
                self._ensure_budget(started, retry_202_delay, max_elapsed)
                await self._sleep(retry_202_delay)
                attempt += 1
                continue

            if response.status_code in retry_statuses and attempt < self._max_attempts:
                retry_delay = self._retry_after(response)
                logger.warning(
                    "%s: status %s, retrying attempt %s",
                    self._provider,
                    response.status_code,
                    attempt,
                )
                if retry_delay is None and response.status_code == 429:
                    retry_delay = rate_limit_retry_delay
                retry_delay = retry_delay if retry_delay is not None else self._backoff(attempt)
                self._ensure_budget(started, retry_delay, max_elapsed)
                await self._sleep(retry_delay)
                attempt += 1
                continue

            if (
                response.status_code == 200
                and cache_key is not None
                and self._cache is not None
                and (cache_validator is None or cache_validator(response))
            ):
                await self._cache.set(cache_key, response.text, self._cache_ttl)
            return response

    def _ensure_budget(self, started: float, delay: float, max_elapsed: float | None) -> None:
        if max_elapsed is not None and time.monotonic() - started + delay > max_elapsed:
            message = f"{self._provider}: превышен общий бюджет времени запроса"
            raise ProviderError(ProviderKind.TIMEOUT, message, provider=self._provider)

    def _backoff(self, attempt: int) -> float:
        base = min(30.0, 2.0 ** (attempt - 1))
        return base + random.uniform(0.0, base * 0.5)

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        raw = response.headers.get("Retry-After")
        if raw is None:
            return None
        try:
            delay = float(raw.strip())
        except ValueError:
            return None
        return min(max(delay, 0.0), MAX_RETRY_AFTER)


def operation_for_path(provider: str, path: str, params: Mapping[str, Any] | None = None) -> str:
    """Map a provider endpoint to the spend accounting operation name."""
    values = params or {}
    normalized = path.rstrip("/") or "/"
    if provider == "serpapi":
        if normalized == "/search.json":
            engine = str(values.get("engine") or "")
            return "autocomplete" if "autocomplete" in engine else "search"
        if normalized == "/account.json":
            return "account"
    if provider == "keysso":
        mapping = {
            "/report/simple/organic/keywords": "organic",
            "/report/simple/organic/concurents": "organic_concurents",
            "/report/simple/keyword_dashboard": "dashboard",
            "/report/simple/similarkeys": "similar",
            "/limits/all": "limits",
        }
        return mapping.get(normalized, "request")
    if provider == "semrush":
        v4_operations = {
            "/apis/v4/keywords/v1/metrics": "v4_keyword_metrics",
            "/apis/v4/domain-analytics/v1/domain-summaries/monthly": "v4_domain_summaries",
            "/apis/v4/domain-analytics/v1/domain-summaries/trend/monthly": "v4_domain_trend",
            "/apis/v4/backlinks/v1/overview": "v4_backlinks_overview",
            "/apis/v4/domain-analytics/v1/keywords/gap/monthly": "v4_keyword_gap",
            "/apis/v4/domain-analytics/v1/organic-search/pages/monthly": "v4_domain_pages",
            "/apis/v4/domain-analytics/v1/organic-search/keywords/monthly": "v4_domain_keywords",
            "/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly": "v4_keyword_changes",
            "/apis/v4/domain-analytics/v1/organic-search/pages/changes/monthly": "v4_page_changes",
            "/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly": "v4_serp_results",
            "/apis/v4/keywords/v1/ideas/broad-match": "v4_keyword_ideas_broad",
            "/apis/v4/keywords/v1/ideas/related": "v4_keyword_ideas_related",
            "/apis/v4/domain-analytics/v1/organic-search/competitors/monthly": "v4_domain_competitors",
            "/apis/v4/domain-analytics/v1/meta/countries": "v4_check",
        }
        if normalized in v4_operations:
            return v4_operations[normalized]
        if normalized == "/users/countapiunits.html":
            return "check"
        return str(values.get("type") or "request")
    if provider == "llm":
        if normalized.endswith("/chat/completions"):
            return "chat"
        if normalized.endswith("/models"):
            return "models"
        if normalized.endswith("/usage"):
            return "usage"
    return "request"


def _error_message(provider: str, error: httpx.HTTPError) -> str:
    detail = redact_text(str(error))[:300]
    message = f"{provider}: {type(error).__name__}"
    return f"{message}: {detail}" if detail else message


def create_http_client(
    *,
    timeout: RequestTimeout,
    proxy_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    headers: Mapping[str, str] | None = None,
) -> httpx.AsyncClient:
    """Build an async HTTP client with the requested timeout and proxy."""
    merged_headers = {"User-Agent": USER_AGENT, **dict(headers or {})}
    kwargs: dict[str, Any] = {
        "timeout": timeout if isinstance(timeout, httpx.Timeout) else httpx.Timeout(timeout),
        "headers": merged_headers,
    }
    if proxy_url:
        kwargs["proxy"] = proxy_url
    if transport is not None:
        kwargs["transport"] = transport
    return httpx.AsyncClient(**kwargs)
