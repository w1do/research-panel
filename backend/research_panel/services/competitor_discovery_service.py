"""Database orchestration of automatic competitor discovery."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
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
from research_panel.models.enums import Actor, CandidateStatus, CompetitorSource, DiscoveryStatus
from research_panel.models.project import Project
from research_panel.providers.base import CompetitorDomain, SerpItem, extract_domain
from research_panel.providers.registry import ConfiguredProviderFactory, ProviderFactory
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.competitor import CompetitorRepository
from research_panel.repositories.competitor_discovery import (
    CompetitorCandidateRepository,
    CompetitorDiscoveryRepository,
)
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.competitor import CompetitorBulkResult, CompetitorRead
from research_panel.schemas.competitor_discovery import (
    CandidateRejectResult,
    CompetitorCandidateRead,
    CompetitorDiscoveryDetail,
    CompetitorDiscoveryRead,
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
    SerpHit,
    build_candidates,
    normalize_domain,
)
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.regions import Region, resolve_region
from research_panel.services.rules import MAX_COMPETITORS
from research_panel.services.service_config import ServiceConfigService

logger = get_logger(__name__)

SERP_TIMEOUT = 90.0
KEYSSO_LIMIT = 50
SEMRUSH_LIMIT = 50
# Источник без ошибки отвечает данными или честным «пусто» — оба состояния живы.
ALIVE_SOURCE_STATUSES = frozenset({"success", "empty"})
# Один живой источник — более слабое подтверждение, чем два: вместо ослабления
# порога авто-добавления поднимаем его, чтобы не засорять реестр случайными доменами.
SINGLE_SOURCE_THRESHOLD_BONUS = 0.1
MAX_AUTOADD_THRESHOLD = 0.95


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
        self._audit = AuditService(session)
        self._configs = ServiceConfigService(session, settings)

    async def start(self, project_id: int, *, actor: Actor) -> CompetitorDiscoveryRead:
        """Create a pending discovery and dispatch it."""
        project = await self._require_project(project_id)
        await self._require_own_domain(project)
        active = await self._discoveries.active(project_id)
        if active is not None:
            message = "Поиск конкурентов уже выполняется"
            raise Conflict(message, code="discovery_in_progress", details={"discovery_id": active.id})
        discovery = CompetitorDiscovery(
            project_id=project_id,
            status=DiscoveryStatus.PENDING,
            source_statuses={},
            stats={},
        )
        await self._discoveries.create(discovery)
        await self._audit.record(
            actor=actor,
            action="competitor.discover",
            entity="project",
            entity_id=project_id,
            payload={"discovery_id": discovery.id},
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
        except Exception as error:  # noqa: BLE001 - task must persist a terminal state
            logger.exception("competitor discovery %s failed", discovery.id)
            discovery.status = DiscoveryStatus.ERROR
            discovery.error = f"Непредвиденная ошибка поиска конкурентов: {type(error).__name__}"
            discovery.finished_at = datetime.now(tz=UTC)
            await self._session.commit()

    async def _execute(self, discovery: CompetitorDiscovery, project: Project) -> None:
        own_domain = await self._require_own_domain(project)
        region = resolve_region(project.region, project.city)
        queries = list(project.queries)
        if not queries:
            raise ValidationFailed("Для поиска конкурентов нужен хотя бы один ключевой запрос")
        snapshot = await self._snapshots.latest_by_project(project.id)
        row = await self._app_settings.get()
        keyword_limit = row.competitor_serp_keywords if row is not None else DEFAULT_COMPETITOR_SERP_KEYWORDS
        keywords = _select_keywords(queries, snapshot, limit=keyword_limit)
        if not keywords:
            raise ValidationFailed("Не удалось выбрать ключевые запросы для поиска конкурентов")
        excluded = _excluded_domains(row, project)
        provider_factory = self._provider_factory or ConfiguredProviderFactory(self._configs, self._settings)
        providers = await provider_factory.build(use_cache=True, project_id=project.id)
        source_statuses: dict[str, Any] = {}
        serp_hits: list[SerpHit] = []
        serp_errors: list[str] = []
        try:
            serp_hits, serp_errors, serp_status = await self._collect_serp(
                project=project,
                keywords=keywords,
                snapshot=snapshot,
                providers=providers,
                region=region,
            )
            source_statuses["serpapi"] = serp_status
            keysso_domains: list[CompetitorDomain] = []
            if providers.keysso is None:
                source_statuses["keysso"] = {"status": "disabled", "items": 0}
            else:
                try:
                    keysso_domains = await providers.keysso.competitor_domains(
                        own_domain,
                        base=region.keysso_base,
                        top=10,
                        limit=KEYSSO_LIMIT,
                    )
                    source_statuses["keysso"] = {
                        "status": "success" if keysso_domains else "empty",
                        "items": len(keysso_domains),
                    }
                except Exception as error:  # noqa: BLE001 - providers are isolated
                    source_statuses["keysso"] = {"status": "error", "items": 0, "error": _safe_error(error)}
            semrush_domains: list[CompetitorDomain] = []
            if providers.semrush is None:
                source_statuses["semrush"] = {"status": "disabled", "items": 0}
            else:
                try:
                    semrush_domains = await providers.semrush.domain_organic_organic(
                        own_domain,
                        database=region.semrush_database,
                        limit=SEMRUSH_LIMIT,
                    )
                    source_statuses["semrush"] = {
                        "status": "success" if semrush_domains else "empty",
                        "items": len(semrush_domains),
                    }
                except Exception as error:  # noqa: BLE001 - providers are isolated
                    source_statuses["semrush"] = {"status": "error", "items": 0, "error": _safe_error(error)}
            portal_pages = (
                row.competitor_portal_pagesinindex
                if row is not None
                else DEFAULT_COMPETITOR_PORTAL_PAGESININDEX
            )
            portal_vis = row.competitor_portal_vis if row is not None else DEFAULT_COMPETITOR_PORTAL_VIS
            candidates = build_candidates(
                serp_hits=serp_hits,
                provider_domains=[*keysso_domains, *semrush_domains],
                serp_keyword_count=len(keywords),
                own_domain=own_domain,
                excluded_domains=excluded,
                portal_pagesinindex=portal_pages,
                portal_vis=portal_vis,
            )
            stats = await self._persist_candidates(
                discovery,
                candidates,
                row=row,
                excluded=excluded,
                project=project,
                source_statuses=source_statuses,
            )
            status = DiscoveryStatus.PARTIAL if _has_error(source_statuses) else DiscoveryStatus.SUCCESS
            discovery.status = status
            discovery.source_statuses = source_statuses
            discovery.stats = stats
            discovery.error = (
                "; ".join(serp_errors)[:1000] if serp_errors and status is DiscoveryStatus.PARTIAL else None
            )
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
        providers: Any,
        region: Region,
    ) -> tuple[list[SerpHit], list[str], dict[str, Any]]:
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
        provider = providers.serpapi
        calls: list[tuple[str, Any]] = []
        for keyword in keywords:
            if provider is not None:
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
            elif keyword.casefold() == snapshot_query and snapshot_organic:
                hits.extend(_hits_from_serp(keyword, snapshot_organic))
        if calls:
            results = await asyncio.wait_for(
                asyncio.gather(*(call for _, call in calls), return_exceptions=True),
                timeout=SERP_TIMEOUT,
            )
            for (keyword, _), result in zip(calls, results, strict=True):
                if isinstance(result, BaseException):
                    errors.append(_safe_error(result))
                else:
                    hits.extend(_hits_from_serp(keyword, result.organic))
        if provider is None:
            status = "success" if hits else "disabled"
        elif errors:
            status = "error"
        elif hits:
            status = "success"
        else:
            status = "empty"
        return hits, errors, {"status": status, "items": len(hits)}

    async def _persist_candidates(
        self,
        discovery: CompetitorDiscovery,
        candidates: list[Candidate],
        *,
        row: Any,
        excluded: list[str],
        project: Project,
        source_statuses: dict[str, Any],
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
                and len(candidate.sources) >= effective_min_sources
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
        domain = project.site_domain or (extract_domain(project.site_url) if project.site_url else "")
        if not domain:
            message = "Для поиска конкурентов задайте site_url проекта"
            raise ValidationFailed(message)
        return normalize_domain(domain)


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
    return [query.text for query in (*known, *unknown)][:limit]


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


def _source_health(statuses: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Split source statuses into sources that worked and sources that failed."""
    alive = sorted(
        name
        for name, item in statuses.items()
        if isinstance(item, dict) and item.get("status") in ALIVE_SOURCE_STATUSES
    )
    failed = sorted(
        name for name, item in statuses.items() if isinstance(item, dict) and item.get("status") == "error"
    )
    return alive, failed


def _degraded_reason(
    *,
    configured_min_sources: int,
    effective_min_sources: int,
    failed_sources: list[str],
    threshold: float,
    threshold_raised: bool,
) -> str | None:
    """Explain why the run works with fewer sources or a higher threshold."""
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
