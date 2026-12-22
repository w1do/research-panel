"""Research orchestration: collection, analysis, snapshot and recommendation."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import (
    Conflict,
    DomainError,
    NotFound,
    SpendLimitExceeded,
    ValidationFailed,
)
from research_panel.core.logging import get_logger
from research_panel.models.enums import (
    Actor,
    Device,
    RunKind,
    RunStatus,
    SearchEngine,
    ServiceName,
    TriggeredBy,
)
from research_panel.models.metric import Metric
from research_panel.models.project import Project
from research_panel.models.query import KeyQuery
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.modules.manifest import Capability
from research_panel.providers.base import (
    DemandKeyword,
    DomainKeyword,
    KeysProviderProtocol,
    KeywordDashboard,
    LlmClientProtocol,
    PageMeta,
    ProviderError,
    SemrushProviderProtocol,
    SerpItem,
    SerpProviderProtocol,
    SerpResult,
)
from research_panel.providers.breaker import (
    CODE_COOLDOWN,
    CODE_SPEND_LIMIT,
    CooldownActive,
    cooldown_code,
    cooldown_seconds,
)
from research_panel.providers.page_meta import page_meta_payload
from research_panel.providers.registry import ConfiguredProviderFactory, ProviderFactory, ProviderSet
from research_panel.repositories.competitor import CompetitorRepository
from research_panel.repositories.metric import MetricRepository
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.schemas.run import RunSummary
from research_panel.services.analysis import (
    DemandItem,
    build_demand_pool,
    build_keywords_union,
    compute_missed,
    demand_from_keywords,
    demand_from_text,
    keyword_norm,
    merge_domain_keywords,
    sum_traffic,
    visibility_for_position,
)
from research_panel.services.audit import AuditService
from research_panel.services.degradation import build_degradation
from research_panel.services.diff import DiffService
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.keyword_analysis import build_analysis, to_analysis_payload
from research_panel.services.query import QueryService
from research_panel.services.recommendation import RecommendationService
from research_panel.services.regions import Region, region_payload, resolve_region
from research_panel.services.run_views import to_run_summary
from research_panel.services.semrush_insights import attach_competitor_context
from research_panel.services.service_config import ServiceConfigService
from research_panel.services.topic_lexicon import match_token, merge_synonyms

logger = get_logger(__name__)

SERP_TIMEOUT = 90.0
KEYSSO_TIMEOUT = 60.0
SEMRUSH_TIMEOUT = 60.0
SIMILAR_KEYS_LIMIT = 100
SEMRUSH_KEYWORDS_LIMIT = 50
SOURCE_NAMES = ("serpapi", "keysso", "semrush")
DEMAND_SOURCE_FULLSEARCH = "semrush_fullsearch"
DEMAND_SOURCE_RELATED = "semrush_related"
DEMAND_SOURCE_QUESTIONS = "semrush_questions"
DEMAND_SOURCE_KEYSSO = "keysso_similar"
DEMAND_SOURCE_SUGGEST = "serp_suggest"
DEMAND_SOURCE_RELATED_SERP = "serp_related"
DEMAND_SOURCE_PAA = "serp_paa"
_QUESTION_WORDS = frozenset(
    {
        "как",
        "что",
        "почему",
        "зачем",
        "где",
        "когда",
        "сколько",
        "какой",
        "какая",
        "какое",
        "какие",
        "можно",
        "чем",
        "кто",
    }
)
_DEMAND_SOURCE_TITLES = {
    DEMAND_SOURCE_FULLSEARCH: "broad match",
    DEMAND_SOURCE_RELATED: "related",
    DEMAND_SOURCE_QUESTIONS: "questions",
}
LEGACY_RELATED_LIMIT = 30
LEGACY_QUESTIONS_LIMIT = 20
HEAD_WORDS_LIMIT = 2
SYNONYM_SEED_MIN_WORDS = 3
_HEAD_STOP_WORDS = frozenset({"для", "под", "без", "как", "что", "чем", "при", "или", "это"})
STAGE_FAILED = "error"
STAGE_SUCCESS = "success"
STAGE_EMPTY = "empty"
STAGE_PARTIAL = "partial"

_P = TypeVar("_P")
_R = TypeVar("_R")


@dataclass(frozen=True, slots=True)
class _SourceFailure:
    """Ошибка источника с публичным кодом для статуса прогона."""

    message: str
    code: str | None = None


@dataclass(slots=True)
class _StageEntry:
    """Один этап пайплайна сбора."""

    name: str
    source: str
    status: str
    items: int
    duration_ms: int
    notes: str | None = None

    def payload(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class _Pipeline:
    """Накопитель этапов пайплайна и статусов источников."""

    entries: list[_StageEntry] = field(default_factory=list)
    items: dict[str, int] = field(default_factory=lambda: {"serpapi": 0, "keysso": 0, "semrush": 0})
    errors: dict[str, list[_SourceFailure]] = field(
        default_factory=lambda: {"serpapi": [], "keysso": [], "semrush": []}
    )
    disabled: set[str] = field(default_factory=set)

    def add(
        self,
        *,
        name: str,
        source: str,
        status: str,
        items: int,
        started: float,
        notes: str | None = None,
        errors: Mapping[str, Sequence[str | _SourceFailure]] | None = None,
        items_by_source: Mapping[str, int] | None = None,
    ) -> None:
        self.entries.append(
            _StageEntry(
                name=name,
                source=source,
                status=status,
                items=items,
                duration_ms=_elapsed_ms(started),
                notes=notes,
            )
        )
        for provider in SOURCE_NAMES:
            if provider not in source:
                continue
            increment = items if items_by_source is None else items_by_source.get(provider, 0)
            self.items[provider] += increment
            if errors is not None:
                self.errors[provider].extend(
                    _as_failure(failure) for failure in errors.get(provider, ()) if failure
                )

    def payload(self) -> list[dict[str, Any]]:
        return [entry.payload() for entry in self.entries]

    def statuses(self, providers: ProviderSet) -> dict[str, SourceStatus]:
        available = {
            "serpapi": providers.provider(ServiceName.SERPAPI) is not None,
            "keysso": providers.provider(ServiceName.KEYSSO) is not None,
            "semrush": providers.provider(ServiceName.SEMRUSH) is not None,
        }
        duration: dict[str, int] = {}
        for entry in self.entries:
            for provider in SOURCE_NAMES:
                if provider in entry.source:
                    duration[provider] = duration.get(provider, 0) + entry.duration_ms
        statuses: dict[str, SourceStatus] = {}
        for name in SOURCE_NAMES:
            if not available[name]:
                statuses[name] = SourceStatus("disabled")
                continue
            items = self.items[name]
            failures = self.errors[name]
            code = failures[0].code if failures else None
            if failures and items == 0:
                statuses[name] = SourceStatus(STAGE_FAILED, failures[0].message, 0, duration.get(name), code)
                continue
            if failures:
                statuses[name] = SourceStatus(
                    STAGE_PARTIAL, failures[0].message, items, duration.get(name), code
                )
                continue
            status = "success" if items else "empty"
            statuses[name] = SourceStatus(status, None, items, duration.get(name))
        return statuses


@dataclass(slots=True)
class SourceStatus:
    """Per-source collection outcome."""

    status: str
    error: str | None = None
    items: int = 0
    duration_ms: int | None = None
    code: str | None = None

    def payload(self) -> dict[str, Any]:
        return asdict(self)


class ResearchService:
    """Runs research and stores snapshots, metrics and recommendations."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        provider_factory: ProviderFactory | None = None,
        dispatcher: RunDispatcher | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._provider_factory = provider_factory
        self._dispatcher = dispatcher
        self._configs = ServiceConfigService(session, settings)
        self._audit = AuditService(session)
        self._projects = ProjectRepository(session)
        self._queries = QueryRepository(session)
        self._competitors = CompetitorRepository(session)
        self._runs = RunRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._metrics = MetricRepository(session)

    async def start_research(
        self,
        project_id: int,
        request: ResearchRequest,
        *,
        actor: Actor,
        triggered_by: TriggeredBy = TriggeredBy.UI,
        parent_run_id: int | None = None,
        kind: RunKind = RunKind.RESEARCH,
    ) -> RunSummary:
        """Create a pending run and dispatch it."""
        project = await self._require_project(project_id)
        query = await self._resolve_query(project, request, actor)
        await self.ensure_sources_configured()
        active = await self._runs.find_active(project.id, query.id)
        if active is not None:
            message = "По этому запросу уже выполняется прогон"
            raise Conflict(message, code="run_in_progress", details={"run_id": active.id})
        run = Run(
            project_id=project.id,
            kind=kind,
            status=RunStatus.PENDING,
            query_id=query.id,
            parent_run_id=parent_run_id,
            triggered_by=triggered_by,
            force_refresh=request.force_refresh,
        )
        await self._runs.create(run)
        await self._audit.record(
            actor=actor,
            action="run.create" if parent_run_id is None else "run.retry",
            entity="run",
            entity_id=run.id,
            payload={
                "project_id": project.id,
                "query_id": query.id,
                "force_refresh": request.force_refresh,
            },
        )
        await self._session.commit()
        if self._dispatcher is not None:
            await self._dispatcher.dispatch_run(run.id)
        return to_run_summary(run, query.text)

    async def retry(
        self,
        run_id: int,
        *,
        actor: Actor,
        triggered_by: TriggeredBy = TriggeredBy.UI,
        force_refresh: bool | None = None,
    ) -> RunSummary:
        """Create a new run linked to the original one."""
        found = await self._runs.get_with_query(run_id)
        if found is None:
            message = "Прогон не найден"
            raise NotFound(message)
        original, _ = found
        request = ResearchRequest(
            query_id=original.query_id,
            force_refresh=original.force_refresh if force_refresh is None else force_refresh,
        )
        return await self.start_research(
            original.project_id,
            request,
            actor=actor,
            triggered_by=triggered_by,
            parent_run_id=original.id,
            kind=original.kind,
        )

    async def regenerate_recommendation(self, run_id: int, *, actor: Actor) -> RunSummary:
        """Queue a new LLM recommendation for an existing snapshot."""
        found = await self._runs.get_with_query(run_id)
        if found is None:
            message = "Прогон не найден"
            raise NotFound(message)
        run, query_text = found
        snapshot = await self._snapshots.get_by_run(run.id)
        if snapshot is None:
            message = "Снимок прогона не найден"
            raise Conflict(message, code="snapshot_not_found")
        config = await self._configs.get(ServiceName.LLM)
        if not config.configured:
            message = "LLM не настроен — добавьте ключ OpenCode Go в настройках"
            raise ValidationFailed(message, code="llm_not_configured")
        await self._audit.record(
            actor=actor,
            action="recommendation.regenerate",
            entity="run",
            entity_id=run.id,
            payload={},
        )
        await self._session.commit()
        if self._dispatcher is not None:
            await self._dispatcher.dispatch_recommendation(run.id)
        return to_run_summary(run, query_text)

    async def execute_run(self, run_id: int) -> None:
        """Execute a pending run; repeated calls do nothing."""
        run = await self._runs.get(run_id)
        if run is None or run.status is not RunStatus.PENDING:
            return
        project = await self._projects.get(run.project_id)
        if project is None:
            return
        query = await self._queries.get(project.id, run.query_id) if run.query_id is not None else None
        query_text = query.text if query is not None else project.name
        run.status = RunStatus.RUNNING
        run.started_at = datetime.now(tz=UTC)
        run.error = None
        await self._session.commit()

        factory = self._provider_factory or ConfiguredProviderFactory(self._configs, self._settings)
        providers = await factory.build(
            use_cache=not run.force_refresh,
            project_id=run.project_id,
        )
        configs = await self._configs.all()
        providers.restrict({service for service, config in configs.items() if config.enabled})
        try:
            await self._collect(run, project, query_text, providers)
        except DomainError as error:
            run.status = RunStatus.ERROR
            run.error = error.message
            run.finished_at = datetime.now(tz=UTC)
            await self._session.commit()
        except Exception as error:  # noqa: BLE001 - a run must never crash the worker
            logger.exception("research run %s failed", run.id)
            run.status = RunStatus.ERROR
            run.error = f"Непредвиденная ошибка: {error}"
            run.finished_at = datetime.now(tz=UTC)
            await self._session.commit()
        finally:
            await providers.aclose()

    async def _collect(
        self,
        run: Run,
        project: Project,
        query_text: str,
        providers: ProviderSet,
    ) -> None:
        region = resolve_region(project.region, project.city)
        engine = project.search_engine
        semrush_database = (
            f"mobile-{region.semrush_database}"
            if project.device is Device.MOBILE
            else region.semrush_database
        )
        monitoring = run.kind is RunKind.MONITORING
        pipeline = _Pipeline()

        demand, dashboard, questions_fallback = await self._stage_demand(
            query_text=query_text,
            providers=providers,
            region=region,
            semrush_database=semrush_database,
            device=project.device.value,
            pipeline=pipeline,
            monitoring=monitoring,
        )
        serp, suggestions, serp_queries = await self._stage_serp(
            project=project,
            query_text=query_text,
            demand=demand,
            providers=providers,
            region=region,
            engine=engine,
            pipeline=pipeline,
            monitoring=monitoring,
        )

        registry = [
            competitor
            for competitor in await self._competitors.list_by_project(project.id)
            if competitor.is_valid and competitor.domain
        ]
        own_domain = project.site_domain if project.site_url else None
        serp_domains = _unique(
            item.domain for item in serp.organic if item.domain and item.domain != own_domain
        )
        registry_domains = [competitor.domain for competitor in registry if competitor.domain != own_domain]
        domains = _unique(serp_domains + registry_domains)[: self._settings.research_max_domains]
        domain_urls: dict[str, str] = {}
        for item in serp.organic:
            domain_urls.setdefault(item.domain, item.url)
        for competitor in registry:
            domain_urls.setdefault(competitor.domain, competitor.url)

        fetch_domains = list(domains)
        if own_domain and own_domain not in fetch_domains:
            fetch_domains.append(own_domain)
        if own_domain:
            domain_urls[own_domain] = project.site_url or ""

        url_list = [domain_urls[domain] for domain in fetch_domains if domain_urls.get(domain)]
        keywords_by_domain, meta_by_url = await asyncio.gather(
            self._stage_competitors(
                providers=providers,
                domains=fetch_domains,
                region=region,
                engine=engine,
                semrush_database=semrush_database,
                device=project.device.value,
                pipeline=pipeline,
            ),
            providers.pages.fetch_many(url_list) if providers.pages is not None else _empty_pages(),
        )

        serp_by_domain = {item.domain: item for item in serp.organic}
        competitor_entries: list[dict[str, Any]] = []
        for domain in domains:
            entry = _domain_entry(
                domain,
                url=domain_urls.get(domain),
                position=serp_by_domain[domain].position if domain in serp_by_domain else None,
                in_serp=domain in serp_by_domain,
                is_registry=domain in registry_domains,
                serp_by_domain=serp_by_domain,
                meta_by_url=meta_by_url,
                keywords=keywords_by_domain.get(domain, {}),
            )
            competitor_entries.append(entry)

        competitor_entries = await attach_competitor_context(
            self._session,
            project.id,
            competitor_entries,
        )
        own_entry: dict[str, Any] | None = None
        if own_domain:
            own_entry = _domain_entry(
                own_domain,
                url=project.site_url,
                position=serp_by_domain[own_domain].position if own_domain in serp_by_domain else None,
                in_serp=own_domain in serp_by_domain,
                is_registry=False,
                serp_by_domain=serp_by_domain,
                meta_by_url=meta_by_url,
                keywords=keywords_by_domain.get(own_domain, {}),
            )

        keyword_sets = {domain: data for domain, data in keywords_by_domain.items()}
        pool = build_demand_pool(
            [
                demand,
                demand_from_text(suggestions, DEMAND_SOURCE_SUGGEST),
                demand_from_text(serp.related_searches, DEMAND_SOURCE_RELATED_SERP),
                demand_from_text(serp.paa, DEMAND_SOURCE_PAA),
            ]
        )
        missed = compute_missed(
            pool,
            keyword_sets,
            main_query=query_text,
            own_domain=own_domain,
        )
        union = build_keywords_union(keyword_sets, own_domain=own_domain)
        question_keys = [item.keyword for item in demand if item.source == DEMAND_SOURCE_QUESTIONS]
        related_keys = [item.keyword for item in demand if item.source == DEMAND_SOURCE_RELATED]
        related = {
            "questions": _unique([*question_keys, *questions_fallback, *serp.paa]),
            "searches": _unique([*related_keys, *serp.related_searches]),
            "suggestions": _unique(suggestions),
            "questions_source": _questions_source(question_keys, questions_fallback),
        }
        pipeline.add(
            name="final",
            source="internal",
            status="success" if pool else "empty",
            items=len(missed) + len(union),
            started=time.monotonic(),
            notes=f"пул спроса: {len(pool)} ключей, разрывов: {len(missed)}, объединение: {len(union)}",
        )
        data: dict[str, Any] = {
            "params": {
                "engine": engine.value,
                "region": region_payload(region),
                "device": project.device.value,
                "language": project.language,
                "query": query_text,
            },
            "serp": {
                "organic": [asdict(item) for item in serp.organic],
                "paa": serp.paa,
                "related_searches": serp.related_searches,
                "suggestions": suggestions,
                "queries": serp_queries,
            },
            "competitors": competitor_entries,
            "missed": [asdict(item) for item in missed],
            "related": related,
            "own": own_entry,
            "keywords_union": [asdict(item) for item in union],
            "demand": [_demand_payload(item) for item in pool],
            "topic_synonyms": dict(self._settings.research_topic_synonyms_extra),
            "pipeline": pipeline.payload(),
            "keysso_dashboard": (
                {"volume": dashboard.volume, "top": [asdict(item) for item in dashboard.top]}
                if dashboard is not None
                else None
            ),
        }
        statuses = pipeline.statuses(providers)
        status_payload = {name: statuses[name].payload() for name in SOURCE_NAMES}
        data["degradation"] = build_degradation(status_payload)
        analysis_result = build_analysis(data)
        patterns = analysis_result.serp_patterns
        if (
            patterns.serp_features
            or patterns.paa_present is not None
            or patterns.ai_overview_present is not None
        ):
            data["semrush"] = {
                "serp_features": list(patterns.serp_features),
                "paa_present": patterns.paa_present,
                "ai_overview_present": patterns.ai_overview_present,
            }
        data["analysis"] = to_analysis_payload(analysis_result)
        run_status = _run_status(statuses)
        errors = [
            status.error
            for status in statuses.values()
            if status.status in (STAGE_FAILED, STAGE_PARTIAL) and status.error
        ]
        run.status = run_status
        run.error = "; ".join(errors) if errors else None

        snapshot = Snapshot(
            run_id=run.id,
            project_id=project.id,
            source_statuses=status_payload,
            data=data,
        )
        await self._snapshots.create(snapshot)
        metrics = _build_metrics(
            snapshot_id=snapshot.id,
            project_id=project.id,
            query_id=run.query_id,
            entries=[*competitor_entries, *([own_entry] if own_entry else [])],
        )
        if metrics:
            await self._metrics.create_many(metrics)
        await self._session.commit()

        competitor_domains = {entry["domain"] for entry in competitor_entries}
        await DiffService(self._session).ensure(
            snapshot,
            run,
            query_text,
            own_domain,
            competitor_domains,
        )
        await self._session.commit()

        await self._recommend(run, snapshot, providers)
        run.finished_at = datetime.now(tz=UTC)
        await self._session.commit()

    async def _recommend(self, run: Run, snapshot: Snapshot, providers: ProviderSet) -> None:
        if run.kind is RunKind.MONITORING:
            snapshot.source_statuses = {
                **snapshot.source_statuses,
                "llm": {
                    "status": "skipped",
                    "message": "LLM не вызывается для мониторинга",
                    "error": None,
                    "items": 0,
                    "duration_ms": None,
                },
            }
            await self._session.commit()
            return
        llm_providers = [
            provider
            for _, provider in providers.for_capability(Capability.LLM)
            if isinstance(provider, LlmClientProtocol)
        ]
        if not llm_providers:
            snapshot.source_statuses = {
                **snapshot.source_statuses,
                "llm": {"status": "disabled", "error": None, "items": 0, "duration_ms": None},
            }
            return
        llm = llm_providers[0]
        started = time.monotonic()
        try:
            await RecommendationService(self._session, self._settings).generate(
                run.id,
                llm=llm,
            )
        except DomainError as error:
            llm_status = {"status": "error", "error": error.message, "items": 0}
        except ProviderError as error:
            llm_status = {"status": "error", "error": error.message, "items": 0}
        except Exception:  # noqa: BLE001 - recommendations must not fail the run
            logger.exception("recommendation for run %s failed", run.id)
            llm_status = {"status": "error", "error": "Не удалось сгенерировать рекомендацию", "items": 0}
        else:
            return
        llm_status["duration_ms"] = _elapsed_ms(started)
        snapshot.source_statuses = {**snapshot.source_statuses, "llm": llm_status}
        await self._session.commit()

    async def _collect_domain_keywords(
        self,
        providers: ProviderSet,
        domains: list[str],
        region: Region,
        engine: SearchEngine,
        semrush_database: str,
        device: str = "desktop",
    ) -> tuple[
        dict[str, dict[str, DomainKeyword]],
        dict[str, list[ProviderError | DomainError | CooldownActive]],
        dict[str, int],
    ]:
        tasks: list[
            Awaitable[tuple[str, str, list[DomainKeyword] | None, ProviderError | DomainError | None]]
        ] = []
        provider_entries = providers.for_capability(Capability.COMPETITORS)
        keysso = next(
            (provider for _, provider in provider_entries if isinstance(provider, KeysProviderProtocol)),
            None,
        )
        semrush = next(
            (provider for _, provider in provider_entries if isinstance(provider, SemrushProviderProtocol)),
            None,
        )
        keysso_skip = await self._cooldown_skip("keysso", providers) if keysso is not None else None
        semrush_skip = await self._cooldown_skip("semrush", providers) if semrush is not None else None
        for domain in domains:
            if keysso is not None and keysso_skip is None:
                tasks.append(self._fetch_keysso_domain(keysso, domain, region))
            if semrush is not None and semrush_skip is None:
                tasks.append(self._fetch_semrush_domain(semrush, domain, semrush_database, device))
        results = await asyncio.gather(*tasks) if tasks else []
        keysso_map: dict[str, list[DomainKeyword]] = {}
        semrush_map: dict[str, list[DomainKeyword]] = {}
        errors: dict[str, list[ProviderError | DomainError | CooldownActive]] = {
            "keysso": [keysso_skip] if keysso_skip is not None else [],
            "semrush": [semrush_skip] if semrush_skip is not None else [],
        }
        for source, domain, keywords, error in results:
            if error is not None:
                errors[source].append(error)
                continue
            target = keysso_map if source == "keysso" else semrush_map
            target[domain] = keywords or []
        merged = {
            domain: merge_domain_keywords(
                keysso_map.get(domain, []),
                semrush_map.get(domain, []),
                engine=engine,
            )
            for domain in domains
        }
        collected = {
            "keysso": sum(len(items) for items in keysso_map.values()),
            "semrush": sum(len(items) for items in semrush_map.values()),
        }
        return merged, errors, collected

    async def _fetch_keysso_domain(
        self,
        provider: KeysProviderProtocol,
        domain: str,
        region: Region,
    ) -> tuple[str, str, list[DomainKeyword] | None, ProviderError | DomainError | None]:
        try:
            keywords = await provider.organic_keywords(
                domain,
                base=region.keysso_base,
                limit=self._settings.keywords_per_domain,
            )
        except DomainError as error:
            return "keysso", domain, None, error
        except ProviderError as error:
            return "keysso", domain, None, error
        return "keysso", domain, keywords, None

    async def _fetch_semrush_domain(
        self,
        provider: SemrushProviderProtocol,
        domain: str,
        database: str,
        device: str = "desktop",
    ) -> tuple[str, str, list[DomainKeyword] | None, ProviderError | DomainError | None]:
        try:
            keywords = await provider.domain_organic(
                domain,
                database=database,
                limit=min(SEMRUSH_KEYWORDS_LIMIT, self._settings.keywords_per_domain),
                device=device,
            )
        except DomainError as error:
            return "semrush", domain, None, error
        except ProviderError as error:
            return "semrush", domain, None, error
        return "semrush", domain, keywords, None

    async def _stage_demand(
        self,
        *,
        query_text: str,
        providers: ProviderSet,
        region: Region,
        semrush_database: str,
        device: str,
        pipeline: _Pipeline,
        monitoring: bool,
    ) -> tuple[list[DemandItem], KeywordDashboard | None, list[str]]:
        started = time.monotonic()
        entries: list[DemandItem] = []
        errors: dict[str, list[_SourceFailure]] = {"semrush": [], "keysso": []}
        raised: list[tuple[str, BaseException]] = []
        items_by_source: dict[str, int] = {"semrush": 0, "keysso": 0}
        notes: list[str] = []
        dashboard: KeywordDashboard | None = None
        similar: list[DemandKeyword] = []
        failed_sources: set[str] = set()
        seeds = [query_text] if monitoring else self._demand_seeds(query_text)
        demand_entries = providers.for_capability(Capability.DEMAND)
        semrush = next(
            (provider for _, provider in demand_entries if isinstance(provider, SemrushProviderProtocol)),
            None,
        )
        keysso = next(
            (provider for _, provider in demand_entries if isinstance(provider, KeysProviderProtocol)),
            None,
        )
        semrush_skip = await self._cooldown_skip("semrush", providers) if semrush is not None else None
        if semrush is None:
            pipeline.disabled.add("semrush")
        elif semrush_skip is not None:
            errors["semrush"].append(_failure(semrush_skip))
            notes.append(semrush_skip.message)
        else:
            calls: list[Awaitable[tuple[str, list[DemandItem], ProviderError | DomainError | None]]] = []
            for index, seed in enumerate(seeds):
                if not monitoring:
                    calls.append(
                        self._demand_call(
                            DEMAND_SOURCE_FULLSEARCH,
                            semrush.phrase_fullsearch(
                                seed,
                                database=semrush_database,
                                limit=self._fullsearch_limit(index),
                                device=device,
                            ),
                        )
                    )
                related_limit = (
                    LEGACY_RELATED_LIMIT if monitoring else self._settings.research_demand_related_limit
                )
                questions_limit = (
                    LEGACY_QUESTIONS_LIMIT if monitoring else self._settings.research_demand_questions_limit
                )
                calls.append(
                    self._demand_call(
                        DEMAND_SOURCE_RELATED,
                        semrush.phrase_related(
                            seed,
                            database=semrush_database,
                            limit=related_limit,
                            device=device,
                        ),
                    )
                )
                calls.append(
                    self._demand_call(
                        DEMAND_SOURCE_QUESTIONS,
                        semrush.phrase_questions(
                            seed,
                            database=semrush_database,
                            limit=questions_limit,
                            device=device,
                        ),
                    )
                )
            try:
                results = await asyncio.wait_for(asyncio.gather(*calls), timeout=SEMRUSH_TIMEOUT)
            except TimeoutError:
                results = []
                errors["semrush"].append(_SourceFailure("semrush: превышено время ожидания этапа demand"))
            source_counts: dict[str, int] = {}
            for source, items, error in results:
                entries.extend(items)
                items_by_source["semrush"] += len(items)
                if error is not None:
                    failed_sources.add(source)
                    errors["semrush"].append(_failure(error))
                    raised.append(("semrush", error))
                    continue
                source_counts[source] = source_counts.get(source, 0) + len(items)
            notes.append(f"сиды: {', '.join(seeds)}")
            counts_note = _demand_counts_note(source_counts, failed_sources)
            if counts_note is not None:
                notes.append(counts_note)
        keysso_skip = await self._cooldown_skip("keysso", providers) if keysso is not None else None
        if keysso is None:
            pipeline.disabled.add("keysso")
        elif keysso_skip is not None:
            errors["keysso"].append(_failure(keysso_skip))
            notes.append(keysso_skip.message)
        else:
            dashboard_result, similar_result = await asyncio.gather(
                _safe(keysso.keyword_dashboard(query_text, base=region.keysso_base)),
                _safe(keysso.similar_keys(query_text, base=region.keysso_base, limit=SIMILAR_KEYS_LIMIT)),
            )
            dashboard, dashboard_error = dashboard_result
            similar_rows, similar_error = similar_result
            similar = list(similar_rows or [])
            for provider_error in (dashboard_error, similar_error):
                if provider_error is not None:
                    errors["keysso"].append(_failure(provider_error))
                    raised.append(("keysso", provider_error))
            similar_items = demand_from_keywords(similar, source=DEMAND_SOURCE_KEYSSO)
            entries.extend(similar_items)
            items_by_source["keysso"] += len(similar_items)
            if dashboard is not None:
                notes.append(f"Keys.so дашборд: {len(dashboard.top)} позиций")
        questions_unavailable = (
            semrush is None or semrush_skip is not None or DEMAND_SOURCE_QUESTIONS in failed_sources
        )
        questions_fallback: list[str] = []
        if questions_unavailable and similar:
            questions_fallback = _questions_from_keywords(similar)
            if questions_fallback:
                notes.append(
                    f"вопросы: {len(questions_fallback)} из похожих запросов Keys.so (SemRush недоступен)"
                )
        if monitoring:
            notes.append("фоновый мониторинг: broad match не запрашивается")
        await self._trip_cooldowns(providers, raised)
        stage_errors = [failure for failures in errors.values() for failure in failures]
        pipeline.add(
            name="demand",
            source="semrush+keysso",
            status=_stage_status(stage_errors, len(entries)),
            items=len(entries),
            started=started,
            notes="; ".join(notes) or None,
            errors=errors,
            items_by_source=items_by_source,
        )
        return entries, dashboard, questions_fallback

    async def _demand_call(
        self,
        source: str,
        awaitable: Awaitable[list[DemandKeyword]],
    ) -> tuple[str, list[DemandItem], ProviderError | DomainError | None]:
        try:
            rows = await awaitable
        except (ProviderError, DomainError) as error:
            return source, [], error
        return source, demand_from_keywords(rows, source=source), None

    def _demand_seeds(self, query_text: str) -> list[str]:
        heads = _query_heads(query_text, self._settings.research_demand_head_count)
        synonyms = _synonym_seeds(
            query_text,
            self._settings.research_demand_synonym_seed_count,
            extra=self._settings.research_topic_synonyms_extra,
        )
        limit = (
            1 + self._settings.research_demand_head_count + self._settings.research_demand_synonym_seed_count
        )
        return _unique([query_text, *heads, *synonyms])[:limit]

    def _fullsearch_limit(self, index: int) -> int:
        if index == 0:
            return self._settings.research_demand_fullsearch_limit
        return min(
            self._settings.research_demand_fullsearch_limit,
            self._settings.research_demand_expansion_fullsearch_limit,
        )

    async def _stage_serp(
        self,
        *,
        project: Project,
        query_text: str,
        demand: list[DemandItem],
        providers: ProviderSet,
        region: Region,
        engine: SearchEngine,
        pipeline: _Pipeline,
        monitoring: bool,
    ) -> tuple[SerpResult, list[str], list[str]]:
        started = time.monotonic()
        serp_entries = [
            (manifest, provider)
            for manifest, provider in providers.for_capability(Capability.SERP)
            if isinstance(provider, SerpProviderProtocol)
        ]
        if not serp_entries:
            pipeline.disabled.add("serpapi")
            return SerpResult(), [], []
        manifest, provider = serp_entries[0]
        source = manifest.id.value
        skipped = await self._cooldown_skip(source, providers)
        if skipped is not None:
            pipeline.add(
                name="serp",
                source=source,
                status=STAGE_FAILED,
                items=0,
                started=started,
                notes=skipped.message,
                errors={source: [_failure(skipped)]},
            )
            return SerpResult(), [], []
        extra = 0 if monitoring else self._settings.research_serp_extra_queries
        queries = _unique([query_text, *[item.keyword for item in _top_demand(demand, extra)]])[: extra + 1]
        failures: list[_SourceFailure] = []
        raised: list[tuple[str, BaseException]] = []
        tasks = [
            _safe(provider.search(query, engine=engine, region=region, device=project.device))
            for query in queries
        ]
        suggestions_task = _safe(provider.autocomplete(query_text, region=region, language=project.language))
        try:
            search_results, suggestions_result = await asyncio.wait_for(
                asyncio.gather(asyncio.gather(*tasks), suggestions_task),
                timeout=SERP_TIMEOUT,
            )
        except TimeoutError:
            pipeline.add(
                name="serp",
                source=source,
                status=STAGE_FAILED,
                items=0,
                started=started,
                notes="превышено время ожидания",
                errors={source: [f"{source}: превышено время ожидания этапа serp"]},
            )
            return SerpResult(), [], queries
        organic: list[SerpItem] = []
        seen_urls: set[str] = set()
        paa: list[str] = []
        related_searches: list[str] = []
        for result, error in search_results:
            if error is not None:
                failures.append(_failure(error))
                raised.append((source, error))
                continue
            rows = result.organic if result is not None else []
            for item in rows:
                if item.url in seen_urls:
                    continue
                seen_urls.add(item.url)
                organic.append(item)
            paa.extend(result.paa if result is not None else [])
            related_searches.extend(result.related_searches if result is not None else [])
        suggestions, suggestions_error = suggestions_result
        if suggestions_error is not None:
            failures.append(_failure(suggestions_error))
            raised.append((source, suggestions_error))
        organic.sort(key=lambda item: item.position)
        serp = SerpResult(
            organic=organic,
            paa=_unique(paa),
            related_searches=_unique(related_searches),
        )
        items = len(organic) + len(serp.paa) + len(serp.related_searches) + len(suggestions or [])
        await self._trip_cooldowns(providers, raised)
        pipeline.add(
            name="serp",
            source=source,
            status=_stage_status(failures, items),
            items=items,
            started=started,
            notes=f"запросы: {', '.join(queries)}",
            errors={source: failures},
        )
        return serp, suggestions or [], queries

    async def _stage_competitors(
        self,
        *,
        providers: ProviderSet,
        domains: list[str],
        region: Region,
        engine: SearchEngine,
        semrush_database: str,
        device: str,
        pipeline: _Pipeline,
    ) -> dict[str, dict[str, DomainKeyword]]:
        started = time.monotonic()
        merged, errors, collected = await self._collect_domain_keywords(
            providers,
            domains,
            region,
            engine,
            semrush_database,
            device,
        )
        errors_by_source = {
            source: [_failure(error) for error in source_errors] for source, source_errors in errors.items()
        }
        failures = [failure for values in errors_by_source.values() for failure in values]
        await self._trip_cooldowns(
            providers,
            [(source, error) for source, source_errors in errors.items() for error in source_errors],
        )
        items = collected.get("keysso", 0) + collected.get("semrush", 0)
        pipeline.add(
            name="competitors",
            source="keysso+semrush",
            status=_stage_status(failures, items),
            items=items,
            started=started,
            notes=f"домены: {len(domains)}",
            errors=errors_by_source,
            items_by_source=collected,
        )
        return merged

    async def _run_source(
        self,
        name: str,
        provider: _P | None,
        budget: float,
        action: Callable[[_P], Awaitable[tuple[_R, int]]],
    ) -> tuple[SourceStatus, _R | None]:
        if provider is None:
            return SourceStatus(status="disabled"), None
        started = time.monotonic()
        try:
            data, items = await asyncio.wait_for(action(provider), timeout=budget)
        except DomainError as error:
            return SourceStatus("error", error.message, 0, _elapsed_ms(started)), None
        except ProviderError as error:
            return SourceStatus("error", error.message, 0, _elapsed_ms(started)), None
        except TimeoutError:
            message = f"{name}: превышено время ожидания"
            return SourceStatus("error", message, 0, _elapsed_ms(started)), None
        except Exception:  # noqa: BLE001 - isolate a failing source
            logger.exception("source %s failed", name)
            return SourceStatus("error", "Непредвиденная ошибка источника", 0, _elapsed_ms(started)), None
        status = "empty" if items == 0 else "success"
        return SourceStatus(status, None, items, _elapsed_ms(started)), data

    async def _serp_group(
        self,
        provider: SerpProviderProtocol,
        query: str,
        project: Project,
        region: Region,
        engine: SearchEngine,
    ) -> tuple[tuple[SerpResult, list[str]], int]:
        result = await provider.search(query, engine=engine, region=region, device=project.device)
        suggestions: list[str] = []
        try:
            suggestions = await provider.autocomplete(
                query,
                region=region,
                language=project.language,
            )
        except ProviderError as error:
            logger.warning("serpapi autocomplete failed: %s", error.message)
        items = len(result.organic) + len(result.paa) + len(result.related_searches) + len(suggestions)
        return (result, suggestions), items

    async def _keysso_group(
        self,
        provider: KeysProviderProtocol,
        query: str,
        region: Region,
    ) -> tuple[tuple[KeywordDashboard | None, list[DemandKeyword]], int]:
        dashboard_result, similar_result = await asyncio.gather(
            _safe(provider.keyword_dashboard(query, base=region.keysso_base)),
            _safe(provider.similar_keys(query, base=region.keysso_base, limit=SIMILAR_KEYS_LIMIT)),
        )
        dashboard, dashboard_error = dashboard_result
        similar, similar_error = similar_result
        if dashboard_error is not None and similar_error is not None:
            raise dashboard_error
        items = (1 if dashboard is not None else 0) + len(similar or [])
        return (dashboard, similar or []), items

    async def _semrush_group(
        self,
        provider: SemrushProviderProtocol,
        query: str,
        database: str,
        device: str = "desktop",
    ) -> tuple[tuple[list[DemandKeyword], list[DemandKeyword]], int]:
        related_result, questions_result = await asyncio.gather(
            _safe(
                provider.phrase_related(
                    query,
                    database=database,
                    limit=30,
                    device=device,
                )
            ),
            _safe(
                provider.phrase_questions(
                    query,
                    database=database,
                    limit=20,
                    device=device,
                )
            ),
        )
        related, related_error = related_result
        questions, questions_error = questions_result
        if related_error is not None and questions_error is not None:
            raise related_error
        items = len(related or []) + len(questions or [])
        return (related or [], questions or []), items

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project

    async def _resolve_query(
        self,
        project: Project,
        request: ResearchRequest,
        actor: Actor,
    ) -> KeyQuery:
        if request.query_id is not None:
            query = await self._queries.get(project.id, request.query_id)
            if query is None:
                message = "Ключевой запрос не найден"
                raise NotFound(message)
            return query
        if request.query:
            existing = await self._queries.find_by_text(project.id, request.query)
            if existing is not None:
                return existing
            await QueryService(self._session).add_queries(project.id, [request.query], actor=actor)
            created = await self._queries.find_by_text(project.id, request.query)
            if created is None:
                message = "Ключевой запрос не найден"
                raise NotFound(message)
            return created
        if project.main_query_id is not None:
            main_query = await self._queries.get(project.id, project.main_query_id)
            if main_query is not None:
                return main_query
        queries = await self._queries.list_by_project(project.id)
        if not queries:
            message = "В проекте нет ключевых запросов"
            raise ValidationFailed(message)
        return queries[0]

    async def ensure_sources_configured(self) -> None:
        configs = await self._configs.all()
        sources = (ServiceName.SERPAPI, ServiceName.KEYSSO, ServiceName.SEMRUSH)
        if not any(configs[source].configured for source in sources):
            message = "Добавьте ключ и включите хотя бы один источник в Настройках"
            raise ValidationFailed(message, code="sources_not_configured")

    async def _cooldown_skip(self, source: str, providers: ProviderSet) -> CooldownActive | None:
        """Пропустить источник, который стоит на паузе после фатальной ошибки."""
        cooldown = providers.cooldown
        if cooldown is None:
            return None
        state = await cooldown.active(source)
        if state is None:
            return None
        message = f"{source}: источник на паузе после ошибки ({state.message})"
        return CooldownActive(source, message)

    async def _trip_cooldowns(
        self,
        providers: ProviderSet,
        failures: Sequence[tuple[str, BaseException]],
    ) -> None:
        """Поставить источник на паузу после ошибки авторизации, квоты или лимита."""
        cooldown = providers.cooldown
        if cooldown is None:
            return
        tripped: set[str] = set()
        for source, error in failures:
            if source in tripped:
                continue
            seconds = cooldown_seconds(error)
            if seconds is None:
                continue
            tripped.add(source)
            await cooldown.trip(
                source,
                cooldown_code(error),
                str(getattr(error, "message", error)),
                ttl=seconds,
            )


async def _safe[T](awaitable: Awaitable[T]) -> tuple[T | None, ProviderError | DomainError | None]:
    try:
        return await awaitable, None
    except DomainError as error:
        return None, error
    except ProviderError as error:
        return None, error


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = keyword_norm(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(value)
    return result


def _domain_entry(
    domain: str,
    *,
    url: str | None,
    position: int | None,
    in_serp: bool,
    is_registry: bool,
    serp_by_domain: Mapping[str, SerpItem],
    meta_by_url: Mapping[str, PageMeta],
    keywords: dict[str, DomainKeyword],
) -> dict[str, Any]:
    serp_item = serp_by_domain.get(domain)
    meta = meta_by_url.get(url or "")
    sorted_keywords = sorted(
        keywords.values(),
        key=lambda item: (-(item.volume or 0), keyword_norm(item.keyword)),
    )
    return {
        "domain": domain,
        "url": url,
        "position": position,
        "in_serp": in_serp,
        "is_registry": is_registry,
        "title": serp_item.title if serp_item is not None else None,
        "description": serp_item.description if serp_item is not None else None,
        "meta": page_meta_payload(meta)
        if meta is not None
        else {
            "title": None,
            "description": None,
            "h1": None,
            "canonical": None,
            "error": None,
        },
        "keywords": [asdict(item) for item in sorted_keywords],
        "keywords_count": len(sorted_keywords),
        "traffic": sum_traffic(sorted_keywords),
        "visibility": visibility_for_position(position),
    }


def _stage_status(errors: Sequence[_SourceFailure], items: int) -> str:
    if errors and items == 0:
        return STAGE_FAILED
    if errors:
        return STAGE_PARTIAL
    if items == 0:
        return STAGE_EMPTY
    return STAGE_SUCCESS


def _as_failure(value: str | _SourceFailure) -> _SourceFailure:
    return value if isinstance(value, _SourceFailure) else _SourceFailure(value)


def _failure(error: ProviderError | DomainError | CooldownActive) -> _SourceFailure:
    return _SourceFailure(error.message, _failure_code(error))


def _failure_code(error: BaseException) -> str | None:
    if isinstance(error, SpendLimitExceeded):
        return CODE_SPEND_LIMIT
    if isinstance(error, CooldownActive):
        return CODE_COOLDOWN
    return None


def _questions_source(semrush_keys: Sequence[str], fallback: Sequence[str]) -> str | None:
    """Откуда взяты вопросы снимка: из SemRush или из похожих запросов Keys.so."""
    if fallback:
        return "keysso"
    return "semrush" if semrush_keys else None


def _questions_from_keywords(rows: Iterable[DemandKeyword]) -> list[str]:
    """Выделить вопросные фразы из похожих запросов Keys.so."""
    return _unique(item.keyword for item in rows if _is_question_keyword(item.keyword))


def _is_question_keyword(keyword: str) -> bool:
    tokens = keyword_norm(keyword).split()
    return bool(tokens) and tokens[0] in _QUESTION_WORDS


def _demand_counts_note(counts: dict[str, int], failed: set[str]) -> str | None:
    """Describe per-report SemRush row counts, marking empty reports explicitly."""
    parts: list[str] = []
    for source, title in _DEMAND_SOURCE_TITLES.items():
        if source in failed:
            parts.append(f"{title} ошибка")
        elif source in counts:
            parts.append(f"{title} {counts[source]}" if counts[source] else f"{title} 0 (пусто)")
    if not parts:
        return None
    return f"semrush: {', '.join(parts)}"


def _top_demand(demand: Iterable[DemandItem], limit: int) -> list[DemandItem]:
    if limit <= 0:
        return []
    ordered = sorted(
        demand,
        key=lambda item: (-(item.volume or 0), keyword_norm(item.keyword)),
    )
    return ordered[:limit]


def _synonym_seeds(
    query_text: str,
    limit: int,
    *,
    extra: Mapping[str, Sequence[str]] | None = None,
) -> list[str]:
    """Собрать синонимичные сиды: тематический токен меняем, остальные тематические убираем."""
    if limit <= 0:
        return []
    words = keyword_norm(query_text).split()
    if len([word for word in words if word not in _HEAD_STOP_WORDS]) < SYNONYM_SEED_MIN_WORDS:
        return []
    lexicon = merge_synonyms(extra)
    matched = [match_token(word, extra=extra) for word in words]
    anchor = next((index for index, key in enumerate(matched) if key is not None), None)
    if anchor is None:
        return []
    tail = [word for index, word in enumerate(words) if index > anchor and matched[index] is None]
    seeds = [
        " ".join([*words[:anchor], replacement, *tail]) for replacement in lexicon[matched[anchor] or ""]
    ]
    return _unique(seeds)[:limit]


def _query_heads(query_text: str, limit: int) -> list[str]:
    if limit <= 0:
        return []
    words = [word for word in keyword_norm(query_text).split() if word not in _HEAD_STOP_WORDS]
    heads = [
        " ".join(words[:size]) for size in range(HEAD_WORDS_LIMIT, len(words)) if size >= HEAD_WORDS_LIMIT
    ]
    return heads[:limit]


def _demand_payload(item: DemandItem) -> dict[str, Any]:
    return asdict(item)


def _run_status(statuses: dict[str, SourceStatus]) -> RunStatus:
    enabled = [
        status for name, status in statuses.items() if name in SOURCE_NAMES and status.status != "disabled"
    ]
    if not enabled or all(status.status == "error" for status in enabled):
        return RunStatus.ERROR
    if any(status.status in (STAGE_FAILED, STAGE_PARTIAL) for status in enabled):
        return RunStatus.PARTIAL
    return RunStatus.SUCCESS


def _merge_domain_status(
    status: SourceStatus,
    requests: int,
    errors: list[ProviderError],
    collected: int,
) -> SourceStatus:
    if status.status == "disabled":
        return status
    if requests and errors and len(errors) >= requests:
        return SourceStatus("error", errors[0].message, 0, status.duration_ms)
    if status.status == "success" and collected == 0:
        return SourceStatus("empty", None, 0, status.duration_ms)
    if status.status == "empty" and collected > 0:
        return SourceStatus("success", None, collected, status.duration_ms)
    return status


def _build_metrics(
    *,
    snapshot_id: int,
    project_id: int,
    query_id: int | None,
    entries: list[dict[str, Any]],
) -> list[Metric]:
    metrics: list[Metric] = []
    for entry in entries:
        common = {
            "snapshot_id": snapshot_id,
            "project_id": project_id,
            "query_id": query_id,
            "domain": entry["domain"],
            "url": entry.get("url"),
        }
        position = entry.get("position")
        if position is not None:
            metrics.append(Metric(metric="position", value=float(position), **common))
        metrics.append(
            Metric(metric="keywords_count", value=float(entry.get("keywords_count") or 0), **common)
        )
        traffic = entry.get("traffic")
        if traffic is not None:
            metrics.append(Metric(metric="traffic", value=float(traffic), **common))
        metrics.append(Metric(metric="visibility", value=float(entry.get("visibility") or 0.0), **common))
    return metrics


async def _empty_pages() -> dict[str, PageMeta]:
    return {}
