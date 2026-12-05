"""Monitoring: scheduled runs, overview, daily series and snapshot diffs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import Conflict, NotFound, ValidationFailed
from research_panel.core.logging import get_logger
from research_panel.models.enums import Actor, RunKind, ServiceName, TriggeredBy
from research_panel.models.project import Project
from research_panel.models.query import KeyQuery
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.providers.registry import ProviderFactory
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.monitoring import (
    DiffSummary,
    MonitoringDiffPayload,
    MonitoringDiffRead,
    MonitoringOverview,
    MonitoringQueryOverview,
    MonitoringRunResult,
    MonitoringRunSkipped,
    MonitoringSeries,
    SeriesPoint,
)
from research_panel.schemas.research import ResearchRequest
from research_panel.schemas.run import RunSummary
from research_panel.services.diff import (
    DiffService,
    competitor_domains_from,
    own_domain_from,
)
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.research import ResearchService
from research_panel.services.run_views import to_run_summary
from research_panel.services.service_config import ServiceConfigService

logger = get_logger(__name__)

SCHEDULE_TIME = "00:00"
RESEARCH_SOURCES = (ServiceName.SERPAPI, ServiceName.KEYSSO, ServiceName.SEMRUSH)


@dataclass
class ScheduleSummary:
    """Outcome of a scheduled monitoring sweep."""

    created: int = 0
    skipped: int = 0
    failed: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"created": self.created, "skipped": self.skipped, "failed": self.failed}


class MonitoringService:
    """Daily monitoring workflows shared by API, Celery and MCP."""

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
        self._queries = QueryRepository(session)
        self._runs = RunRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._configs = ServiceConfigService(session, settings)
        self._diff = DiffService(session)

    async def schedule_due(self, now: datetime) -> ScheduleSummary:
        """Start monitoring runs for enabled projects, idempotently per day."""
        tz = ZoneInfo(self._settings.tz)
        day_start, day_end = _day_bounds(now, tz)
        summary = ScheduleSummary()
        configs = await self._configs.all()
        sources_configured = any(configs[source].configured for source in RESEARCH_SOURCES)
        research = ResearchService(
            self._session,
            self._settings,
            provider_factory=self._provider_factory,
            dispatcher=self._dispatcher,
        )
        projects = await self._projects.list_monitoring_enabled()
        for project in projects:
            if not sources_configured:
                logger.warning(
                    "monitoring skipped for project %s: no research sources configured",
                    project.id,
                )
                summary.skipped += 1
                continue
            try:
                queries = await self._queries.list_by_project(project.id)
            except Exception:  # noqa: BLE001 - one project must not stop the sweep
                logger.exception("monitoring failed to load queries of project %s", project.id)
                summary.failed += 1
                continue
            for query in queries:
                try:
                    await self._schedule_query(research, project, query, day_start, day_end, summary)
                except Exception:  # noqa: BLE001 - one query must not stop the sweep
                    logger.exception(
                        "monitoring failed for project %s query %s",
                        project.id,
                        query.id,
                    )
                    summary.failed += 1
        logger.info(
            "monitoring schedule finished: created=%s skipped=%s failed=%s",
            summary.created,
            summary.skipped,
            summary.failed,
        )
        return summary

    async def _schedule_query(
        self,
        research: ResearchService,
        project: Project,
        query: KeyQuery,
        day_start: datetime,
        day_end: datetime,
        summary: ScheduleSummary,
    ) -> None:
        active = await self._runs.find_active(project.id, query.id)
        if active is not None:
            summary.skipped += 1
            return
        scheduled = await self._runs.find_scheduled(
            project.id,
            query.id,
            since=day_start,
            until=day_end,
        )
        if scheduled is not None:
            summary.skipped += 1
            return
        try:
            await research.start_research(
                project.id,
                ResearchRequest(query_id=query.id),
                actor=Actor.SYSTEM,
                triggered_by=TriggeredBy.SCHEDULE,
                kind=RunKind.MONITORING,
            )
        except Conflict:
            summary.skipped += 1
            return
        except ValidationFailed as error:
            logger.warning(
                "monitoring skipped for project %s query %s: %s",
                project.id,
                query.id,
                error.message,
            )
            summary.skipped += 1
            return
        summary.created += 1

    async def start_monitoring(
        self,
        project_id: int,
        *,
        query_ids: list[int] | None,
        force_refresh: bool,
        actor: Actor,
        triggered_by: TriggeredBy = TriggeredBy.UI,
    ) -> MonitoringRunResult:
        """Start manual monitoring runs for the given or all project queries."""
        project = await self._require_project(project_id)
        queries = await self._queries.list_by_project(project.id)
        if not queries:
            message = "В проекте нет ключевых запросов"
            raise ValidationFailed(message)
        selected = list(queries)
        if query_ids is not None:
            known = {query.id: query for query in queries}
            unique_ids = list(dict.fromkeys(query_ids))
            missing = [query_id for query_id in unique_ids if query_id not in known]
            if missing:
                message = "Ключевой запрос не принадлежит проекту"
                raise ValidationFailed(message, details={"query_ids": missing})
            selected = [known[query_id] for query_id in unique_ids]
        research = ResearchService(
            self._session,
            self._settings,
            provider_factory=self._provider_factory,
            dispatcher=self._dispatcher,
        )
        await research.ensure_sources_configured()
        runs: list[RunSummary] = []
        skipped: list[MonitoringRunSkipped] = []
        for query in selected:
            try:
                summary = await research.start_research(
                    project.id,
                    ResearchRequest(query_id=query.id, force_refresh=force_refresh),
                    actor=actor,
                    triggered_by=triggered_by,
                    kind=RunKind.MONITORING,
                )
            except Conflict as error:
                skipped.append(
                    MonitoringRunSkipped(
                        query_id=query.id,
                        run_id=_conflict_run_id(error),
                    )
                )
                continue
            runs.append(summary)
        return MonitoringRunResult(runs=runs, skipped=skipped)

    async def overview(self, project_id: int) -> MonitoringOverview:
        """Return monitoring state for every project query."""
        project = await self._require_project(project_id)
        queries = await self._queries.list_by_project(project.id)
        last_monitoring = await self._runs.latest_monitoring(project.id)
        result: list[MonitoringQueryOverview] = []
        for query in queries:
            latest_run = await self._runs.latest_by_query(
                project.id,
                query.id,
                kind=RunKind.MONITORING.value,
            )
            recent = await self._snapshots.recent_for_query(project.id, query.id, limit=2)
            own_position = _own_position(recent[0][0].data) if recent else None
            previous_own = _own_position(recent[1][0].data) if len(recent) > 1 else None
            delta = (
                previous_own - own_position if previous_own is not None and own_position is not None else None
            )
            diff_summary = await self._summary_for(recent[0], query.text) if recent else None
            result.append(
                MonitoringQueryOverview(
                    query_id=query.id,
                    text=query.text,
                    is_main=query.is_main,
                    last_run=to_run_summary(*latest_run) if latest_run is not None else None,
                    own_position=own_position,
                    own_position_delta=delta,
                    summary=diff_summary,
                )
            )
        next_run_at = self._next_run_at() if project.monitoring_enabled else None
        return MonitoringOverview(
            project_id=project.id,
            enabled=project.monitoring_enabled,
            schedule=SCHEDULE_TIME,
            timezone=self._settings.tz,
            next_run_at=next_run_at,
            last_run_at=last_monitoring.created_at if last_monitoring is not None else None,
            queries=result,
        )

    async def series(
        self,
        project_id: int,
        *,
        days: int,
        query_id: int | None,
        limit_domains: int,
        kind: Literal["all", "monitoring"],
        now: datetime | None = None,
    ) -> MonitoringSeries:
        """Build daily aggregates of positions, visibility and keywords."""
        project = await self._require_project(project_id)
        if query_id is not None and await self._queries.get(project.id, query_id) is None:
            message = "Ключевой запрос не найден"
            raise NotFound(message)
        tz = ZoneInfo(self._settings.tz)
        today = (now or datetime.now(tz=UTC)).astimezone(tz).date()
        start_day = today - timedelta(days=days - 1)
        since = datetime.combine(start_day, time.min, tzinfo=tz).astimezone(UTC)
        rows = await self._snapshots.series(
            project.id,
            since=since,
            query_id=query_id,
            kind=RunKind.MONITORING.value if kind == "monitoring" else None,
        )
        latest_per_query: dict[tuple[str, int | None], tuple[Snapshot, Run]] = {}
        for snapshot, run in rows:
            day = snapshot.created_at.astimezone(tz).date().isoformat()
            latest_per_query[(day, run.query_id)] = (snapshot, run)

        aggregates: dict[tuple[str, str], dict[str, list[float]]] = {}
        for (day, _query_id), (snapshot, _) in latest_per_query.items():
            for domain, entry in _domain_entries(snapshot.data).items():
                stats = aggregates.setdefault(
                    (day, domain),
                    {"positions": [], "visibility": [], "keywords": [], "traffic": []},
                )
                position = _as_int(entry.get("position"))
                if position is not None:
                    stats["positions"].append(float(position))
                stats["visibility"].append(_as_float(entry.get("visibility")) or 0.0)
                stats["keywords"].append(float(_as_int(entry.get("keywords_count")) or 0))
                traffic = _as_float(entry.get("traffic"))
                if traffic is not None:
                    stats["traffic"].append(traffic)

        own_domain = project.site_domain if project.site_url else None
        visibility_by_domain: dict[str, list[float]] = {}
        for (_, domain), stats in aggregates.items():
            visibility_by_domain.setdefault(domain, []).extend(stats["visibility"])
        others = [domain for domain in visibility_by_domain if domain != own_domain]
        others.sort(
            key=lambda domain: (
                -_mean(visibility_by_domain[domain]),
                domain,
            )
        )
        domains: list[str] = []
        if own_domain:
            domains.append(own_domain)
        domains.extend(others[:limit_domains])

        points: list[SeriesPoint] = []
        for date_value in sorted({day for day, _ in aggregates}):
            for domain in domains:
                cell = aggregates.get((date_value, domain))
                if cell is None:
                    continue
                positions = cell["positions"]
                points.append(
                    SeriesPoint(
                        date=date_value,
                        domain=domain,
                        avg_position=(sum(positions) / len(positions)) if positions else None,
                        best_position=int(min(positions)) if positions else None,
                        visibility=_mean(cell["visibility"]),
                        keywords_count=int(max(cell["keywords"])) if cell["keywords"] else 0,
                        traffic=max(cell["traffic"]) if cell["traffic"] else None,
                        is_own=domain == own_domain,
                    )
                )
        return MonitoringSeries(
            project_id=project.id,
            days=days,
            query_id=query_id,
            own_domain=own_domain,
            domains=domains,
            points=points,
        )

    async def diff(self, project_id: int, run_id: int) -> MonitoringDiffRead:
        """Return the stored or freshly computed diff of a run snapshot."""
        found = await self._runs.get_with_query(run_id)
        if found is None:
            message = "Прогон не найден"
            raise NotFound(message)
        run, query_text = found
        if run.project_id != project_id:
            message = "Прогон не найден"
            raise NotFound(message)
        snapshot = await self._snapshots.get_by_run(run.id)
        if snapshot is None:
            message = "Снимок прогона не найден"
            raise Conflict(message, code="snapshot_not_found")
        query_text = query_text or _params_query(snapshot.data)
        project = await self._require_project(project_id)
        own_domain = own_domain_from(snapshot.data) or (project.site_domain if project.site_url else None)
        competitors = competitor_domains_from(snapshot.data)
        previous = await self._diff.previous(snapshot, run, query_text)
        payload = await self._diff.ensure(snapshot, run, query_text, own_domain, competitors)
        await self._session.commit()
        return MonitoringDiffRead(
            **payload.model_dump(),
            run_id=run.id,
            previous_run_id=previous[1].id if previous is not None else None,
            query_id=run.query_id,
            query=query_text,
            created_at=run.created_at,
            previous_created_at=previous[0].created_at if previous is not None else None,
        )

    async def _summary_for(
        self,
        snapshot_with_run: tuple[Snapshot, Run],
        query_text: str,
    ) -> DiffSummary:
        snapshot, run = snapshot_with_run
        own_domain = own_domain_from(snapshot.data)
        competitors = competitor_domains_from(snapshot.data)
        payload = await self._diff.ensure(snapshot, run, query_text, own_domain, competitors)
        await self._session.commit()
        return payload.summary

    def _next_run_at(self) -> datetime:
        tz = ZoneInfo(self._settings.tz)
        local = datetime.now(tz=tz)
        tomorrow = local.date() + timedelta(days=1)
        return datetime.combine(tomorrow, time(0, 0), tzinfo=tz)

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project


def _day_bounds(now: datetime, tz: ZoneInfo) -> tuple[datetime, datetime]:
    local = now.astimezone(tz)
    start_local = datetime.combine(local.date(), time.min, tzinfo=tz)
    end_local = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def _conflict_run_id(error: Conflict) -> int | None:
    if isinstance(error.details, dict):
        run_id = error.details.get("run_id")
        if isinstance(run_id, int):
            return run_id
    return None


def _domain_entries(data: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not isinstance(data, dict):
        return result
    for entry in data.get("competitors") or []:
        if isinstance(entry, dict) and entry.get("domain"):
            result[str(entry["domain"])] = entry
    own = data.get("own")
    if isinstance(own, dict) and own.get("domain"):
        result[str(own["domain"])] = own
    return result


def _params_query(data: Any) -> str | None:
    if not isinstance(data, dict):
        return None
    params = data.get("params")
    if not isinstance(params, dict):
        return None
    query = params.get("query")
    if isinstance(query, str) and query.strip():
        return query.strip()
    return None


def _own_position(data: Any) -> int | None:
    if not isinstance(data, dict):
        return None
    own = data.get("own")
    if not isinstance(own, dict):
        return None
    return _as_int(own.get("position"))


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "MonitoringService",
    "MonitoringDiffPayload",
    "ScheduleSummary",
    "SCHEDULE_TIME",
]
