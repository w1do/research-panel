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
    DomainKeyword,
    KeywordDashboard,
    PageMeta,
    PhraseCompetitor,
    ProviderError,
    SerpResult,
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
