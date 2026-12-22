"""Database orchestration of automatic competitor discovery."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import Conflict, DomainError, LimitExceeded, NotFound, ValidationFailed
from research_panel.core.logging import get_logger
from research_panel.models.app_settings import (
    DEFAULT_COMPETITOR_AUTOADD_THRESHOLD,
    DEFAULT_COMPETITOR_EXCLUDE_DOMAINS,
    DEFAULT_COMPETITOR_MIN_SOURCES,
    DEFAULT_COMPETITOR_PORTAL_PAGESININDEX,
    DEFAULT_COMPETITOR_PORTAL_VIS,
    DEFAULT_COMPETITOR_SERP_KEYWORDS,
)
from research_panel.models.competitor import Competitor
from research_panel.models.competitor_discovery import CompetitorCandidate, CompetitorDiscovery
from research_panel.models.enums import (
    Actor,
    CandidateStatus,
    CompetitorSource,
    DiscoveryMode,
    DiscoveryStatus,
    ServiceName,
)
from research_panel.models.project import Project
from research_panel.modules.manifest import Capability
from research_panel.providers.base import (
    CompetitorDomain,
    DomainKeyword,
    KeysProviderProtocol,
    ProviderError,
    SemrushProviderProtocol,
    SerpItem,
    SerpProviderProtocol,
    extract_domain,
)
from research_panel.providers.breaker import CooldownActive, cooldown_code, cooldown_seconds
from research_panel.providers.registry import ConfiguredProviderFactory, ProviderFactory, ProviderSet
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.competitor import CompetitorRepository
from research_panel.repositories.competitor_discovery import (
    CompetitorCandidateRepository,
    CompetitorDiscoveryRepository,
)
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.competitor import CompetitorBulkResult, CompetitorRead
from research_panel.schemas.competitor_discovery import (
    CandidateRejectResult,
    CompetitorCandidateRead,
    CompetitorDiscoveryDetail,
    CompetitorDiscoveryRead,
    CompetitorDiscoveryStart,
)
from research_panel.services.audit import AuditService
from research_panel.services.competitor_calibration import (
    Calibration,
    CalibrationHistory,
    calibrate,
    rescore,
)
from research_panel.services.competitor_discovery import (
    Candidate,
    QueryRelevanceProfile,
    SerpHit,
    authority_reason,
    build_candidates,
    build_query_profile,
    limit_query_hits,
    normalize_domain,
    relevance_score,
)
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.query import QueryService
from research_panel.services.regions import Region, resolve_region
from research_panel.services.rules import (
    MAX_COMPETITORS,
    MAX_QUERIES_PER_PROJECT,
    MAX_QUERY_LENGTH,
)
from research_panel.services.semrush_insights import SemRushInsightsService
from research_panel.services.service_config import ServiceConfigService

logger = get_logger(__name__)

SERP_TIMEOUT = 90.0
KEYSSO_LIMIT = 50
SEMRUSH_LIMIT = 50
SEMRUSH_QUERY_ORGANIC_LIMIT = 100
SEMRUSH_QUERY_CANDIDATES_LIMIT = 50
SEMRUSH_BACKLINKS_CANDIDATES_LIMIT = 10
ALIVE_SOURCE_STATUSES = frozenset({"success", "empty"})
SINGLE_SOURCE_THRESHOLD_BONUS = 0.1
MAX_AUTOADD_THRESHOLD = 0.95
MODULE_UNAVAILABLE = "module_not_available"


class CompetitorDiscoveryService:
    """Starts, runs and accepts automatic competitor discovery."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        dispatcher: RunDispatcher | None = None,
        provider_factory: ProviderFactory | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._dispatcher = dispatcher
        self._provider_factory = provider_factory
        self._projects = ProjectRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._competitors = CompetitorRepository(session)
        self._discoveries = CompetitorDiscoveryRepository(session)
        self._candidates = CompetitorCandidateRepository(session)
        self._app_settings = AppSettingsRepository(session)
        self._queries = QueryRepository(session)
        self._audit = AuditService(session)
        self._configs = ServiceConfigService(session, settings)

    async def start(
        self,
        project_id: int,
        *,
        actor: Actor,
        payload: CompetitorDiscoveryStart | None = None,
    ) -> CompetitorDiscoveryRead:
        """Create a pending discovery and dispatch it."""
        options = payload or CompetitorDiscoveryStart()
        project = await self._require_project(project_id)
        if options.mode is DiscoveryMode.SEMRUSH:
            await self._require_semrush_available(project, options.query)
        else:
            await self._require_own_domain(project)
        active = await self._discoveries.active(project_id)
        if active is not None:
            message = "Поиск конкурентов уже выполняется"
            raise Conflict(message, code="discovery_in_progress", details={"discovery_id": active.id})
        discovery = CompetitorDiscovery(
            project_id=project_id,
            status=DiscoveryStatus.PENDING,
            mode=options.mode.value,
            source_statuses={},
            stats={
                "query": options.query,
                "include_keywords": options.include_keywords,
                "actor": actor.value,
            },
        )
        await self._discoveries.create(discovery)
        await self._audit.record(
            actor=actor,
            action="competitor.discover",
            entity="project",
            entity_id=project_id,
            payload={"discovery_id": discovery.id, "mode": options.mode.value},
        )
        await self._session.commit()
        if self._dispatcher is None:
            from research_panel.services.dispatch import build_dispatcher

            dispatcher = build_dispatcher(self._settings)
        else:
            dispatcher = self._dispatcher
        await dispatcher.dispatch_competitor_discovery(discovery.id)
        return CompetitorDiscoveryRead.model_validate(discovery)

    async def recalibrate(self, project_id: int, *, actor: Actor) -> CompetitorDiscoveryDetail:
        """Rescore pending candidates of the latest discovery without providers."""
        project = await self._require_project(project_id)
        discovery = await self._discoveries.latest(project_id)
        if discovery is None:
            message = "Автоматический поиск конкурентов ещё не запускался"
            raise NotFound(message)
        row = await self._app_settings.get()
        competitors = await self._competitors.list_by_project(project_id)
        manual_domains = {
            item.domain for item in competitors if item.source is CompetitorSource.MANUAL and item.domain
        }
        candidates = await self._candidates.list_by_project(project_id)
        calibration = self._calibration(
            candidates=candidates,
            manual_domains=manual_domains,
            row=row,
            project=project,
        )
        history = _history(candidates, manual_domains)
        pending = [
            item
            for item in candidates
            if item.discovery_id == discovery.id and item.status is CandidateStatus.PENDING
        ]
        for candidate in pending:
            score, reason = rescore(
                candidate.signals,
                calibration=calibration,
                history=history,
                base_reason=candidate.reason,
            )
            candidate.score = score
            candidate.reason = reason
        discovery.calibration = calibration.payload()
        await self._audit.record(
            actor=actor,
            action="competitor.recalibrate",
            entity="project",
            entity_id=project_id,
            payload={"discovery_id": discovery.id, "candidates": len(pending)},
        )
        await self._session.commit()
        return await self._detail(discovery)

    async def latest(self, project_id: int) -> CompetitorDiscoveryDetail:
        """Return the latest discovery with candidates."""
        await self._require_project(project_id)
        discovery = await self._discoveries.latest(project_id)
        if discovery is None:
            message = "Автоматический поиск конкурентов ещё не запускался"
            raise NotFound(message)
        return await self._detail(discovery)

    async def get(self, project_id: int, discovery_id: int) -> CompetitorDiscoveryDetail:
        """Return one discovery with candidates."""
        await self._require_project(project_id)
        discovery = await self._discoveries.get(project_id, discovery_id)
        if discovery is None:
            message = "Запуск поиска конкурентов не найден"
            raise NotFound(message)
        return await self._detail(discovery)

    async def accept(
        self, project_id: int, candidate_ids: list[int], *, actor: Actor
    ) -> CompetitorBulkResult:
        """Accept pending candidates and add them to the competitor registry."""
        await self._require_project(project_id)
        candidates = await self._candidates.list_pending_by_ids(project_id, _unique_ids(candidate_ids))
        existing = await self._competitors.list_by_project(project_id)
        existing_domains = {row.domain for row in existing if row.is_valid}
        valid_count = sum(1 for row in existing if row.is_valid)
        pending: list[Competitor] = []
        duplicates: list[str] = []
        accepted: list[CompetitorCandidate] = []
        seen_domains = set(existing_domains)
        for candidate in candidates:
            if candidate.domain in seen_domains:
                duplicates.append(candidate.url)
                candidate.status = CandidateStatus.ACCEPTED
                accepted.append(candidate)
                continue
            seen_domains.add(candidate.domain)
            pending.append(
                Competitor(
                    project_id=project_id,
                    url=candidate.url,
                    domain=candidate.domain,
                    is_valid=True,
                    source=CompetitorSource.SERP,
                    score=candidate.score,
                    best_url=candidate.best_url,
                    discovered_at=datetime.now(tz=UTC),
                )
            )
            candidate.status = CandidateStatus.ACCEPTED
            accepted.append(candidate)
        if valid_count + len(pending) > MAX_COMPETITORS:
            message = (
                f"Не более {MAX_COMPETITORS} валидных конкурентов: "
                f"после добавления будет {valid_count + len(pending)}"
            )
            raise LimitExceeded(message)
        if pending:
            await self._competitors.create_many(pending)
        if accepted:
            await self._audit.record(
                actor=actor,
                action="competitor.accept",
                entity="project",
                entity_id=project_id,
                payload={"candidate_ids": [item.id for item in accepted], "added": len(pending)},
            )
        await self._session.commit()
        return CompetitorBulkResult(
            added=[CompetitorRead.model_validate(item) for item in pending],
            invalid=[],
            duplicates=duplicates,
            total=len(existing) + len(pending),
        )

    async def reject(
        self, project_id: int, candidate_ids: list[int], *, actor: Actor
    ) -> CandidateRejectResult:
        """Reject pending candidates so they are not offered again."""
        await self._require_project(project_id)
        candidates = await self._candidates.list_pending_by_ids(project_id, _unique_ids(candidate_ids))
        for candidate in candidates:
            candidate.status = CandidateStatus.REJECTED
        if candidates:
            await self._audit.record(
                actor=actor,
                action="competitor.reject",
                entity="project",
                entity_id=project_id,
                payload={"candidate_ids": [item.id for item in candidates], "rejected": len(candidates)},
            )
        await self._session.commit()
        return CandidateRejectResult(rejected=len(candidates))

    async def execute(self, discovery_id: int) -> None:
        """Run a discovery in a worker; repeated calls are harmless."""
        discovery = await self._discoveries.get_by_id(discovery_id)
        if discovery is None:
            logger.warning("competitor discovery %s not found", discovery_id)
            return
        if discovery.status in (DiscoveryStatus.SUCCESS, DiscoveryStatus.PARTIAL, DiscoveryStatus.ERROR):
            return
        project = await self._projects.get(discovery.project_id)
        if project is None:
            discovery.status = DiscoveryStatus.ERROR
            discovery.error = "Проект не найден"
            discovery.finished_at = datetime.now(tz=UTC)
            await self._session.commit()
            return
        discovery.status = DiscoveryStatus.RUNNING
        discovery.started_at = datetime.now(tz=UTC)
        await self._session.commit()
        try:
            await self._execute(discovery, project)
        except DomainError as error:
            discovery.status = DiscoveryStatus.ERROR
            discovery.error = error.message
            discovery.finished_at = datetime.now(tz=UTC)
            await self._session.commit()
        except Exception as error:
            logger.exception("competitor discovery %s failed", discovery.id)
            discovery.status = DiscoveryStatus.ERROR
            discovery.error = f"Непредвиденная ошибка поиска конкурентов: {type(error).__name__}"
            discovery.finished_at = datetime.now(tz=UTC)
            await self._session.commit()

    async def _execute(self, discovery: CompetitorDiscovery, project: Project) -> None:
        mode = _discovery_mode(discovery)
        params = discovery.stats or {}
        requested_query = _clean_query(params.get("query"))
        include_keywords = bool(params.get("include_keywords", True))
        actor = _actor_from_params(params)
        region = resolve_region(project.region, project.city)
        queries = sorted(project.queries, key=lambda query: (query.position, query.id))
        own_domain = _own_domain_optional(project)
        if mode is DiscoveryMode.COMBINED:
            if not own_domain:
                raise ValidationFailed("Для поиска конкурентов задайте site_url проекта")
            if not queries:
                raise ValidationFailed("Для поиска конкурентов нужен хотя бы один ключевой запрос")
        snapshot = await self._snapshots.latest_by_project(project.id)
        row = await self._app_settings.get()
        keyword_limit = row.competitor_serp_keywords if row is not None else DEFAULT_COMPETITOR_SERP_KEYWORDS
        serp_keywords = _select_keywords(queries, snapshot, limit=keyword_limit) if queries else []
        if mode is DiscoveryMode.COMBINED and not serp_keywords:
            raise ValidationFailed("Не удалось выбрать ключевые запросы для поиска конкурентов")
        phrase_queries = _phrase_queries(
            mode,
            queries=queries,
            snapshot=snapshot,
            requested_query=requested_query,
            keyword_limit=keyword_limit,
        )
        excluded = _excluded_domains(row, project)
        provider_factory = self._provider_factory or ConfiguredProviderFactory(self._configs, self._settings)
        providers = await provider_factory.build(use_cache=True, project_id=project.id)
        configs = await self._configs.all()
        providers.restrict({service for service, config in configs.items() if config.enabled})
        source_statuses: dict[str, Any] = {}
        serpHits: list[SerpHit] = []
        serp_errors: list[str] = []
        keysso_domains: list[CompetitorDomain] = []
        semrush_domains: list[CompetitorDomain] = []
        query_hits: list[SerpHit] = []
        try:
            if mode is DiscoveryMode.COMBINED:
                serpHits, serp_errors, source_statuses["serpapi"] = await self._collect_serp(
                    project=project,
                    keywords=serp_keywords,
                    snapshot=snapshot,
                    providers=providers,
                    region=region,
                )
                keysso_domains, source_statuses["keysso"] = await self._collect_keysso(
                    providers, own_domain, region
                )
                semrush_domains, source_statuses["semrush"] = await self._collect_semrush_domains(
                    providers,
                    own_domain,
                    region,
                    project.device.value,
                )
            else:
                source_statuses["serpapi"] = {"status": "disabled", "items": 0}
                source_statuses["keysso"] = {"status": "disabled", "items": 0}
                if _semrush_provider(providers) is None:
                    message = "Модуль SemRush выключен или не настроен — включите его в разделе «Модули»"
                    raise ValidationFailed(
                        message,
                        code=MODULE_UNAVAILABLE,
                        details={"module": ServiceName.SEMRUSH.value},
                    )
                if own_domain:
                    semrush_domains, source_statuses["semrush"] = await self._collect_semrush_domains(
                        providers,
                        own_domain,
                        region,
                        project.device.value,
                    )
                else:
                    source_statuses["semrush"] = {"status": "disabled", "items": 0}
            query_hits, source_statuses["semrush_query"] = await self._collect_semrush_query(
                providers,
                phrase_queries,
                region,
                project.device.value,
            )
            portal_pages = (
                row.competitor_portal_pagesinindex
                if row is not None
                else DEFAULT_COMPETITOR_PORTAL_PAGESININDEX
            )
            portal_vis = row.competitor_portal_vis if row is not None else DEFAULT_COMPETITOR_PORTAL_VIS
            candidates = build_candidates(
                serp_hits=serpHits,
                provider_domains=[*keysso_domains, *semrush_domains],
                serp_keyword_count=len(serp_keywords) if mode is DiscoveryMode.COMBINED else 0,
                own_domain=own_domain or "",
                excluded_domains=excluded,
                portal_pagesinindex=portal_pages,
                portal_vis=portal_vis,
                query_hits=query_hits,
                query_keyword_count=len(phrase_queries),
            )
            backlinks_status, backlinks_stats = await self._collect_candidate_authority(
                project,
                providers,
                candidates,
            )
            source_statuses["semrush_backlinks"] = backlinks_status
            stats = await self._persist_candidates(
                discovery,
                candidates,
                row=row,
                excluded=excluded,
                project=project,
                source_statuses=source_statuses,
                mode=mode,
            )
            stats["semrush_backlinks"] = backlinks_stats
            if include_keywords:
                relevance_query = requested_query or _main_query_text(project) or phrase_queries[0]
                keywords_stats, keywords_status = await self._run_keywords(
                    project,
                    providers,
                    region,
                    actor=actor,
                    query=relevance_query,
                )
            else:
                remaining = max(0, MAX_QUERIES_PER_PROJECT - len(queries))
                keywords_stats = _keyword_stats("disabled", remaining=remaining, reason="not_requested")
                keywords_status = {"status": "skipped", "items": 0, "reason": "not_requested"}
            source_statuses["keywords"] = keywords_status
            stats["keywords"] = keywords_stats
            stats["query"] = requested_query
            stats["include_keywords"] = include_keywords
            discovery.status = _final_status(mode, source_statuses, len(candidates))
            discovery.source_statuses = source_statuses
            discovery.stats = stats
            discovery.error = _discovery_error(discovery.status, source_statuses)
            discovery.finished_at = datetime.now(tz=UTC)
            await self._session.commit()
        finally:
            await providers.aclose()

    async def _collect_serp(
        self,
        *,
        project: Project,
        keywords: list[str],
        snapshot: Any,
        providers: ProviderSet,
        region: Region,
    ) -> tuple[list[SerpHit], list[str], dict[str, Any]]:
        provider = _serp_provider(providers)
        if provider is None:
            return [], [], {"status": "disabled", "items": 0}
        skip = await self._cooldown_skip(providers, ServiceName.SERPAPI.value)
        if skip is not None:
            return [], [skip.message], _cooldown_status(skip)
        hits: list[SerpHit] = []
        errors: list[str] = []
        snapshot_query = ""
        snapshot_organic: list[SerpItem] = []
        if snapshot is not None and isinstance(snapshot.data, dict):
            params = snapshot.data.get("params") or {}
            snapshot_query = str(params.get("query") or "").casefold()
            raw_serp = snapshot.data.get("serp") or {}
            snapshot_organic = [
                SerpItem(
                    position=int(item.get("position") or 0),
                    url=str(item.get("url") or ""),
                    domain=str(item.get("domain") or extract_domain(str(item.get("url") or ""))),
                    title=str(item.get("title") or ""),
                    description=str(item.get("description") or ""),
                )
                for item in raw_serp.get("organic") or []
                if item.get("url")
            ]
        calls: list[tuple[str, Any]] = []
        raised: list[BaseException] = []
        for keyword in keywords:
            if keyword.casefold() == snapshot_query and snapshot_organic:
                hits.extend(_hits_from_serp(keyword, snapshot_organic))
            else:
                calls.append(
                    (
                        keyword,
                        provider.search(
                            keyword, engine=project.search_engine, region=region, device=project.device
                        ),
                    )
                )
        if calls:
            results = await asyncio.wait_for(
                asyncio.gather(*(call for _, call in calls), return_exceptions=True),
                timeout=SERP_TIMEOUT,
            )
            for (keyword, _), result in zip(calls, results, strict=True):
                if isinstance(result, BaseException):
                    errors.append(_safe_error(result))
                    raised.append(result)
                else:
                    hits.extend(_hits_from_serp(keyword, result.organic))
        for error in raised:
            await self._trip_cooldown(providers, ServiceName.SERPAPI.value, error)
        if errors:
            status = "error"
        elif hits:
            status = "success"
        else:
            status = "empty"
        return hits, errors, {"status": status, "items": len(hits)}

    async def _collect_keysso(
        self,
        providers: ProviderSet,
        own_domain: str | None,
        region: Region,
    ) -> tuple[list[CompetitorDomain], dict[str, Any]]:
        provider = _keysso_provider(providers)
        if provider is None:
            return [], {"status": "disabled", "items": 0}
        skip = await self._cooldown_skip(providers, ServiceName.KEYSSO.value)
        if skip is not None:
            return [], _cooldown_status(skip)
        try:
            domains = await provider.competitor_domains(
                own_domain or "",
                base=region.keysso_base,
                top=10,
                limit=KEYSSO_LIMIT,
            )
        except Exception as error:
            await self._trip_cooldown(providers, ServiceName.KEYSSO.value, error)
            return [], {"status": "error", "items": 0, "error": _safe_error(error)}
        return domains, {"status": "success" if domains else "empty", "items": len(domains)}

    async def _collect_semrush_domains(
        self,
        providers: ProviderSet,
        own_domain: str | None,
        region: Region,
        device: str = "desktop",
    ) -> tuple[list[CompetitorDomain], dict[str, Any]]:
        provider = _semrush_provider(providers)
        if provider is None:
            return [], {"status": "disabled", "items": 0}
        if not own_domain:
            return [], {"status": "disabled", "items": 0}
        skip = await self._cooldown_skip(providers, ServiceName.SEMRUSH.value)
        if skip is not None:
            return [], _cooldown_status(skip)
        try:
            domains = await provider.domain_organic_organic(
                own_domain,
                database=region.semrush_database,
                limit=SEMRUSH_LIMIT,
                device=device,
            )
        except Exception as error:
            await self._trip_cooldown(providers, ServiceName.SEMRUSH.value, error)
            return [], {"status": "error", "items": 0, "error": _safe_error(error)}
        return domains, {"status": "success" if domains else "empty", "items": len(domains)}

    async def _collect_candidate_authority(
        self,
        project: Project,
        providers: ProviderSet,
        candidates: list[Candidate],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if _semrush_provider(providers) is None:
            return (
                {"status": "disabled", "items": 0},
                {"status": "disabled", "candidates": 0, "enriched": 0},
            )
        top = sorted(candidates, key=lambda item: (-item.score, item.domain))[
            :SEMRUSH_BACKLINKS_CANDIDATES_LIMIT
        ]
        top = [item for item in top if item.domain]
        if not top:
            return (
                {"status": "skipped", "items": 0},
                {"status": "skipped", "candidates": 0, "enriched": 0},
            )
        skip = await self._cooldown_skip(providers, ServiceName.SEMRUSH.value)
        if skip is not None:
            return (
                _cooldown_status(skip),
                {"status": "error", "code": "cooldown", "candidates": len(top), "enriched": 0},
            )
        service = SemRushInsightsService(
            self._session,
            self._settings,
            provider_factory=self._provider_factory,
        )
        errors: list[str] = []
        enriched = 0
        for candidate in top:
            try:
                result = await service.get_domain_backlinks(
                    project.id,
                    domain=candidate.domain,
                    providers=providers,
                )
            except DomainError as error:
                if error.code == MODULE_UNAVAILABLE:
                    return (
                        {"status": "disabled", "items": 0},
                        {
                            "status": "disabled",
                            "candidates": len(top),
                            "enriched": enriched,
                        },
                    )
                errors.append(error.message[:300])
                code = error.details.get("code") if isinstance(error.details, Mapping) else None
                if code in {"cooldown", "auth", "quota", "spend_limit"}:
                    break
                continue
            has_data = any(
                value is not None for value in (result.score, result.domains_count, result.backlinks_count)
            )
            if not has_data:
                continue
            enriched += 1
            if result.score is not None:
                candidate.signals["backlinks_score"] = result.score
                candidate.signals["authority"] = min(max(result.score / 100.0, 0.0), 1.0)
                candidate.reason = authority_reason(candidate.reason, result.score)
            if result.domains_count is not None:
                candidate.signals["backlinks_domains"] = result.domains_count
            if result.backlinks_count is not None:
                candidate.signals["backlinks_count"] = result.backlinks_count
        status = "error" if errors else ("success" if enriched else "empty")
        source_status: dict[str, Any] = {"status": status, "items": enriched}
        stats: dict[str, Any] = {"status": status, "candidates": len(top), "enriched": enriched}
        if errors:
            source_status["error"] = errors[0]
            stats["error"] = errors[0]
        return source_status, stats

    async def _collect_semrush_query(
        self,
        providers: ProviderSet,
        phrases: list[str],
        region: Region,
        device: str = "desktop",
    ) -> tuple[list[SerpHit], dict[str, Any]]:
        provider = _semrush_provider(providers)
        if provider is None:
            return [], {"status": "disabled", "items": 0}
        if not phrases:
            return [], {"status": "empty", "items": 0}
        skip = await self._cooldown_skip(providers, ServiceName.SEMRUSH.value)
        if skip is not None:
            return [], _cooldown_status(skip)
        tasks = [
            provider.phrase_organic(
                phrase,
                database=region.semrush_database,
                limit=SEMRUSH_QUERY_ORGANIC_LIMIT,
                device=device,
            )
            for phrase in phrases
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        hits: list[SerpHit] = []
        errors: list[BaseException] = []
        for phrase, result in zip(phrases, results, strict=True):
            if isinstance(result, BaseException):
                errors.append(result)
                continue
            for row in result:
                domain = normalize_domain(row.domain)
                if not domain or row.position <= 0:
                    continue
                hits.append(
                    SerpHit(
                        keyword=phrase,
                        domain=domain,
                        position=row.position,
                        url=row.url or f"https://{domain}/",
                    )
                )
        for error in errors:
            await self._trip_cooldown(providers, ServiceName.SEMRUSH.value, error)
        selected = limit_query_hits(hits, limit=SEMRUSH_QUERY_CANDIDATES_LIMIT)
        domains = {hit.domain for hit in selected}
        if errors:
            return selected, {"status": "error", "items": len(domains), "error": _safe_error(errors[0])}
        return selected, {"status": "success" if selected else "empty", "items": len(domains)}

    async def _persist_candidates(
        self,
        discovery: CompetitorDiscovery,
        candidates: list[Candidate],
        *,
        row: Any,
        excluded: list[str],
        project: Project,
        source_statuses: dict[str, Any],
        mode: DiscoveryMode,
    ) -> dict[str, Any]:
        existing_candidates = {
            item.domain: item for item in await self._candidates.list_by_project(discovery.project_id)
        }
        existing_competitors = await self._competitors.list_by_project(discovery.project_id)
        by_domain = {row.domain: row for row in existing_competitors if row.domain}
        manual_domains = {
            item.domain
            for item in existing_competitors
            if item.source is CompetitorSource.MANUAL and item.domain
        }
        history = _history(list(existing_candidates.values()), manual_domains)
        calibration = self._calibration(
            candidates=list(existing_candidates.values()),
            manual_domains=manual_domains,
            row=row,
            project=project,
        )
        discovery.calibration = calibration.payload()
        valid_count = sum(1 for row in existing_competitors if row.is_valid)
        global_threshold = (
            row.competitor_autoadd_threshold if row is not None else DEFAULT_COMPETITOR_AUTOADD_THRESHOLD
        )
        configured_min_sources = (
            row.competitor_min_sources if row is not None else DEFAULT_COMPETITOR_MIN_SOURCES
        )
        alive_sources, failed_sources = _source_health(source_statuses)
        if mode is DiscoveryMode.SEMRUSH:
            threshold = calibration.threshold if calibration.active else global_threshold
            effective_min_sources = 1
            degraded_reason = f"источники с ошибкой: {', '.join(failed_sources)}" if failed_sources else None
            degraded = bool(failed_sources)
        else:
            effective_min_sources = max(1, min(configured_min_sources, len(alive_sources)))
            threshold = calibration.threshold if calibration.active else global_threshold
            single_source_downgrade = (
                effective_min_sources < configured_min_sources and effective_min_sources <= 1
            )
            if single_source_downgrade:
                threshold = min(threshold + SINGLE_SOURCE_THRESHOLD_BONUS, MAX_AUTOADD_THRESHOLD)
            degraded_reason = _degraded_reason(
                configured_min_sources=configured_min_sources,
                effective_min_sources=effective_min_sources,
                failed_sources=failed_sources,
                threshold=threshold,
                threshold_raised=single_source_downgrade,
            )
            degraded = degraded_reason is not None
        now = datetime.now(tz=UTC)
        auto_added = 0
        pending = 0
        rejected = 0
        for candidate in candidates:
            if candidate.domain in excluded:
                continue
            score, reason = rescore(
                candidate.signals,
                calibration=calibration,
                history=history,
                base_reason=candidate.reason,
            )
            candidate.score = score
            candidate.reason = reason
            existing = existing_candidates.get(candidate.domain)
            competitor = by_domain.get(candidate.domain)
            if existing is not None and existing.status is CandidateStatus.REJECTED:
                rejected += 1
                continue
            if competitor is not None and competitor.source is CompetitorSource.MANUAL:
                if existing is None:
                    candidate_row = CompetitorCandidate(
                        project_id=discovery.project_id,
                        discovery_id=discovery.id,
                        domain=candidate.domain,
                        url=candidate.url,
                        best_url=candidate.best_url,
                        score=candidate.score,
                        sources=candidate.sources,
                        signals=candidate.signals,
                        reason=candidate.reason,
                        status=CandidateStatus.ACCEPTED,
                    )
                    self._session.add(candidate_row)
                    await self._session.flush()
                    existing_candidates[candidate.domain] = candidate_row
                else:
                    existing.discovery_id = discovery.id
                    existing.score = candidate.score
                    existing.sources = candidate.sources
                    existing.signals = candidate.signals
                    existing.reason = candidate.reason
                    existing.status = CandidateStatus.ACCEPTED
                continue
            if competitor is not None:
                competitor.score = candidate.score
                competitor.best_url = candidate.best_url
                competitor.discovered_at = now
                if competitor.source is not CompetitorSource.MANUAL:
                    competitor.source = CompetitorSource.SERP
                if existing is not None:
                    existing.discovery_id = discovery.id
                    existing.score = candidate.score
                    existing.sources = candidate.sources
                    existing.signals = candidate.signals
                    existing.reason = candidate.reason
                continue
            if existing is not None:
                existing.discovery_id = discovery.id
                existing.score = candidate.score
                existing.sources = candidate.sources
                existing.signals = candidate.signals
                existing.reason = candidate.reason
                existing.best_url = candidate.best_url
                candidate_row = existing
            else:
                candidate_row = CompetitorCandidate(
                    project_id=discovery.project_id,
                    discovery_id=discovery.id,
                    domain=candidate.domain,
                    url=candidate.url,
                    best_url=candidate.best_url,
                    score=candidate.score,
                    sources=candidate.sources,
                    signals=candidate.signals,
                    reason=candidate.reason,
                    status=CandidateStatus.PENDING,
                )
                self._session.add(candidate_row)
                await self._session.flush()
                existing_candidates[candidate.domain] = candidate_row
            if (
                candidate_row.status is CandidateStatus.PENDING
                and candidate.score >= threshold
                and (mode is DiscoveryMode.SEMRUSH or len(candidate.sources) >= effective_min_sources)
                and valid_count < MAX_COMPETITORS
            ):
                competitor = Competitor(
                    project_id=discovery.project_id,
                    url=candidate.url,
                    domain=candidate.domain,
                    is_valid=True,
                    source=CompetitorSource.AUTO,
                    score=candidate.score,
                    best_url=candidate.best_url,
                    discovered_at=now,
                )
                self._session.add(competitor)
                await self._session.flush()
                by_domain[candidate.domain] = competitor
                valid_count += 1
                auto_added += 1
                candidate_row.status = CandidateStatus.AUTO_ADDED
            elif candidate_row.status is CandidateStatus.PENDING:
                pending += 1
        await self._session.flush()
        return {
            "candidates": len(candidates),
            "auto_added": auto_added,
            "suggestions": pending,
            "rejected_skipped": rejected,
            "valid_competitors": valid_count,
            "configured_min_sources": configured_min_sources,
            "effective_min_sources": effective_min_sources,
            "autoadd_threshold": threshold,
            "degraded": degraded,
            "degraded_reason": degraded_reason,
            "alive_sources": alive_sources,
            "failed_sources": failed_sources,
        }

    async def _run_keywords(
        self,
        project: Project,
        providers: ProviderSet,
        region: Region,
        *,
        actor: Actor,
        query: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        current_total = await self._queries.count_by_project(project.id)
        remaining_now = max(0, MAX_QUERIES_PER_PROJECT - current_total)
        if remaining_now == 0:
            return (
                _keyword_stats("skipped", remaining=0, reason="limit_reached"),
                {"status": "skipped", "items": 0, "reason": "limit_reached"},
            )
        competitors = await self._ordered_valid_competitors(project.id)
        if not competitors:
            return (
                _keyword_stats("skipped", remaining=remaining_now, reason="no_competitors"),
                {"status": "skipped", "items": 0, "reason": "no_competitors"},
            )
        route_entries = providers.for_capability(Capability.KEYWORDS)
        if not route_entries:
            stats = _keyword_stats("disabled", remaining=remaining_now, domains=len(competitors))
            return stats, {"status": "disabled", "items": 0}
        route: list[tuple[ServiceName, SemrushProviderProtocol | KeysProviderProtocol]] = []
        cooldown_notes: list[str] = []
        for manifest, provider in route_entries:
            if not isinstance(provider, (SemrushProviderProtocol, KeysProviderProtocol)):
                continue
            skip = await self._cooldown_skip(providers, manifest.id.value)
            if skip is not None:
                cooldown_notes.append(skip.message)
                continue
            route.append((manifest.id, provider))
        if not route:
            error = "; ".join(cooldown_notes) or "Нет активных модулей для ключевых слов"
            return (
                _keyword_stats("error", remaining=remaining_now, domains=len(competitors), error=error),
                {"status": "error", "items": 0, "error": error},
            )
        raw_rows, requests, call_errors = await self._collect_competitor_keywords(
            providers=providers,
            route=route,
            domains=[item.domain for item in competitors],
            region=region,
            limit=self._settings.keywords_per_domain,
            device=project.device.value,
        )
        await self._projects.get_for_update(project.id)
        current_queries = await self._queries.list_by_project(project.id)
        remaining = max(0, MAX_QUERIES_PER_PROJECT - len(current_queries))
        existing_keys = {_keyword_key(query.text) for query in current_queries}
        profile = build_query_profile(query)
        aggregate, duplicates, skipped_invalid, skipped_irrelevant = _aggregate_keywords(
            raw_rows,
            existing_keys,
            profile=profile,
        )
        ranked = sorted(
            aggregate.values(),
            key=lambda item: (
                -float(item["relevance"]),
                -int(item["volume"]),
                -len(item["domains"]),
                item["best_position"] is None,
                item["best_position"] or 0,
                str(item["text"]).casefold(),
                str(item["text"]),
            ),
        )
        candidates_count = len(ranked)
        chosen = ranked[:remaining]
        skipped_limit = len(ranked) - len(chosen)
        added = 0
        added_items: list[str] = []
        remaining_after = remaining
        errors = list(call_errors)
        if chosen:
            try:
                result = await QueryService(self._session).add_queries(
                    project.id,
                    [str(item["text"]) for item in chosen],
                    actor=actor,
                    split=False,
                    source="competitor_discovery",
                )
            except DomainError as error:
                errors.append(f"queries: {error.message}")
            else:
                added = len(result.added)
                added_items = [query.text for query in result.added]
                remaining_after = max(0, MAX_QUERIES_PER_PROJECT - result.total)
        if errors:
            status = "error"
            error_text = "; ".join(dict.fromkeys(errors))[:1000]
        elif not raw_rows:
            status = "empty"
            error_text = None
        else:
            status = "success"
            error_text = None
        stats = _keyword_stats(
            status,
            remaining=remaining_after,
            domains=len(competitors),
            requests=requests,
            candidates=candidates_count,
            added=added,
            duplicates=duplicates,
            skipped_limit=skipped_limit,
            skipped_invalid=skipped_invalid,
            skipped_irrelevant=skipped_irrelevant,
            added_items=added_items,
            error=error_text,
            reason="limit_reached" if remaining == 0 else None,
        )
        source = {"status": status, "items": added}
        if error_text is not None:
            source["error"] = error_text
        if remaining == 0:
            source["reason"] = "limit_reached"
        return stats, source

    async def _collect_competitor_keywords(
        self,
        *,
        providers: ProviderSet,
        route: list[tuple[ServiceName, SemrushProviderProtocol | KeysProviderProtocol]],
        domains: list[str],
        region: Region,
        limit: int,
        device: str = "desktop",
    ) -> tuple[list[tuple[str, DomainKeyword]], int, list[str]]:
        rows: list[tuple[str, DomainKeyword]] = []
        requests = 0
        errors: list[str] = []
        unavailable: set[str] = set()
        for domain in domains:
            for service, provider in route:
                source = service.value
                if source in unavailable:
                    continue
                requests += 1
                try:
                    if isinstance(provider, SemrushProviderProtocol):
                        keywords = await provider.domain_organic(
                            domain,
                            database=region.semrush_database,
                            limit=limit,
                            device=device,
                        )
                    else:
                        keywords = await provider.organic_keywords(
                            domain,
                            base=region.keysso_base,
                            limit=limit,
                        )
                except (ProviderError, DomainError) as error:
                    errors.append(f"{source}: {_safe_error(error)}")
                    if cooldown_seconds(error) is not None:
                        await self._trip_cooldown(providers, source, error)
                        unavailable.add(source)
                    continue
                rows.extend((domain, keyword) for keyword in keywords)
                break
        return rows, requests, errors

    async def _ordered_valid_competitors(self, project_id: int) -> list[Competitor]:
        competitors = [
            item
            for item in await self._competitors.list_by_project(project_id)
            if item.is_valid and item.domain
        ]
        competitors.sort(
            key=lambda item: (
                item.score is None,
                -(item.score or 0.0),
                item.id,
            )
        )
        return competitors[:MAX_COMPETITORS]

    async def _cooldown_skip(
        self,
        providers: ProviderSet,
        source: str,
    ) -> CooldownActive | None:
        cooldown = providers.cooldown
        if cooldown is None:
            return None
        state = await cooldown.active(source)
        if state is None:
            return None
        message = f"{source}: источник на паузе после ошибки ({state.message})"
        return CooldownActive(source, message)

    async def _trip_cooldown(self, providers: ProviderSet, source: str, error: BaseException) -> None:
        cooldown = providers.cooldown
        if cooldown is None:
            return
        seconds = cooldown_seconds(error)
        if seconds is None:
            return
        await cooldown.trip(
            source,
            cooldown_code(error),
            str(getattr(error, "message", error)),
            ttl=seconds,
        )

    def _calibration(
        self,
        *,
        candidates: Sequence[CompetitorCandidate],
        manual_domains: set[str],
        row: Any,
        project: Project,
    ) -> Calibration:
        enabled = (project.extra_features or {}).get("competitor_calibration") is not False
        global_threshold = (
            row.competitor_autoadd_threshold if row is not None else DEFAULT_COMPETITOR_AUTOADD_THRESHOLD
        )
        return calibrate(
            _history(candidates, manual_domains),
            global_threshold=global_threshold,
            enabled=enabled,
        )

    async def _detail(self, discovery: CompetitorDiscovery) -> CompetitorDiscoveryDetail:
        candidates = await self._candidates.list_by_discovery(discovery.id)
        base = CompetitorDiscoveryRead.model_validate(discovery)
        return CompetitorDiscoveryDetail(
            **base.model_dump(),
            candidates=[CompetitorCandidateRead.model_validate(item) for item in candidates],
        )

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project

    async def _require_own_domain(self, project: Project) -> str:
        domain = _own_domain_optional(project)
        if not domain:
            message = "Для поиска конкурентов задайте site_url проекта"
            raise ValidationFailed(message)
        return domain

    async def _require_semrush_available(self, project: Project, query: str | None) -> None:
        config = await self._configs.get(ServiceName.SEMRUSH)
        if not config.configured:
            message = "Модуль SemRush выключен или не настроен — включите его в разделе «Модули»"
            raise ValidationFailed(
                message,
                code=MODULE_UNAVAILABLE,
                details={"module": ServiceName.SEMRUSH.value},
            )
        if query is None and _main_query_text(project) is None:
            message = "Для поиска конкурентов укажите запрос или задайте главный запрос проекта"
            raise ValidationFailed(message)


def _history(
    candidates: Sequence[CompetitorCandidate],
    manual_domains: set[str],
) -> list[CalibrationHistory]:
    history: list[CalibrationHistory] = []
    for candidate in candidates:
        if candidate.domain in manual_domains:
            positive = True
        else:
            positive = candidate.status in (CandidateStatus.ACCEPTED, CandidateStatus.AUTO_ADDED)
        if positive or candidate.status is CandidateStatus.REJECTED:
            history.append(
                CalibrationHistory(
                    score=candidate.score,
                    signals=candidate.signals or {},
                    positive=positive,
                )
            )
    return history


def _unique_ids(values: list[int]) -> list[int]:
    return list(dict.fromkeys(values))


def _select_keywords(queries: list[Any], snapshot: Any, *, limit: int) -> list[str]:
    volumes: dict[str, int] = {}
    if snapshot is not None and isinstance(snapshot.data, dict):
        analysis = snapshot.data.get("analysis") or {}
        for item in analysis.get("keywords") or []:
            if item.get("keyword") and isinstance(item.get("volume"), int):
                volumes[str(item["keyword"]).casefold()] = int(item["volume"])
    known = sorted(
        (query for query in queries if query.text.casefold() in volumes),
        key=lambda query: (-volumes[query.text.casefold()], query.position, query.id),
    )
    unknown = [query for query in queries if query.text.casefold() not in volumes]
    return [query.text for query in (*known, *unknown)][: max(0, limit)]


def _main_query_text(project: Project) -> str | None:
    queries = sorted(project.queries, key=lambda query: (query.position, query.id))
    for query in queries:
        if query.is_main:
            return query.text
    if project.main_query_id is not None:
        for query in queries:
            if query.id == project.main_query_id:
                return query.text
    return queries[0].text if queries else None


def _phrase_queries(
    mode: DiscoveryMode,
    *,
    queries: list[Any],
    snapshot: Any,
    requested_query: str | None,
    keyword_limit: int,
) -> list[str]:
    primary = requested_query or _main_query_text_from_queries(queries)
    if mode is DiscoveryMode.SEMRUSH:
        if primary is None:
            raise ValidationFailed("Для поиска конкурентов укажите запрос или задайте главный запрос проекта")
        return [primary]
    limit = max(1, keyword_limit)
    selected = _select_keywords(queries, snapshot, limit=keyword_limit)
    phrases: list[str] = []
    for value in [*([primary] if primary else []), *selected]:
        normalized = " ".join(value.split())
        if not normalized:
            continue
        if normalized.casefold() in {item.casefold() for item in phrases}:
            continue
        phrases.append(normalized)
        if len(phrases) >= limit:
            break
    if not phrases:
        raise ValidationFailed("Не удалось выбрать ключевые запросы для поиска конкурентов")
    return phrases


def _main_query_text_from_queries(queries: list[Any]) -> str | None:
    ordered = sorted(queries, key=lambda query: (query.position, query.id))
    for query in ordered:
        if query.is_main:
            return str(query.text)
    return str(ordered[0].text) if ordered else None


def _own_domain_optional(project: Project) -> str | None:
    domain = project.site_domain or (extract_domain(project.site_url) if project.site_url else "")
    if not domain:
        return None
    return normalize_domain(domain)


def _excluded_domains(row: Any, project: Project) -> list[str]:
    values = (
        row.competitor_exclude_domains
        if row is not None and row.competitor_exclude_domains is not None
        else list(DEFAULT_COMPETITOR_EXCLUDE_DOMAINS)
    )
    raw_project_values = (project.extra_features or {}).get("competitor_exclude_domains") or []
    if isinstance(raw_project_values, str):
        project_values = [raw_project_values]
    elif isinstance(raw_project_values, list):
        project_values = raw_project_values
    else:
        project_values = []
    return [normalize_domain(str(item)) for item in [*values, *project_values] if str(item).strip()]


def _hits_from_serp(keyword: str, organic: list[SerpItem]) -> list[SerpHit]:
    return [
        SerpHit(keyword=keyword, domain=item.domain, position=item.position, url=item.url)
        for item in organic
        if item.domain and item.position > 0
    ]


def _safe_error(error: BaseException) -> str:
    message = getattr(error, "message", None) or str(error)
    return str(message)[:300]


def _cooldown_status(error: CooldownActive) -> dict[str, Any]:
    return {"status": "error", "items": 0, "error": error.message, "code": "cooldown"}


def _source_health(statuses: dict[str, Any]) -> tuple[list[str], list[str]]:
    alive: list[str] = []
    failed: list[str] = []
    for name in ("serpapi", "keysso"):
        item = statuses.get(name)
        if not isinstance(item, dict):
            continue
        if item.get("status") in ALIVE_SOURCE_STATUSES:
            alive.append(name)
        if item.get("status") == "error":
            failed.append(name)
    semrush_items = [
        item for name in ("semrush", "semrush_query") if isinstance((item := statuses.get(name)), dict)
    ]
    if semrush_items:
        if any(item.get("status") in ALIVE_SOURCE_STATUSES for item in semrush_items):
            alive.append("semrush")
        if any(item.get("status") == "error" for item in semrush_items):
            failed.append("semrush")
    return sorted(alive), sorted(failed)


def _degraded_reason(
    *,
    configured_min_sources: int,
    effective_min_sources: int,
    failed_sources: list[str],
    threshold: float,
    threshold_raised: bool,
) -> str | None:
    if effective_min_sources >= configured_min_sources and not failed_sources:
        return None
    parts: list[str] = []
    if failed_sources:
        parts.append(f"источники с ошибкой: {', '.join(failed_sources)}")
    if effective_min_sources < configured_min_sources:
        parts.append(
            f"минимум подтверждающих источников снижен с {configured_min_sources} до {effective_min_sources}"
        )
    if threshold_raised:
        parts.append(f"порог авто-добавления поднят до {threshold:g}")
    return "; ".join(parts) if parts else None


def _has_error(statuses: dict[str, Any]) -> bool:
    return any(item.get("status") == "error" for item in statuses.values() if isinstance(item, dict))


def _final_status(
    mode: DiscoveryMode,
    statuses: dict[str, Any],
    candidate_count: int,
) -> DiscoveryStatus:
    errors = [
        name for name, item in statuses.items() if isinstance(item, dict) and item.get("status") == "error"
    ]
    if mode is DiscoveryMode.SEMRUSH:
        if not errors:
            return DiscoveryStatus.SUCCESS
        if candidate_count == 0 and any(name in {"semrush", "semrush_query"} for name in errors):
            return DiscoveryStatus.ERROR
        return DiscoveryStatus.PARTIAL
    return DiscoveryStatus.PARTIAL if errors else DiscoveryStatus.SUCCESS


def _discovery_error(status: DiscoveryStatus, statuses: dict[str, Any]) -> str | None:
    if status not in (DiscoveryStatus.PARTIAL, DiscoveryStatus.ERROR):
        return None
    parts: list[str] = []
    for name, item in statuses.items():
        if not isinstance(item, dict) or item.get("status") != "error":
            continue
        message = item.get("error")
        parts.append(f"{name}: {message}" if message else f"{name}: ошибка источника")
    return "; ".join(parts)[:1000] if parts else None


def _discovery_mode(discovery: CompetitorDiscovery) -> DiscoveryMode:
    try:
        return DiscoveryMode(discovery.mode)
    except ValueError:
        return DiscoveryMode.COMBINED


def _clean_query(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.split())
    return normalized or None


def _actor_from_params(params: dict[str, Any]) -> Actor:
    raw = params.get("actor")
    try:
        return Actor(str(raw)) if raw is not None else Actor.SYSTEM
    except ValueError:
        return Actor.SYSTEM


def _keyword_key(value: str) -> str:
    return " ".join(value.split()).casefold()


def _aggregate_keywords(
    rows: list[tuple[str, DomainKeyword]],
    existing_keys: set[str],
    *,
    profile: QueryRelevanceProfile,
) -> tuple[dict[str, dict[str, Any]], int, int, int]:
    aggregate: dict[str, dict[str, Any]] = {}
    seen_new: set[str] = set()
    duplicates = 0
    invalid = 0
    irrelevant = 0
    for domain, row in rows:
        normalized = " ".join(str(row.keyword).split())
        if not normalized or len(normalized) > MAX_QUERY_LENGTH:
            invalid += 1
            continue
        score = relevance_score(normalized, "", profile=profile)
        if score <= 0.0:
            irrelevant += 1
            continue
        key = normalized.casefold()
        if key in existing_keys:
            duplicates += 1
            continue
        if key in seen_new:
            duplicates += 1
        else:
            seen_new.add(key)
        entry = aggregate.get(key)
        if entry is None:
            entry = {
                "text": normalized,
                "volume": 0,
                "domains": set(),
                "relevance": 0.0,
                "best_position": None,
            }
            aggregate[key] = entry
        entry["relevance"] = max(float(entry["relevance"]), score)
        volume = row.volume or 0
        if volume > 0:
            entry["volume"] = int(entry["volume"]) + volume
        position = row.position if row.position and row.position > 0 else None
        if position is not None:
            current = entry["best_position"]
            if current is None or position < int(current):
                entry["best_position"] = position
        domains = entry["domains"]
        if isinstance(domains, set):
            domains.add(domain)
    return aggregate, duplicates, invalid, irrelevant


def _keyword_stats(
    status: str,
    *,
    remaining: int,
    domains: int = 0,
    requests: int = 0,
    candidates: int = 0,
    added: int = 0,
    duplicates: int = 0,
    skipped_limit: int = 0,
    skipped_invalid: int = 0,
    skipped_irrelevant: int = 0,
    added_items: list[str] | None = None,
    reason: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "status": status,
        "domains": domains,
        "requests": requests,
        "candidates": candidates,
        "added": added,
        "duplicates": duplicates,
        "skipped_limit": skipped_limit,
        "skipped_invalid": skipped_invalid,
        "skipped_irrelevant": skipped_irrelevant,
        "remaining": remaining,
        "added_items": added_items or [],
    }
    if reason is not None:
        stats["reason"] = reason
    if error is not None:
        stats["error"] = error
    return stats


def _keysso_provider(providers: ProviderSet) -> KeysProviderProtocol | None:
    provider = providers.provider(ServiceName.KEYSSO)
    return provider if isinstance(provider, KeysProviderProtocol) else None


def _semrush_provider(providers: ProviderSet) -> SemrushProviderProtocol | None:
    provider = providers.provider(ServiceName.SEMRUSH)
    return provider if isinstance(provider, SemrushProviderProtocol) else None


def _serp_provider(providers: ProviderSet) -> SerpProviderProtocol | None:
    provider = providers.provider(ServiceName.SERPAPI)
    return provider if isinstance(provider, SerpProviderProtocol) else None
