"""SemRush adapter: CSV reports for domain and phrase analytics."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from collections.abc import Mapping
from typing import Any

import httpx

from research_panel.core.logging import get_logger
from research_panel.modules.manifest import DEFAULT_SEMRUSH_BASE_URL, normalize_semrush_api_version
from research_panel.providers.base import (
    CheckResult,
    CompetitorDomain,
    CreditMeter,
    DemandKeyword,
    DomainBacklinksData,
    DomainKeyword,
    DomainMetricData,
    DomainPageData,
    KeywordGapData,
    KeywordMetricData,
    PhraseCompetitor,
    PositionChangeData,
    ProviderError,
    ProviderKind,
    SerpResultData,
    UrlKeywordData,
    code_for_provider_error,
    extract_domain,
)
from research_panel.providers.cache import Cache
from research_panel.providers.http import (
    HttpTransport,
    Sleep,
    create_http_client,
)
from research_panel.providers.semrush_v4 import SemRushV4Client

logger = get_logger(__name__)

NAME = "semrush"
TIMEOUT = 30.0
GEO_BLOCKED_MESSAGE = "SemRush блокирует запросы с IP РФ — укажите proxy_url в настройках SemRush"
RETRY_STATUSES = frozenset({429, 500, 501, 502, 503, 504, 505})
MAX_DEMAND_LIMIT = 500
DEMAND_EXPORT_COLUMNS = "Ph,Nq,Cp,Kd,Co,Nr,In"
DEMAND_SORT = "nq_desc"
_EMPTY_STATUSES: frozenset[int] = frozenset()
_AUTH_ERRORS = frozenset({120, 121, 122})
_QUOTA_ERRORS = frozenset({130, 131, 132, 133, 134})
_KNOWN_COLUMNS = frozenset(
    {
        "Ph",
        "Po",
        "Nq",
        "Cp",
        "Ur",
        "Tr",
        "Tc",
        "Co",
        "Nr",
        "Td",
        "Kd",
        "In",
        "Sf",
        "Dn",
        "Cr",
        "Np",
        "Or",
        "Ot",
    }
)


class SemRushProvider:
    """SemRush API client."""

    name = NAME

    def __init__(
        self,
        api_key: str = "",
        *,
        api_key_v4: str | None = None,
        api_version: str = "auto",
        rates: Mapping[str, float] | None = None,
        base_url: str = DEFAULT_SEMRUSH_BASE_URL,
        check_url: str = "https://www.semrush.com/users/countapiunits.html",
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
        cache: Cache | None = None,
        cache_ttl: int = 0,
        use_cache: bool = True,
        sleep: Sleep = asyncio.sleep,
        limiter: Any = None,
        meter: CreditMeter | None = None,
        project_id: int | None = None,
    ) -> None:
        self._api_key = api_key
        self._api_key_v4 = api_key_v4
        self._api_version = normalize_semrush_api_version(api_version)
        self._mode = self._select_mode()
        self._base_url = base_url.rstrip("/")
        self._check_url = check_url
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
        self._v4 = (
            SemRushV4Client(
                api_key_v4,
                base_url=base_url,
                proxy_url=proxy_url,
                client=self._client,
                cache=cache,
                cache_ttl=cache_ttl,
                use_cache=use_cache,
                sleep=sleep,
                limiter=limiter,
                meter=meter,
                project_id=project_id,
                rates=rates,
            )
            if api_key_v4
            else None
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def domain_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DomainKeyword]:
        """Return organic keywords of a domain."""
        if self._uses_v4:
            return await self._v4_client().domain_organic(
                domain,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        return await self._v3_domain_organic(domain, database=database, limit=limit)

    async def _v3_domain_organic(self, domain: str, *, database: str, limit: int) -> list[DomainKeyword]:
        text = await self._get(
            self._params(
                type_="domain_organic",
                database=database,
                extra={"domain": domain, "export_columns": "Ph,Po,Nq,Ur,Tr,Cp", "display_limit": limit},
            )
        )
        rows = _parse_csv(text)
        keywords: list[DomainKeyword] = []
        for row in rows:
            phrase = (row.get("Ph") or "").strip()
            if not phrase:
                continue
            keywords.append(
                DomainKeyword(
                    keyword=phrase,
                    position=_as_int(row.get("Po")),
                    volume=_as_int(row.get("Nq")),
                    volume_source="google",
                    url=_as_str(row.get("Ur")),
                    traffic=_as_float(row.get("Tr")),
                    traffic_source=NAME,
                    source=NAME,
                )
            )
        return keywords

    async def phrase_related(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        """Return related keywords for a phrase."""
        if self._uses_v4:
            return await self._v4_client().phrase_related(
                phrase,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        return await self._demand(
            "phrase_related",
            phrase,
            database=database,
            limit=limit,
        )

    async def phrase_fullsearch(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        """Return broad-match keywords for a phrase, most popular first."""
        if self._uses_v4:
            return await self._v4_client().phrase_fullsearch(
                phrase,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        return await self._demand(
            "phrase_fullsearch",
            phrase,
            database=database,
            limit=limit,
            sort=DEMAND_SORT,
        )

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        """Return question keywords containing a phrase."""
        if self._uses_v4:
            return await self._v4_client().phrase_questions(
                phrase,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        return await self._demand(
            "phrase_questions",
            phrase,
            database=database,
            limit=limit,
        )

    async def phrase_this(
        self,
        phrase: str,
        *,
        database: str,
        device: str = "desktop",
    ) -> DemandKeyword | None:
        """Return volume information for a single phrase."""
        if self._uses_v4:
            return await self._v4_client().phrase_this(
                phrase,
                database=database,
                device=device,
            )
        self._require_v3()
        text = await self._get(
            self._params(
                type_="phrase_this",
                database=database,
                extra={"phrase": phrase, "export_columns": DEMAND_EXPORT_COLUMNS, "display_limit": 1},
            )
        )
        rows = _parse_csv(text)
        if not rows:
            logger.info(
                "semrush: phrase_this returned no keyword for %r (nothing_found=%s)",
                phrase,
                _is_nothing_found(text),
            )
            return None
        return _demand_keyword(rows[0], fallback=phrase)

    async def domain_organic_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 50,
        device: str = "desktop",
    ) -> list[CompetitorDomain]:
        """Return domains competing with a domain in organic search."""
        if self._uses_v4:
            return await self._v4_client().domain_organic_organic(
                domain,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        text = await self._get(
            self._params(
                type_="domain_organic_organic",
                database=database,
                extra={
                    "domain": domain,
                    "export_columns": "Dn,Cr,Np,Or,Ot",
                    "display_limit": max(1, min(limit, MAX_DEMAND_LIMIT)),
                },
            )
        )
        competitors: list[CompetitorDomain] = []
        for row in _parse_csv(text):
            name = (row.get("Dn") or "").strip().lower().removeprefix("www.")
            if not name:
                continue
            competitors.append(
                CompetitorDomain(
                    domain=name,
                    source=NAME,
                    common_keywords=_as_int(row.get("Np")),
                    organic_keywords=_as_int(row.get("Or")),
                    organic_traffic=_as_int(row.get("Ot")),
                )
            )
        if not competitors:
            logger.info(
                "semrush: domain_organic_organic returned no rows for %r (nothing_found=%s)",
                domain,
                _is_nothing_found(text),
            )
        return competitors

    async def phrase_organic(
        self,
        phrase: str,
        *,
        database: str,
        limit: int = 100,
        device: str = "desktop",
    ) -> list[PhraseCompetitor]:
        """Return domains ranking organically for a phrase."""
        if self._uses_v4:
            return await self._v4_client().phrase_organic(
                phrase,
                database=database,
                limit=limit,
                device=device,
            )
        self._require_v3()
        text = await self._get(
            self._params(
                type_="phrase_organic",
                database=database,
                extra={
                    "phrase": phrase,
                    "export_columns": "Po,Ur,Dn",
                    "display_limit": _clamp_limit(limit),
                },
            )
        )
        competitors: list[PhraseCompetitor] = []
        for row in _parse_csv(text):
            url = _as_str(row.get("Ur"))
            domain = (row.get("Dn") or "").strip().lower().removeprefix("www.")
            if not domain and url:
                domain = extract_domain(url)
            position = _as_int(row.get("Po"))
            if not domain or domain == "www" or position is None or position <= 0:
                continue
            competitors.append(
                PhraseCompetitor(
                    domain=domain,
                    position=position,
                    url=url,
                    source=NAME,
                )
            )
        if not competitors:
            logger.info(
                "semrush: phrase_organic returned no rows for %r (nothing_found=%s)",
                phrase,
                _is_nothing_found(text),
            )
        return competitors

    async def keyword_metrics(
        self,
        keywords: list[str],
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[KeywordMetricData]:
        return await self._require_v4_client().keyword_metrics(
            keywords,
            database=database,
            month=month,
            device=device,
        )

    async def domain_summary(
        self,
        domain: str,
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> DomainMetricData | None:
        return await self._require_v4_client().domain_summary(
            domain,
            database=database,
            month=month,
            device=device,
        )

    async def domain_trend(
        self,
        domain: str,
        *,
        database: str,
        date_from: str,
        date_to: str,
        device: str = "desktop",
    ) -> list[DomainMetricData]:
        return await self._require_v4_client().domain_trend(
            domain,
            database=database,
            date_from=date_from,
            date_to=date_to,
            device=device,
        )

    async def domain_backlinks(self, domain: str) -> DomainBacklinksData:
        return await self._require_v4_client().domain_backlinks(domain)

    async def serp_results(
        self,
        keyword: str,
        *,
        database: str,
        limit: int,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[SerpResultData]:
        return await self._require_v4_client().serp_results(
            keyword,
            database=database,
            limit=limit,
            month=month,
            device=device,
        )

    async def keyword_gap(
        self,
        competitor: str,
        own_domain: str,
        *,
        database: str,
        gap_type: str = "missing",
        limit: int = 50,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[KeywordGapData]:
        return await self._require_v4_client().keyword_gap(
            competitor,
            own_domain,
            database=database,
            gap_type=gap_type,
            limit=limit,
            offset=offset,
            month=month,
            device=device,
        )

    async def domain_pages(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 100,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[DomainPageData]:
        return await self._require_v4_client().domain_pages(
            domain,
            database=database,
            limit=limit,
            offset=offset,
            month=month,
            device=device,
        )

    async def url_keywords(
        self,
        url: str,
        *,
        database: str,
        limit: int = 100,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[UrlKeywordData]:
        return await self._require_v4_client().url_keywords(
            url,
            database=database,
            limit=limit,
            offset=offset,
            month=month,
            device=device,
        )

    async def position_changes(
        self,
        kind: str,
        domain: str,
        *,
        database: str,
        change: str | None = None,
        limit: int = 100,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[PositionChangeData]:
        return await self._require_v4_client().position_changes(
            kind,
            domain,
            database=database,
            change=change,
            limit=limit,
            offset=offset,
            month=month,
            device=device,
        )

    async def check_connection(self) -> CheckResult:
        """Check the API key and report the remaining API units."""
        if self._mode == "v4":
            return await self._v4_client().check_connection()
        if self._mode is None:
            return CheckResult(status="warning", message="Ключ не задан", code="not_configured")
        return await self._v3_check_connection()

    async def _v3_check_connection(self) -> CheckResult:
        try:
            response = await self._transport.get(
                self._check_url,
                params={"key": self._api_key},
                request_timeout=TIMEOUT,
                retry_statuses=frozenset(),
                empty_statuses=_EMPTY_STATUSES,
                use_cache=False,
            )
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        text = response.text.strip()
        if response.status_code == 448 or _looks_blocked(text):
            return CheckResult(status="error", message=GEO_BLOCKED_MESSAGE, code="geo_blocked")
        error_code = _error_code(text) if text.upper().startswith("ERROR") else None
        if error_code in _AUTH_ERRORS:
            return CheckResult(status="error", message="Неверный ключ SemRush", code="auth_failed")
        if error_code in _QUOTA_ERRORS:
            return CheckResult(
                status="error",
                message="Закончились лимиты SemRush",
                code="quota_exceeded",
            )
        if _has_invalid_key_json(text):
            return CheckResult(status="error", message="Неверный ключ SemRush", code="auth_failed")
        if response.status_code in {401, 403}:
            return CheckResult(status="error", message="Неверный ключ SemRush", code="auth_failed")
        if response.status_code == 402:
            return CheckResult(
                status="error",
                message="Закончились лимиты SemRush",
                code="quota_exceeded",
            )
        if response.status_code == 429:
            return CheckResult(
                status="error",
                message="SemRush ограничил частоту запросов",
                code="unavailable",
            )
        if response.status_code != 200:
            return CheckResult(
                status="error",
                message=f"SemRush недоступен (HTTP {response.status_code})",
                code="unavailable",
            )
        if error_code is not None:
            return CheckResult(
                status="error",
                message="SemRush вернул ошибку проверки ключа",
                code="invalid_response",
            )
        try:
            units = int(float(text))
        except ValueError:
            return CheckResult(
                status="error",
                message="SemRush вернул некорректный ответ",
                code="invalid_response",
            )
        return CheckResult(status="ok", message=f"Доступно API units: {units}")

    @property
    def _uses_v4(self) -> bool:
        return self._mode == "v4"

    def _select_mode(self) -> str | None:
        if self._api_version == "v4":
            return "v4" if self._api_key_v4 else None
        if self._api_version == "v3":
            return "v3" if self._api_key else None
        if self._api_key_v4:
            return "v4"
        return "v3" if self._api_key else None

    def _v4_client(self) -> SemRushV4Client:
        if self._v4 is None:
            raise ProviderError(
                ProviderKind.AUTH,
                "Не задан ключ SemRush v4",
                provider=NAME,
            )
        return self._v4

    def _require_v4_client(self) -> SemRushV4Client:
        if not self._uses_v4:
            raise ProviderError(
                ProviderKind.AUTH,
                "Ключ SemRush v4 не настроен",
                provider=NAME,
            )
        return self._v4_client()

    def _require_v3(self) -> None:
        if self._mode != "v3":
            raise ProviderError(
                ProviderKind.AUTH if self._mode is None else ProviderKind.INVALID_RESPONSE,
                "Не задан ключ SemRush v3" if self._mode is None else "Ключ SemRush v4 не настроен",
                provider=NAME,
            )

    async def _demand(
        self,
        type_: str,
        phrase: str,
        *,
        database: str,
        limit: int,
        sort: str | None = None,
    ) -> list[DemandKeyword]:
        text = await self._get(
            self._params(
                type_=type_,
                database=database,
                extra={
                    "phrase": phrase,
                    "export_columns": DEMAND_EXPORT_COLUMNS,
                    "display_limit": _clamp_limit(limit),
                    **({"display_sort": sort} if sort is not None else {}),
                },
            )
        )
        keywords: list[DemandKeyword] = []
        for row in _parse_csv(text):
            keyword = (row.get("Ph") or "").strip()
            if not keyword:
                continue
            keywords.append(_demand_keyword(row))
        if not keywords:
            logger.info(
                "semrush: %s returned no rows for %r (nothing_found=%s)",
                type_,
                phrase,
                _is_nothing_found(text),
            )
        return keywords

    def _params(self, *, type_: str, database: str, extra: dict[str, Any]) -> dict[str, Any]:
        return {"type": type_, "key": self._api_key, "database": database, **extra}

    async def _get(self, params: dict[str, Any]) -> str:
        response = await self._transport.get(
            self._base_url,
            params=params,
            request_timeout=TIMEOUT,
            retry_statuses=RETRY_STATUSES,
            cache_validator=_is_report_text,
        )
        self._raise_for_text(response)
        return response.text

    def _raise_for_text(self, response: httpx.Response) -> None:
        text = response.text.strip()
        if response.status_code == 448 or _looks_blocked(text):
            raise ProviderError(
                ProviderKind.GEO_BLOCKED,
                GEO_BLOCKED_MESSAGE,
                provider=NAME,
                status_code=response.status_code,
            )
        error_code = _error_code(text) if text.upper().startswith("ERROR") else None
        if _is_nothing_found(text):
            return
        if error_code in _AUTH_ERRORS:
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SemRush",
                provider=NAME,
                status_code=response.status_code,
            )
        if error_code in _QUOTA_ERRORS:
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились лимиты SemRush",
                provider=NAME,
                status_code=response.status_code,
            )
        if error_code is not None:
            raise ProviderError(
                ProviderKind.BAD_REQUEST,
                f"SemRush вернул ошибку (код {error_code})",
                provider=NAME,
                status_code=response.status_code,
            )
        if _has_invalid_key_json(text):
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SemRush",
                provider=NAME,
                status_code=response.status_code,
            )
        if response.status_code in {401, 403}:
            raise ProviderError(
                ProviderKind.AUTH,
                "Неверный ключ SemRush",
                provider=NAME,
                status_code=response.status_code,
            )
        if response.status_code == 402:
            raise ProviderError(
                ProviderKind.QUOTA,
                "Закончились лимиты SemRush",
                provider=NAME,
                status_code=response.status_code,
            )
        if response.status_code == 429:
            raise ProviderError(
                ProviderKind.RATE_LIMIT,
                "SemRush ограничил частоту запросов, попробуйте позже",
                provider=NAME,
                status_code=response.status_code,
            )
        if response.status_code >= 500:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"SemRush недоступен (HTTP {response.status_code})",
                provider=NAME,
                status_code=response.status_code,
            )
        if response.status_code != 200:
            raise ProviderError(
                ProviderKind.UNAVAILABLE,
                f"SemRush вернул неожиданный статус {response.status_code}",
                provider=NAME,
                status_code=response.status_code,
            )
        if not text:
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул пустой ответ",
                provider=NAME,
                status_code=response.status_code,
            )
        if not _looks_like_report(text):
            raise ProviderError(
                ProviderKind.INVALID_RESPONSE,
                "SemRush вернул неожиданный формат отчёта",
                provider=NAME,
                status_code=response.status_code,
            )


def _has_invalid_key_json(text: str) -> bool:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    errors = data.get("errors")
    if not isinstance(errors, list):
        return False
    for item in errors:
        if not isinstance(item, dict):
            continue
        if str(item.get("field", "")).casefold() == "key":
            return True
        if "invalid api key" in str(item.get("message", "")).casefold():
            return True
    return False


def _looks_blocked(text: str) -> bool:
    lowered = text.casefold()
    return "blocked request" in lowered or "attention required" in lowered


def _error_code(text: str) -> int | None:
    try:
        return int(text.split()[1])
    except (IndexError, ValueError):
        return None


def _is_nothing_found(text: str) -> bool:
    return "NOTHING FOUND" in text.upper()


_COLUMN_ALIASES: dict[str, str] = {
    "keyword": "Ph",
    "position": "Po",
    "search volume": "Nq",
    "cpc": "Cp",
    "url": "Ur",
    "traffic (%)": "Tr",
    "traffic": "Tr",
    "traffic cost (%)": "Tc",
    "competition": "Co",
    "number of results": "Nr",
    "trends": "Td",
    "keyword difficulty": "Kd",
    "keyword difficulty index": "Kd",
    "intent": "In",
    "serp features": "Sf",
    "domain": "Dn",
    "competition level": "Cr",
    "competitor relevance": "Cr",
    "common keywords": "Np",
    "organic keywords": "Or",
    "organic traffic": "Ot",
}


def _column_code(header: str) -> str:
    normalized = " ".join(header.replace("\ufeff", "").strip().casefold().split())
    return _COLUMN_ALIASES.get(normalized, header.strip())


def _looks_like_report(text: str) -> bool:
    header = text.lstrip("\ufeff").splitlines()[0]
    return any(_column_code(name) in _KNOWN_COLUMNS for name in header.split(";"))


def _parse_csv(text: str) -> list[dict[str, str]]:
    """Parse a SemRush ``;``-separated report into rows keyed by column codes."""
    body = text.lstrip("\ufeff").strip()
    if not body or body.upper().startswith("ERROR"):
        return []
    reader = csv.DictReader(io.StringIO(body), delimiter=";")
    rows: list[dict[str, str]] = []
    for raw in reader:
        row: dict[str, str] = {}
        for header, value in raw.items():
            if header is None:
                continue
            row.setdefault(_column_code(header), (value or "").strip())
        rows.append(row)
    return rows


def _demand_keyword(row: Mapping[str, str], *, fallback: str = "") -> DemandKeyword:
    return DemandKeyword(
        keyword=(row.get("Ph") or fallback).strip(),
        volume=_as_int(row.get("Nq")),
        source=NAME,
        difficulty=_as_int(row.get("Kd")),
        cpc=_as_float(row.get("Cp")),
        competition=_as_float(row.get("Co")),
        results=_as_int(row.get("Nr")),
        serp_intent=_as_str(row.get("In")),
    )


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, MAX_DEMAND_LIMIT))


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None:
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


def _is_report_text(response: httpx.Response) -> bool:
    text = response.text.strip()
    if not text:
        return False
    if text.upper().startswith("ERROR"):
        return False
    return not _looks_blocked(text)
