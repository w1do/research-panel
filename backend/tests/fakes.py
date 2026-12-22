"""Fake providers and dispatchers for service and API tests."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from research_panel.core.exceptions import DomainError
from research_panel.providers.base import (
    CheckResult,
    CompetitorDomain,
    DemandKeyword,
    DomainBacklinksData,
    DomainKeyword,
    DomainMetricData,
    DomainPageData,
    KeywordDashboard,
    KeywordGapData,
    KeywordMetricData,
    PageMeta,
    PhraseCompetitor,
    PositionChangeData,
    ProviderError,
    SerpResult,
    SerpResultData,
    UrlKeywordData,
)
from research_panel.providers.registry import ProviderSet


class RecordingDispatcher:
    """Collects dispatched run identifiers instead of executing work."""

    def __init__(self) -> None:
        self.runs: list[int] = []
        self.recommendations: list[int] = []
        self.briefs: list[int] = []
        self.discoveries: list[int] = []

    async def dispatch_run(self, run_id: int) -> None:
        self.runs.append(run_id)

    async def dispatch_recommendation(self, run_id: int) -> None:
        self.recommendations.append(run_id)

    async def dispatch_brief(self, brief_id: int) -> None:
        self.briefs.append(brief_id)

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None:
        self.discoveries.append(discovery_id)


@dataclass
class FakeSerp:
    result: SerpResult = field(default_factory=SerpResult)
    suggestions: list[str] = field(default_factory=list)
    error: ProviderError | None = None
    name: str = "serpapi"
    calls: int = 0
    queries: list[str] = field(default_factory=list)

    async def search(self, query: str, *, engine: Any, region: Any, device: Any) -> SerpResult:
        self.calls += 1
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return self.result

    async def autocomplete(self, query: str, *, region: Any, language: str) -> list[str]:
        if self.error is not None:
            raise self.error
        return self.suggestions

    async def check_connection(self) -> CheckResult:
        return CheckResult(status="ok", message="ok")


@dataclass
class FakeKeys:
    organic: dict[str, list[DomainKeyword]] = field(default_factory=dict)
    dashboard: KeywordDashboard | None = None
    similar: list[DemandKeyword] = field(default_factory=list)
    error: ProviderError | None = None
    domain_errors: dict[str, ProviderError] = field(default_factory=dict)
    competitors: list[CompetitorDomain] = field(default_factory=list)
    name: str = "keysso"
    calls: int = 0

    async def organic_keywords(self, domain: str, *, base: str, limit: int) -> list[DomainKeyword]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        if domain in self.domain_errors:
            raise self.domain_errors[domain]
        return self.organic.get(domain, [])

    async def keyword_dashboard(self, keyword: str, *, base: str) -> KeywordDashboard:
        if self.error is not None:
            raise self.error
        if self.dashboard is None:
            return KeywordDashboard(keyword=keyword, volume=None)
        return self.dashboard

    async def similar_keys(self, keyword: str, *, base: str, limit: int) -> list[DemandKeyword]:
        if self.error is not None:
            raise self.error
        return self.similar

    async def competitor_domains(
        self,
        domain: str,
        *,
        base: str,
        top: int = 10,
        limit: int = 50,
    ) -> list[CompetitorDomain]:
        if self.error is not None:
            raise self.error
        return self.competitors

    async def check_connection(self) -> CheckResult:
        return CheckResult(status="ok", message="ok")


@dataclass
class FakeSemrush:
    domain: dict[str, list[DomainKeyword]] = field(default_factory=dict)
    related: list[DemandKeyword] = field(default_factory=list)
    questions: list[DemandKeyword] = field(default_factory=list)
    fullsearch: list[DemandKeyword] = field(default_factory=list)
    competitors: list[CompetitorDomain] = field(default_factory=list)
    phrase_results: dict[str, list[PhraseCompetitor]] = field(default_factory=dict)
    error: ProviderError | DomainError | None = None
    domain_error: ProviderError | DomainError | None = None
    name: str = "semrush"
    calls: int = 0
    databases: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    limits: list[int] = field(default_factory=list)
    devices: list[str] = field(default_factory=list)
    domain_calls: list[str] = field(default_factory=list)
    phrase_calls: list[str] = field(default_factory=list)
    metrics: dict[str, KeywordMetricData] = field(default_factory=dict)
    metric_calls: list[list[str]] = field(default_factory=list)
    summary_data: DomainMetricData | None = None
    trend_rows: list[DomainMetricData] = field(default_factory=list)
    backlinks_data: DomainBacklinksData = field(default_factory=DomainBacklinksData)
    serp_rows: list[SerpResultData] = field(default_factory=list)
    gap_rows: list[KeywordGapData] = field(default_factory=list)
    page_rows: list[DomainPageData] = field(default_factory=list)
    url_keyword_rows: list[UrlKeywordData] = field(default_factory=list)
    change_rows: list[PositionChangeData] = field(default_factory=list)
    summary_calls: list[tuple[str, str | None]] = field(default_factory=list)
    trend_calls: list[tuple[str, str, str]] = field(default_factory=list)
    backlinks_calls: list[str] = field(default_factory=list)
    serp_calls: list[tuple[str, int]] = field(default_factory=list)
    gap_calls: list[tuple[str, str, str, int, int]] = field(default_factory=list)
    page_calls: list[tuple[str, int, int]] = field(default_factory=list)
    url_keyword_calls: list[tuple[str, int, int]] = field(default_factory=list)
    change_calls: list[tuple[str, str, str | None, int, int]] = field(default_factory=list)
    insights_error: ProviderError | Exception | None = None

    async def domain_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DomainKeyword]:
        self.calls += 1
        self.domain_calls.append(domain)
        self.databases.append(database)
        self.devices.append(device)
        if self.domain_error is not None:
            raise self.domain_error
        if self.error is not None:
            raise self.error
        return self.domain.get(domain, [])

    async def phrase_fullsearch(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        self.databases.append(database)
        self.phrases.append(phrase)
        self.limits.append(limit)
        self.devices.append(device)
        if self.error is not None:
            raise self.error
        return self.fullsearch

    async def phrase_related(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        self.databases.append(database)
        self.limits.append(limit)
        self.devices.append(device)
        if self.error is not None:
            raise self.error
        return self.related

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        self.databases.append(database)
        self.limits.append(limit)
        self.devices.append(device)
        if self.error is not None:
            raise self.error
        return self.questions

    async def domain_organic_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 50,
        device: str = "desktop",
    ) -> list[CompetitorDomain]:
        self.databases.append(database)
        self.limits.append(limit)
        self.devices.append(device)
        if self.error is not None:
            raise self.error
        return self.competitors

    async def phrase_organic(
        self,
        phrase: str,
        *,
        database: str,
        limit: int = 100,
        device: str = "desktop",
    ) -> list[PhraseCompetitor]:
        self.phrase_calls.append(phrase)
        self.databases.append(database)
        self.limits.append(limit)
        self.devices.append(device)
        if self.error is not None:
            raise self.error
        return self.phrase_results.get(phrase, [])

    async def keyword_metrics(
        self,
        keywords: list[str],
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[KeywordMetricData]:
        self.metric_calls.append(list(keywords))
        if self.insights_error is not None:
            raise self.insights_error
        return [self.metrics[item] for item in keywords if item in self.metrics]

    async def domain_summary(
        self,
        domain: str,
        *,
        database: str,
        month: str | None = None,
        device: str = "desktop",
    ) -> DomainMetricData | None:
        self.summary_calls.append((domain, month))
        if self.insights_error is not None:
            raise self.insights_error
        if self.summary_data is None:
            return None
        return DomainMetricData(
            month=self.summary_data.month or month or "",
            rank=self.summary_data.rank,
            organic_positions=self.summary_data.organic_positions,
            organic_traffic=self.summary_data.organic_traffic,
            positions_top3=self.summary_data.positions_top3,
            positions_top4_10=self.summary_data.positions_top4_10,
            positions_top11_20=self.summary_data.positions_top11_20,
            new_keywords=self.summary_data.new_keywords,
            lost_keywords=self.summary_data.lost_keywords,
            branded_traffic=self.summary_data.branded_traffic,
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
        self.trend_calls.append((domain, date_from, date_to))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.trend_rows)

    async def domain_backlinks(self, domain: str) -> DomainBacklinksData:
        self.backlinks_calls.append(domain)
        if self.insights_error is not None:
            raise self.insights_error
        return self.backlinks_data

    async def serp_results(
        self,
        keyword: str,
        *,
        database: str,
        limit: int,
        month: str | None = None,
        device: str = "desktop",
    ) -> list[SerpResultData]:
        self.serp_calls.append((keyword, limit))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.serp_rows[:limit])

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
        self.gap_calls.append((competitor, own_domain, gap_type, limit, offset))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.gap_rows[offset : offset + limit])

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
        self.page_calls.append((domain, limit, offset))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.page_rows[offset : offset + limit])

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
        self.url_keyword_calls.append((url, limit, offset))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.url_keyword_rows[offset : offset + limit])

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
        self.change_calls.append((kind, domain, change, limit, offset))
        if self.insights_error is not None:
            raise self.insights_error
        return list(self.change_rows[offset : offset + limit])

    async def check_connection(self) -> CheckResult:
        return CheckResult(status="ok", message="ok")


@dataclass
class FakePages:
    metas: dict[str, PageMeta] = field(default_factory=dict)

    async def fetch_many(self, urls: Iterable[str]) -> dict[str, PageMeta]:
        return {url: self.metas.get(url, PageMeta(url=url, error="not found")) for url in urls}


@dataclass
class FakeLlm:
    payload: dict[str, Any] | None = None
    error: ProviderError | None = None
    name: str = "llm"
    models: list[str] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)
    payloads: list[dict[str, Any]] = field(default_factory=list)

    async def complete(self, prompt: str, *, model: str) -> dict[str, Any]:
        self.models.append(model)
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        if self.payloads:
            return self.payloads.pop(0)
        return self.payload or {}

    async def check_connection(self) -> CheckResult:
        return CheckResult(status="ok", message="ok")


@dataclass
class FakeCheckProvider:
    """Provider double for settings connection checks."""

    result: CheckResult = field(default_factory=lambda: CheckResult(status="ok", message="ok"))
    error: ProviderError | None = None
    delay: float = 0.0
    models: list[dict[str, str]] = field(default_factory=list)
    closed: bool = False

    async def check_connection(self) -> CheckResult:
        if self.delay:
            import asyncio

            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.result

    async def list_models(self) -> list[dict[str, str]]:
        if self.error is not None:
            raise self.error
        return self.models

    async def aclose(self) -> None:
        self.closed = True


class FakeFactory:
    """Provider factory returning preconfigured fakes."""

    def __init__(self, provider_set: ProviderSet | ScenarioProviders) -> None:
        self.provider_set = (
            provider_set.as_provider_set() if isinstance(provider_set, ScenarioProviders) else provider_set
        )
        self.use_cache_flags: list[bool] = []

    async def build(self, *, use_cache: bool = True, project_id: int | None = None) -> ProviderSet:
        self.use_cache_flags.append(use_cache)
        return self.provider_set


@dataclass(slots=True)
class ScenarioProviders:
    """Fake providers with their concrete types, as used by scenario tests.

    ``ProviderSet`` stores protocol types, which hides the recording attributes
    of the fakes; scenario tests need those attributes to assert calls.
    """

    serpapi: FakeSerp
    keysso: FakeKeys
    semrush: FakeSemrush
    pages: FakePages
    llm: FakeLlm | None = None

    def as_provider_set(self) -> ProviderSet:
        """Build the protocol-typed set consumed by the research service."""
        return ProviderSet(
            serpapi=self.serpapi,
            keysso=self.keysso,
            semrush=self.semrush,
            pages=self.pages,
            llm=self.llm,
        )
