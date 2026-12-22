"""Dispatcher fake used by the MCP tests instead of backend test helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from research_panel.providers.base import (
    CheckResult,
    DomainBacklinksData,
    DomainMetricData,
    DomainPageData,
    KeywordGapData,
    KeywordMetricData,
    PositionChangeData,
    ProviderError,
    SerpResultData,
    UrlKeywordData,
)


class FakeDispatcher:
    """Records queued work without executing it."""

    def __init__(self) -> None:
        self.dispatched_runs: list[int] = []
        self.dispatched_recommendations: list[int] = []
        self.dispatched_briefs: list[int] = []
        self.dispatched_discoveries: list[int] = []
        self.brief_hook: Callable[[int], Awaitable[None]] | None = None
        self.discovery_hook: Callable[[int], Awaitable[None]] | None = None

    def reset(self) -> None:
        """Forget everything recorded by the previous test."""
        self.dispatched_runs.clear()
        self.dispatched_recommendations.clear()
        self.dispatched_briefs.clear()
        self.dispatched_discoveries.clear()
        self.brief_hook = None
        self.discovery_hook = None

    async def dispatch_run(self, run_id: int) -> None:
        self.dispatched_runs.append(run_id)

    async def dispatch_recommendation(self, run_id: int) -> None:
        self.dispatched_recommendations.append(run_id)

    async def dispatch_brief(self, brief_id: int) -> None:
        self.dispatched_briefs.append(brief_id)
        if self.brief_hook is not None:
            await self.brief_hook(brief_id)

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None:
        self.dispatched_discoveries.append(discovery_id)
        if self.discovery_hook is not None:
            await self.discovery_hook(discovery_id)


@dataclass
class FakeSemrush:
    name: str = "semrush"
    metrics: dict[str, KeywordMetricData] = field(default_factory=dict)
    metric_calls: list[list[str]] = field(default_factory=list)
    summary_data: DomainMetricData | None = None
    trend_rows: list[DomainMetricData] = field(default_factory=list)
    summary_calls: list[tuple[str, str | None]] = field(default_factory=list)
    trend_calls: list[tuple[str, str, str]] = field(default_factory=list)
    backlinks_data: DomainBacklinksData = field(default_factory=DomainBacklinksData)
    backlinks_calls: list[str] = field(default_factory=list)
    serp_rows: list[SerpResultData] = field(default_factory=list)
    serp_calls: list[tuple[str, int]] = field(default_factory=list)
    gap_rows: list[KeywordGapData] = field(default_factory=list)
    gap_calls: list[tuple[str, str, str, int, int]] = field(default_factory=list)
    page_rows: list[DomainPageData] = field(default_factory=list)
    page_calls: list[tuple[str, int, int]] = field(default_factory=list)
    url_keyword_rows: list[UrlKeywordData] = field(default_factory=list)
    url_keyword_calls: list[tuple[str, int, int]] = field(default_factory=list)
    change_rows: list[PositionChangeData] = field(default_factory=list)
    change_calls: list[tuple[str, str, str | None, int, int]] = field(default_factory=list)
    insights_error: Exception | None = None

    async def domain_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[Any]:
        return []

    async def phrase_fullsearch(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[Any]:
        return []

    async def phrase_related(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[Any]:
        return []

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[Any]:
        return []

    async def domain_organic_organic(
        self,
        domain: str,
        *,
        database: str,
        limit: int = 50,
        device: str = "desktop",
    ) -> list[Any]:
        return []

    async def phrase_organic(
        self,
        phrase: str,
        *,
        database: str,
        limit: int = 100,
        device: str = "desktop",
    ) -> list[Any]:
        return []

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
        return self.summary_data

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
        if isinstance(self.insights_error, ProviderError):
            return CheckResult(status="error", message=self.insights_error.message)
        return CheckResult(status="ok", message="ok")
