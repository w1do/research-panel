from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from research_panel.core.logging import get_logger
from research_panel.models.app_settings import DEFAULT_PROVIDER_SPEND_RATES
from research_panel.modules.manifest import DEFAULT_SEMRUSH_BASE_URL
from research_panel.providers.base import (
    CheckResult,
    CompetitorDomain,
    CreditMeter,
    DemandKeyword,
    DomainKeyword,
    PhraseCompetitor,
    ProviderError,
    ProviderKind,
    code_for_provider_error,
    extract_domain,
)
from research_panel.providers.cache import Cache
from research_panel.providers.http import HttpTransport, Sleep, create_http_client
from research_panel.providers.redaction import redact_text

logger = get_logger(__name__)

NAME = "semrush"
TIMEOUT = 30.0
GEO_BLOCKED_MESSAGE = "SemRush блокирует запросы с IP РФ — укажите proxy_url в настройках SemRush"
RETRY_STATUSES = frozenset({429, 500, 501, 502, 503, 504, 505})
MAX_ROW_LIMIT = 500
DOMAIN_ORGANIC_PATH = "/apis/v4/domain-analytics/v1/organic-search/keywords/monthly"
PHRASE_ORGANIC_PATH = "/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly"
DOMAIN_COMPETITORS_PATH = "/apis/v4/domain-analytics/v1/organic-search/competitors/monthly"
KEYWORD_METRICS_PATH = "/apis/v4/keywords/v1/metrics"
BROAD_MATCH_PATH = "/apis/v4/keywords/v1/ideas/broad-match"
RELATED_PATH = "/apis/v4/keywords/v1/ideas/related"
CHECK_PATH = "/apis/v4/domain-analytics/v1/meta/countries"
DOMAIN_ORGANIC_FIELDS = (
    "keyword,position,position_previous,position_difference,volume,cpc,keyword_difficulty,"
    "competition_density,results,url,traffic,traffic_percent,trends,intents,keyword_serp_features"
)
DOMAIN_COMPETITORS_FIELDS = "domain,common_keywords,organic_positions,organic_traffic,competition_density"
PHRASE_ORGANIC_FIELDS = "position,domain,url,traffic,keyword_serp_features,serp_feature"
_PAA_MARKERS = frozenset({"paa", "people_also_ask", "people-also-ask"})
_AI_OVERVIEW_MARKERS = frozenset({"ai_overview", "ai-overview"})
_QUOTA_RE = re.compile(r"(quota|api units?|not enough units|units? (?:balance|limit)|limit exceeded)")
_AUTH_RE = re.compile(r"(invalid api key|wrong key|unauthorized|authentication|forbidden|invalid token)")


class SemRushV4Client:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_SEMRUSH_BASE_URL,
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
        cache: Cache | None = None,
        cache_ttl: int = 0,
        use_cache: bool = True,
        sleep: Sleep = asyncio.sleep,
        limiter: Any = None,
        meter: CreditMeter | None = None,
        project_id: int | None = None,
        rates: Mapping[str, float] | None = None,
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
            meter=meter,
            project_id=project_id,
        )
        self._rates = dict(DEFAULT_PROVIDER_SPEND_RATES["semrush"])
        if rates:
            self._rates.update({str(key): float(value) for key, value in rates.items()})

    async def aclose(self) -> None:
        await self._client.aclose()

    async def domain_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
        month: str | None = None,
    ) -> list[DomainKeyword]:
        row_limit = _row_limit(limit)
        params = {
            "url": domain,
            "scope": "ROOT_DOMAIN",
            "country": country_from_database(database),
            "device_type": _device_type(device),
            "month": _month_param(month),
            "position_type": "ORGANIC",
            "limit": row_limit,
            "offset": 0,
            "fields": DOMAIN_ORGANIC_FIELDS,
        }
        payload = await self._request(
            DOMAIN_ORGANIC_PATH,
            params=params,
            operation="v4_domain_keywords",
            fixed=False,
            limit=row_limit,
        )
        keywords: list[DomainKeyword] = []
        for row in _data_rows(payload):
            keyword = _domain_keyword(row)
            if keyword is not None:
                keywords.append(keyword)
        if not keywords:
            logger.info(
                "semrush: domain_organic returned no rows for %r (nothing_found=True)",
                domain,
            )
        return keywords

    async def phrase_fullsearch(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        row_limit = _row_limit(limit)
        params = {
            "keyword": phrase,
            "country": country_from_database(database),
            "limit": row_limit,
            "offset": 0,
            "order_by": "search_volume",
            "direction": "DESC",
        }
        payload = await self._request(
            BROAD_MATCH_PATH,
            params=params,
            operation="v4_keyword_ideas_broad",
            fixed=False,
            limit=row_limit,
        )
        return _ideas_payload(payload, "phrase_fullsearch", phrase)

    async def phrase_related(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        row_limit = _row_limit(limit)
        params = {
            "keyword": phrase,
            "country": country_from_database(database),
            "limit": row_limit,
            "offset": 0,
        }
        payload = await self._request(
            RELATED_PATH,
            params=params,
            operation="v4_keyword_ideas_related",
            fixed=False,
            limit=row_limit,
        )
        return _ideas_payload(payload, "phrase_related", phrase)

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        row_limit = _row_limit(limit)
        params = {
            "keyword": phrase,
            "country": country_from_database(database),
            "limit": row_limit,
            "offset": 0,
            "is_question": "true",
        }
        payload = await self._request(
            BROAD_MATCH_PATH,
            params=params,
            operation="v4_keyword_ideas_broad",
            fixed=False,
            limit=row_limit,
        )
        return _ideas_payload(payload, "phrase_questions", phrase)

    async def phrase_this(
        self,
        phrase: str,
        *,
        database: str,
        device: str = "desktop",
        month: str | None = None,
    ) -> DemandKeyword | None:
        params = {
            "keyword": phrase,
            "country": country_from_database(database),
            "month": _month_param(month),
        }
        payload = await self._request(
            KEYWORD_METRICS_PATH,
            params=params,
            operation="v4_keyword_metrics",
            fixed=True,
            limit=None,
        )
        if "data" not in payload:
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
            )
        data = payload.get("data")
        if data is None:
            return None
        if not isinstance(data, Mapping):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
            )
        if not _has_metrics(data):
            logger.info(
                "semrush: phrase_this returned no keyword for %r (nothing_found=True)",
                phrase,
            )
            return None
        meta = payload.get("meta")
        meta_keyword = _as_str(meta.get("keyword")) if isinstance(meta, Mapping) else None
        return _demand_keyword(meta_keyword or phrase, data)

    async def domain_organic_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 50,
        device: str = "desktop",
        month: str | None = None,
    ) -> list[CompetitorDomain]:
        row_limit = _row_limit(limit)
        params = {
            "domain": domain,
            "country": country_from_database(database),
            "device_type": _device_type(device),
            "month": _month_param(month),
            "limit": row_limit,
            "offset": 0,
            "fields": DOMAIN_COMPETITORS_FIELDS,
        }
        payload = await self._request(
            DOMAIN_COMPETITORS_PATH,
            params=params,
            operation="v4_domain_competitors",
            fixed=False,
            limit=row_limit,
        )
        competitors: list[CompetitorDomain] = []
        for row in _data_rows(payload):
            name = _domain_name(row.get("domain"))
            if not name:
                continue
            competitors.append(
                CompetitorDomain(
                    domain=name,
                    source=NAME,
                    common_keywords=_as_int(row.get("common_keywords")),
                    organic_keywords=_as_int(row.get("organic_positions")),
                    organic_traffic=_as_int(row.get("organic_traffic")),
                    competition_density=_as_float(row.get("competition_density")),
                )
            )
        if not competitors:
            logger.info(
                "semrush: domain_organic_organic returned no rows for %r (nothing_found=True)",
                domain,
            )
        return competitors

    async def phrase_organic(
        self,
        phrase: str,
        *,
        database: str,
        limit: int = 100,
        device: str = "desktop",
        month: str | None = None,
    ) -> list[PhraseCompetitor]:
        row_limit = _row_limit(limit)
        params = {
            "keyword": phrase,
            "country": country_from_database(database),
            "device_type": _device_type(device),
            "month": _month_param(month),
            "position_type": "ORGANIC",
            "limit": row_limit,
            "offset": 0,
            "fields": PHRASE_ORGANIC_FIELDS,
        }
        payload = await self._request(
            PHRASE_ORGANIC_PATH,
            params=params,
            operation="v4_serp_results",
            fixed=False,
            limit=row_limit,
        )
        competitors: list[PhraseCompetitor] = []
        for row in _data_rows(payload):
            url = _as_str(row.get("url"))
            domain = _domain_name(row.get("domain"))
            if not domain and url:
                domain = extract_domain(url)
            position = _as_int(row.get("position"))
            if not domain or domain == "www" or position is None or position <= 0:
                continue
            competitors.append(
                PhraseCompetitor(
                    domain=domain,
                    position=position,
                    url=url,
                    source=NAME,
                    traffic=_as_int(row.get("traffic")),
                    serp_features=_normalize_markers(row.get("keyword_serp_features")),
                )
            )
        if not competitors:
            logger.info(
                "semrush: phrase_organic returned no rows for %r (nothing_found=True)",
                phrase,
            )
        return competitors

    async def check_connection(self) -> CheckResult:
        try:
            response = await self._transport.get(
                self._url(CHECK_PATH),
                params={},
                headers=self._headers(),
                request_timeout=TIMEOUT,
                retry_statuses=frozenset(),
                empty_statuses=frozenset(),
                use_cache=False,
                projected_credits=0.0,
                credits_for_response=lambda response: 0.0,
            )
            self._raise_for_v4(response)
            payload = _parse_json(response.text)
            if not isinstance(payload, Mapping) or not isinstance(payload.get("data"), list):
                raise ProviderError(
                    ProviderKind.INVALID_RESPONSE,
                    "SemRush вернул некорректный ответ",
                    provider=NAME,
                    status_code=response.status_code,
                )
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        return CheckResult(status="ok", message="Ключ SemRush v4 принят")

    async def _request(
        self,
        path: str,
        *,
        params: Mapping[str, Any],
        operation: str,
        fixed: bool,
        limit: int | None,
    ) -> dict[str, Any]:
        rate = self._rate(operation)
        if fixed:
            projected = rate
            credits = _fixed_credit_callback(rate)
        else:
            projected = rate * max(int(limit or 0), 1)
            credits = _row_credit_callback(rate)
        response = await self._transport.get(
            self._url(path),
            params=params,
            headers=self._headers(),
            request_timeout=TIMEOUT,
            retry_statuses=RETRY_STATUSES,
            cache_validator=_is_v4_success_payload,
            projected_credits=projected,
            credits_for_response=credits,
        )
        self._raise_for_v4(response)
        payload = _parse_json(response.text)
        if not isinstance(payload, dict):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул некорректный JSON",
                provider=NAME,
                status_code=response.status_code,
            )
        return payload

    def _raise_for_v4(self, response: httpx.Response) -> None:
        status = response.status_code
        text = (response.text or "").strip()
        payload = _parse_json(text)
        if status == 448 or _looks_blocked(text):
            raise ProviderError(
                ProviderKind.GEO_BLOCKED,
                GEO_BLOCKED_MESSAGE,
                provider=NAME,
                status_code=status,
            )
        if status in {401, 403}:
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SemRush",
                provider=NAME,
                status_code=status,
            )
        if status == 402 or _is_quota_failure(payload):
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились лимиты SemRush",
                provider=NAME,
                status_code=status,
            )
        if status == 429:
            raise ProviderError(
                ProviderKind.RATE_LIMIT,
                "SemRush ограничил частоту запросов, попробуйте позже",
                provider=NAME,
                status_code=status,
            )
        if status >= 500:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"SemRush недоступен (HTTP {status})",
                provider=NAME,
                status_code=status,
            )
        if _is_auth_failure(payload):
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SemRush",
                provider=NAME,
                status_code=status,
            )
        if _is_quota_failure(payload):
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились лимиты SemRush",
                provider=NAME,
                status_code=status,
            )
        if _is_geo_failure(payload):
            raise ProviderError(
                ProviderKind.GEO_BLOCKED,
                GEO_BLOCKED_MESSAGE,
                provider=NAME,
                status_code=status,
            )
        if status != 200:
            detail = self._safe_error_message(payload)
            suffix = f": {detail}" if detail else ""
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                f"SemRush вернул ошибку (HTTP {status}){suffix}",
                provider=NAME,
                status_code=status,
            )
        if not text:
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул пустой ответ",
                provider=NAME,
                status_code=status,
            )
        if payload is None:
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул некорректный JSON",
                provider=NAME,
                status_code=status,
            )
        if not isinstance(payload, dict):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
                status_code=status,
            )
        meta = payload.get("meta")
        failed = payload.get("error") is not None or (isinstance(meta, dict) and meta.get("success") is False)
        if failed:
            if _is_auth_failure(payload):
                raise ProviderError(
                    ProviderKind.AUTH,
                    "Неверный ключ SemRush",
                    provider=NAME,
                    status_code=status,
                )
            if _is_quota_failure(payload):
                raise ProviderError(
                    ProviderKind.QUOTA,
                    "Закончились лимиты SemRush",
                    provider=NAME,
                    status_code=status,
                )
            if _is_geo_failure(payload):
                raise ProviderError(
                    ProviderKind.GEO_BLOCKED,
                    GEO_BLOCKED_MESSAGE,
                    provider=NAME,
                    status_code=status,
                )
            code = _error_code(payload)
            detail = self._safe_error_message(payload)
            prefix = f"SemRush вернул ошибку (код {code})" if code is not None else "SemRush вернул ошибку"
            suffix = f": {detail}" if detail else ""
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                f"{prefix}{suffix}",
                provider=NAME,
                status_code=status,
            )
        if not isinstance(meta, dict) or meta.get("success") is not True:
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
                status_code=status,
            )

    def _safe_error_message(self, payload: Any) -> str:
        if not isinstance(payload, Mapping):
            return ""
        error = payload.get("error")
        message: Any = None
        if isinstance(error, Mapping):
            message = error.get("message") or error.get("description")
        elif isinstance(error, str):
            message = error
        if message is None:
            return ""
        text = redact_text(str(message))
        if self._api_key:
            text = text.replace(self._api_key, "***")
        return " ".join(text.split())[:300]

    def _rate(self, operation: str) -> float:
        return float(self._rates.get(operation, DEFAULT_PROVIDER_SPEND_RATES["semrush"].get(operation, 1.0)))

    def _url(self, path: str) -> str:
        return f"{self._base_url}{path}"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Apikey {self._api_key}"}


def country_from_database(value: str | None) -> str:
    raw = (value or "").strip().casefold()
    if raw.startswith("mobile-"):
        raw = raw.removeprefix("mobile-")
    if len(raw) == 2 and raw.isalpha():
        return raw
    return "ru"


def _ideas_payload(payload: dict[str, Any], method: str, phrase: str) -> list[DemandKeyword]:
    keywords: list[DemandKeyword] = []
    for row in _data_rows(payload):
        keyword = _as_str(row.get("keyword"))
        if not keyword:
            continue
        metrics = row.get("metrics")
        if metrics is None:
            metrics = {}
        if not isinstance(metrics, Mapping):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
            )
        keywords.append(_demand_keyword(keyword, metrics))
    if not keywords:
        logger.info(
            "semrush: %s returned no rows for %r (nothing_found=True)",
            method,
            phrase,
        )
    return keywords


def _data_rows(payload: dict[str, Any]) -> list[Mapping[str, Any]]:
    if "data" not in payload:
        raise ProviderError(
            ProviderKind.INVALID_RESPONSE,
            "SemRush вернул неожиданный формат ответа",
            provider=NAME,
        )
    data = payload.get("data")
    if not isinstance(data, list):
        raise ProviderError(
            ProviderKind.INVALID_RESPONSE,
            "SemRush вернул неожиданный формат ответа",
            provider=NAME,
        )
    rows: list[Mapping[str, Any]] = []
    for item in data:
        if not isinstance(item, Mapping):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат ответа",
                provider=NAME,
            )
        rows.append(item)
    return rows


def _domain_keyword(row: Mapping[str, Any]) -> DomainKeyword | None:
    keyword = _as_str(row.get("keyword"))
    if not keyword:
        return None
    features_raw = row.get("keyword_serp_features")
    features = _normalize_markers(features_raw)
    features_present = isinstance(features_raw, list)
    paa, ai_overview = _feature_flags(features, features_present)
    intents = _normalize_markers(row.get("intents"))
    traffic_value = row.get("traffic")
    if traffic_value is None:
        traffic_value = row.get("traffic_percent")
    traffic = _as_float(traffic_value)
    return DomainKeyword(
        keyword=keyword,
        position=_as_int(row.get("position")),
        volume=_as_int(row.get("volume")),
        volume_source="google",
        url=_as_str(row.get("url")),
        traffic=traffic,
        traffic_source=NAME,
        source=NAME,
        difficulty=_as_int(row.get("keyword_difficulty")),
        cpc=_money_usd(row.get("cpc"), cents=False),
        competition=_ratio(row.get("competition_density")),
        results=_as_int(row.get("results")),
        intents=intents,
        position_previous=_as_int(row.get("position_previous")),
        position_change=_as_int(row.get("position_difference")),
        serp_features=features,
        trends=_as_int_list(row.get("trends")),
        paa=paa,
        ai_overview=ai_overview,
    )


def _demand_keyword(keyword: str, metrics: Mapping[str, Any]) -> DemandKeyword:
    features_raw = metrics.get("serp_features")
    features = _normalize_markers(features_raw)
    features_present = isinstance(features_raw, list)
    paa, ai_overview = _feature_flags(features, features_present)
    intents = _normalize_markers(metrics.get("intents"))
    return DemandKeyword(
        keyword=keyword,
        volume=_as_int(metrics.get("search_volume")),
        source=NAME,
        difficulty=_as_int(metrics.get("keyword_difficulty")),
        cpc=_money_usd(metrics.get("cpc"), cents=True),
        competition=_ratio(metrics.get("competitive_density")),
        results=_as_int(metrics.get("number_of_results")),
        serp_intent=intents[0] if intents else None,
        intents=intents,
        serp_features=features,
        trends=_as_int_list(metrics.get("trends")),
        paa=paa,
        ai_overview=ai_overview,
    )


def _has_metrics(metrics: Mapping[str, Any]) -> bool:
    scalar_fields = (
        "search_volume",
        "cpc",
        "keyword_difficulty",
        "competitive_density",
        "number_of_results",
    )
    if any(metrics.get(name) is not None for name in scalar_fields):
        return True
    return bool(
        _normalize_markers(metrics.get("intents"))
        or _normalize_markers(metrics.get("serp_features"))
        or _as_int_list(metrics.get("trends"))
    )


def _feature_flags(features: list[str], present: bool) -> tuple[bool | None, bool | None]:
    if not present:
        return None, None
    normalized = set(features)
    return bool(normalized & _PAA_MARKERS), bool(normalized & _AI_OVERVIEW_MARKERS)


def _normalize_markers(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple, set, frozenset)):
        items = list(value)
    else:
        return []
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text is None:
            continue
        normalized = text.casefold()
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def _as_int_list(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, str):
        items: list[Any] = value.split(",")
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        return []
    result: list[int] = []
    for item in items:
        parsed = _as_int(item)
        if parsed is not None:
            result.append(parsed)
    return result


def _money_usd(value: Any, *, cents: bool) -> float | None:
    if value is None:
        return None
    if isinstance(value, Mapping):
        amount = _as_float(value.get("value"))
        return amount
    amount = _as_float(value)
    if amount is None:
        return None
    return amount / 100.0 if cents else amount


def _ratio(value: Any) -> float | None:
    amount = _as_float(value)
    if amount is None:
        return None
    return round(amount / 100.0, 4)


def _domain_name(value: Any) -> str:
    text = _as_str(value)
    if text is None:
        return ""
    return text.casefold().removeprefix("www.")


def _row_limit(limit: int) -> int:
    return max(1, min(int(limit), MAX_ROW_LIMIT))


def _device_type(device: Any) -> str:
    value = str(device or "desktop").strip().casefold()
    return "MOBILE" if value == "mobile" else "DESKTOP"


def _month_param(month: str | None) -> str:
    if month is not None:
        text = month.strip()
        if text:
            return text
    return datetime.now(tz=UTC).strftime("%Y-%m")


def _fixed_credit_callback(rate: float) -> Callable[[httpx.Response], float]:
    def credits(response: httpx.Response) -> float:
        return rate if _is_v4_success_payload(response) else 0.0

    return credits


def _row_credit_callback(rate: float) -> Callable[[httpx.Response], float]:
    def credits(response: httpx.Response) -> float:
        return rate * _response_row_count(response)

    return credits


def _response_row_count(response: httpx.Response) -> int:
    if not _is_v4_success_payload(response):
        return 0
    payload = _parse_json(response.text)
    if not isinstance(payload, Mapping):
        return 0
    data = payload.get("data")
    return len(data) if isinstance(data, list) else 0


def _is_v4_success_payload(response: httpx.Response) -> bool:
    if response.status_code != 200:
        return False
    payload = _parse_json(response.text)
    if not isinstance(payload, dict):
        return False
    if payload.get("error") is not None:
        return False
    meta = payload.get("meta")
    return isinstance(meta, dict) and meta.get("success") is True


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _looks_blocked(text: str) -> bool:
    lowered = text.casefold()
    return "blocked request" in lowered or "attention required" in lowered


def _error_message_text(payload: Any) -> str:
    if not isinstance(payload, Mapping):
        return ""
    error = payload.get("error")
    if isinstance(error, Mapping):
        return str(error.get("message") or "").casefold()
    if isinstance(error, str):
        return error.casefold()
    return ""


def _error_code(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return None
    error = payload.get("error")
    if isinstance(error, Mapping):
        return error.get("code")
    return None


def _is_auth_failure(payload: Any) -> bool:
    code = _error_code(payload)
    if str(code) in {"401", "403"}:
        return True
    return bool(_AUTH_RE.search(_error_message_text(payload)))


def _is_quota_failure(payload: Any) -> bool:
    code = _error_code(payload)
    if str(code) == "402":
        return True
    return bool(_QUOTA_RE.search(_error_message_text(payload)))


def _is_geo_failure(payload: Any) -> bool:
    code = _error_code(payload)
    if str(code) == "448":
        return True
    return "blocked" in _error_message_text(payload) or "region" in _error_message_text(payload)


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
