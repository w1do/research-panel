"""Contracts and data types of external SEO data providers."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, Protocol, runtime_checkable
from urllib.parse import urlparse


def extract_domain(url: str) -> str:
    """Return a lowercase host without the ``www.`` prefix."""
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return host.removeprefix("www.")


class ProviderKind(StrEnum):
    """Classification of provider failures."""

    AUTH = "auth"
    QUOTA = "quota"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    GEO_BLOCKED = "geo_blocked"
    BAD_REQUEST = "bad_request"
    INVALID_RESPONSE = "invalid_response"


CheckCode = Literal[
    "auth_failed",
    "forbidden",
    "geo_blocked",
    "quota_exceeded",
    "unavailable",
    "invalid_response",
    "not_configured",
    "model_not_found",
]


class ProviderError(Exception):
    """Provider request failed in a way the user must know about."""

    def __init__(
        self,
        kind: ProviderKind,
        message: str,
        *,
        provider: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.provider = provider
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class SerpItem:
    """One organic SERP result."""

    position: int
    url: str
    domain: str
    title: str
    description: str


@dataclass(frozen=True, slots=True)
class SerpResult:
    """Organic SERP plus people-also-ask and related searches."""

    organic: list[SerpItem] = field(default_factory=list)
    paa: list[str] = field(default_factory=list)
    related_searches: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DomainKeyword:
    """Keyword ranking for one domain."""

    keyword: str
    position: int | None
    volume: int | None
    volume_source: str | None
    url: str | None
    traffic: float | None
    traffic_source: str | None
    source: str
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    paa: bool | None = None
    ai_overview: bool | None = None


@dataclass(frozen=True, slots=True)
class DemandKeyword:
    """Keyword from a demand source with optional SemRush metrics."""

    keyword: str
    volume: int | None
    source: str
    difficulty: int | None = None
    cpc: float | None = None
    competition: float | None = None
    results: int | None = None
    serp_intent: str | None = None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    position_change: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    traffic: int | None = None
    paa: bool | None = None
    ai_overview: bool | None = None


@dataclass(frozen=True, slots=True)
class CompetitorDomain:
    """A competing domain discovered by a keyword provider."""

    domain: str
    source: str
    common_keywords: int | None = None
    theme: float | None = None
    organic_keywords: int | None = None
    organic_traffic: int | None = None
    visibility: int | None = None
    pages_in_index: int | None = None
    percent: float | None = None
    top_positions: dict[str, int] = field(default_factory=dict)
    competition_density: float | None = None


@dataclass(frozen=True, slots=True)
class PhraseCompetitor:
    """A domain ranking for a phrase in organic search."""

    domain: str
    position: int
    url: str | None
    source: str
    traffic: int | None = None
    serp_features: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class KeywordMetricData:
    keyword: str
    month: str | None = None
    search_volume: int | None = None
    cpc: float | None = None
    keyword_difficulty: int | None = None
    competitive_density: float | None = None
    intents: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)
    serp_features: list[str] = field(default_factory=list)
    paa: bool | None = None
    ai_overview: bool | None = None


@dataclass(frozen=True, slots=True)
class DomainMetricData:
    month: str
    rank: int | None = None
    organic_positions: int | None = None
    organic_traffic: int | None = None
    positions_top3: int | None = None
    positions_top4_10: int | None = None
    positions_top11_20: int | None = None
    new_keywords: int | None = None
    lost_keywords: int | None = None
    branded_traffic: int | None = None


@dataclass(frozen=True, slots=True)
class DomainBacklinksData:
    score: float | None = None
    backlinks_count: int | None = None
    domains_count: int | None = None
    follows: int | None = None
    nofollows: int | None = None
    new_backlinks: int | None = None
    lost_backlinks: int | None = None


@dataclass(frozen=True, slots=True)
class SerpResultData:
    position: int
    domain: str
    url: str | None = None
    traffic: int | None = None
    keyword_serp_features: list[str] = field(default_factory=list)
    serp_feature: str | None = None


@dataclass(frozen=True, slots=True)
class KeywordGapData:
    keyword: str
    gap_type: str
    competitor_position: int | None = None
    own_position: int | None = None
    competitor_url: str | None = None
    own_url: str | None = None
    volume: int | None = None
    keyword_difficulty: int | None = None
    intents: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DomainPageData:
    url: str
    organic_positions: int | None = None
    organic_traffic: int | None = None
    traffic_percent: float | None = None
    intent_breakdown: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class UrlKeywordData:
    keyword: str
    position: int | None = None
    position_previous: int | None = None
    volume: int | None = None
    keyword_difficulty: int | None = None
    intents: list[str] = field(default_factory=list)
    traffic: int | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class PositionChangeData:
    change: str
    keyword: str | None = None
    url: str | None = None
    position: int | None = None
    position_previous: int | None = None


@dataclass(frozen=True, slots=True)
class DashboardItem:
    """Domain position in the Keys.so keyword dashboard."""

    domain: str
    position: int | None
    url: str | None


@dataclass(frozen=True, slots=True)
class KeywordDashboard:
    """Keys.so keyword dashboard payload."""

    keyword: str
    volume: int | None
    top: list[DashboardItem] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PageMeta:
    """Meta tags of a page; ``error`` is set instead of raising."""

    url: str
    title: str | None = None
    description: str | None = None
    h1: str | None = None
    canonical: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of a service connection check."""

    status: Literal["ok", "warning", "error"]
    message: str
    code: CheckCode | None = None


def code_for_provider_error(kind: ProviderKind) -> CheckCode:
    """Map a provider failure kind to a public check code."""
    mapping: dict[ProviderKind, CheckCode] = {
        ProviderKind.AUTH: "auth_failed",
        ProviderKind.QUOTA: "quota_exceeded",
        ProviderKind.RATE_LIMIT: "unavailable",
        ProviderKind.TIMEOUT: "unavailable",
        ProviderKind.UNAVAILABLE: "unavailable",
        ProviderKind.GEO_BLOCKED: "geo_blocked",
        ProviderKind.BAD_REQUEST: "invalid_response",
        ProviderKind.INVALID_RESPONSE: "invalid_response",
    }
    return mapping[kind]


@runtime_checkable
class SerpProviderProtocol(Protocol):
    """Search engine provider."""

    name: str

    async def search(
        self,
        query: str,
        *,
        engine: Any,
        region: Any,
        device: Any,
    ) -> SerpResult: ...

    async def autocomplete(self, query: str, *, region: Any, language: str) -> list[str]: ...

    async def check_connection(self) -> CheckResult: ...


@runtime_checkable
class KeysProviderProtocol(Protocol):
    """Keys.so provider."""

    name: str

    async def organic_keywords(self, domain: str, *, base: str, limit: int) -> list[DomainKeyword]: ...

    async def keyword_dashboard(self, keyword: str, *, base: str) -> KeywordDashboard: ...

    async def similar_keys(self, keyword: str, *, base: str, limit: int) -> list[DemandKeyword]: ...

    async def competitor_domains(
        self,
        domain: str,
        *,
        base: str,
        top: int = 10,
        limit: int = 50,
    ) -> list[CompetitorDomain]: ...

    async def check_connection(self) -> CheckResult: ...


@runtime_checkable
class SemrushProviderProtocol(Protocol):
    """SemRush provider."""

    name: str

    async def domain_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DomainKeyword]: ...

    async def phrase_fullsearch(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]: ...

    async def phrase_related(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]: ...

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]: ...

    async def domain_organic_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 50,
        device: str = "desktop",
    ) -> list[CompetitorDomain]: ...

    async def phrase_organic(
        self,
        phrase: str,
        *,
        database: str,
        limit: int = 100,
        device: str = "desktop",
    ) -> list[PhraseCompetitor]: ...

    async def keyword_metrics(
        self,
        keywords: list[str],
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[KeywordMetricData]: ...

    async def domain_summary(
        self,
        domain: str,
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> DomainMetricData | None: ...

    async def domain_trend(
        self,
        domain: str,
        *,
        database: str,
        date_from: str,
        date_to: str,
        device: str = "desktop",
    ) -> list[DomainMetricData]: ...

    async def domain_backlinks(self, domain: str) -> DomainBacklinksData: ...

    async def serp_results(
        self,
        keyword: str,
        *,
        database: str,
        limit: int,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[SerpResultData]: ...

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
    ) -> list[KeywordGapData]: ...

    async def domain_pages(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 100,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[DomainPageData]: ...

    async def url_keywords(
        self,
        url: str,
        *,
        database: str,
        limit: int = 100,
        offset: int = 0,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[UrlKeywordData]: ...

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
    ) -> list[PositionChangeData]: ...

    async def check_connection(self) -> CheckResult: ...


class CreditMeter(Protocol):
    """Accounts for one provider request.

    Implementations must not hold the caller's database transaction and should
    open a short-lived session of their own.
    """

    async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None: ...

    async def charge(self, provider: str, operation: str, *, credits: float) -> None: ...


class PageFetcherProtocol(Protocol):
    """Competitor page fetcher."""

    async def fetch_many(self, urls: Iterable[str]) -> dict[str, PageMeta]: ...


@runtime_checkable
class LlmClientProtocol(Protocol):
    """OpenAI-compatible LLM client."""

    name: str

    async def complete(self, prompt: str, *, model: str) -> dict[str, Any]: ...

    async def check_connection(self) -> CheckResult: ...
