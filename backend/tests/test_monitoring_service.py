"""Monitoring service: overview, series, manual runs and scheduler."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import ValidationFailed
from research_panel.models.enums import Actor, RunKind, RunStatus, ServiceName, TriggeredBy
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.project import ProjectCreate
from research_panel.schemas.research import ResearchRequest
from research_panel.services.monitoring import MonitoringService
from research_panel.services.project import ProjectService
from research_panel.services.recommendation import RecommendationService
from research_panel.services.research import ResearchService
from tests.conftest import add_service_setting
from tests.fakes import FakeFactory, FakeLlm, RecordingDispatcher
from tests.monitoring_data import domain_entry, insert_run, insert_snapshot, serp_item, snapshot_data
from tests.scenario import llm_payload, prepare_project, provider_set

TZ = ZoneInfo("Europe/Moscow")


async def create_project(
    database: Database,
    settings: Settings,
    *,
    queries: list[str] | None = None,
    **kwargs: Any,
) -> tuple[int, list[int]]:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(
                name=kwargs.pop("name", "Проект"), queries=queries or ["пластиковые окна"], **kwargs
            ),
            actor=Actor.UI,
        )
        return project.id, [query.id for query in project.queries]


async def configure_services(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(session, settings, ServiceName.SERPAPI, "serp-key")
        await add_service_setting(session, settings, ServiceName.KEYSSO, "keys-key")
        await add_service_setting(session, settings, ServiceName.SEMRUSH, "semrush-key")


def msk(day: int, hour: int, minute: int = 0, month: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=TZ).astimezone(UTC)


async def test_overview_returns_last_run_positions_and_summary(
    database: Database,
    settings: Settings,
) -> None:
    project_id, query_ids = await create_project(
        database,
        settings,
        monitoring_enabled=True,
        site_url="https://own.ru",
    )
    query_id = query_ids[0]
    async with database.session() as session:
        previous = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            created_at=msk(1, 10),
            finished_at=msk(1, 11),
        )
        await insert_snapshot(
            session,
            previous,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=3)],
                own=domain_entry("own.ru", position=8),
                serp=[serp_item("site1.ru", 3), serp_item("own.ru", 8)],
            ),
            created_at=msk(1, 10),
        )
        latest = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=msk(2, 0),
            finished_at=msk(2, 0, 5),
        )
        await insert_snapshot(
            session,
            latest,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=5)],
                own=domain_entry("own.ru", position=4),
                serp=[serp_item("site1.ru", 5), serp_item("own.ru", 4)],
            ),
            created_at=msk(2, 0),
        )
        await session.commit()

    async with database.session() as session:
        overview = await MonitoringService(session, settings).overview(project_id)
        stored = await SnapshotRepository(session).get_by_run(latest.id)

    assert overview.project_id == project_id
    assert overview.enabled is True
    assert overview.schedule == "00:00"
    assert overview.timezone == settings.tz
    assert overview.next_run_at is not None
    assert overview.last_run_at is not None
    query = overview.queries[0]
    assert query.query_id == query_id
    assert query.last_run is not None
    assert query.last_run.kind is RunKind.MONITORING
    assert query.own_position == 4
    assert query.own_position_delta == 4
    assert query.summary is not None
    assert query.summary.improved == 1
    assert query.summary.declined == 1
    assert stored is not None
    assert stored.diff is not None


async def test_overview_disabled_has_no_next_run(database: Database, settings: Settings) -> None:
    project_id, _ = await create_project(database, settings)

    async with database.session() as session:
        overview = await MonitoringService(session, settings).overview(project_id)

    assert overview.enabled is False
    assert overview.next_run_at is None
    assert overview.last_run_at is None


async def test_series_daily_aggregation_and_latest_snapshot(
    database: Database,
    settings: Settings,
) -> None:
    project_id, query_ids = await create_project(
        database,
        settings,
        monitoring_enabled=True,
        site_url="https://own.ru",
    )
    query_id = query_ids[0]
    async with database.session() as session:
        early = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=msk(1, 10),
            finished_at=msk(1, 10, 5),
        )
        await insert_snapshot(
            session,
            early,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=10, visibility=0.09)],
                own=domain_entry("own.ru", position=6, visibility=0.06),
            ),
            created_at=msk(1, 10),
        )
        late = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=msk(1, 18),
            finished_at=msk(1, 18, 5),
        )
        await insert_snapshot(
            session,
            late,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=2, visibility=0.24)],
                own=domain_entry("own.ru", position=4, visibility=0.13),
            ),
            created_at=msk(1, 18),
        )
        day2 = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=msk(2, 0),
            finished_at=msk(2, 0, 5),
        )
        await insert_snapshot(
            session,
            day2,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=4, visibility=0.13)],
                own=domain_entry("own.ru", position=2, visibility=0.24),
            ),
            created_at=msk(2, 0),
        )
        failed = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            status=RunStatus.ERROR,
            query_id=query_id,
            created_at=msk(3, 0),
            finished_at=msk(3, 0, 5),
        )
        await insert_snapshot(
            session,
            failed,
            snapshot_data(competitors=[domain_entry("site1.ru", position=1)]),
            created_at=msk(3, 0),
        )
        await session.commit()

    async with database.session() as session:
        series = await MonitoringService(session, settings).series(
            project_id,
            days=30,
            query_id=None,
            limit_domains=10,
            kind="all",
            now=msk(4, 12),
        )

    assert series.own_domain == "own.ru"
    assert series.domains[0] == "own.ru"
    points = {(point.date, point.domain): point for point in series.points}
    assert points[("2026-12-01", "site1.ru")].avg_position == 2.0
    assert points[("2026-12-01", "site1.ru")].visibility == 0.24
    assert points[("2026-12-01", "own.ru")].best_position == 4
    assert points[("2026-12-02", "own.ru")].avg_position == 2.0
    assert ("2026-12-03", "site1.ru") not in points


async def test_series_filters_by_query_and_kind(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(
        database,
        settings,
        queries=["запрос один", "запрос два"],
    )
    first, second = query_ids
    async with database.session() as session:
        research_run = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.RESEARCH,
            query_id=first,
            created_at=msk(1, 9),
            finished_at=msk(1, 9, 5),
        )
        await insert_snapshot(
            session,
            research_run,
            snapshot_data(competitors=[domain_entry("site1.ru", position=1, visibility=0.31)]),
            created_at=msk(1, 9),
        )
        monitoring_run = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=second,
            created_at=msk(1, 10),
            finished_at=msk(1, 10, 5),
        )
        await insert_snapshot(
            session,
            monitoring_run,
            snapshot_data(competitors=[domain_entry("site2.ru", position=3, visibility=0.18)]),
            created_at=msk(1, 10),
        )
        await session.commit()

    async with database.session() as session:
        monitoring_only = await MonitoringService(session, settings).series(
            project_id,
            days=30,
            query_id=None,
            limit_domains=10,
            kind="monitoring",
            now=msk(4, 12),
        )
        first_query = await MonitoringService(session, settings).series(
            project_id,
            days=30,
            query_id=first,
            limit_domains=10,
            kind="all",
            now=msk(4, 12),
        )
        limited = await MonitoringService(session, settings).series(
            project_id,
            days=30,
            query_id=None,
            limit_domains=1,
            kind="all",
            now=msk(4, 12),
        )

    monitoring_domains = {point.domain for point in monitoring_only.points}
    assert monitoring_domains == {"site2.ru"}
    assert {point.domain for point in first_query.points} == {"site1.ru"}
    assert len(limited.domains) == 1


async def test_series_uses_timezone_days(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(database, settings)
    query_id = query_ids[0]
    # 22:30 UTC is already the next day in Moscow.
    created = datetime(2026, 12, 1, 22, 30, tzinfo=UTC)
    async with database.session() as session:
        run = await insert_run(
            session,
            project_id=project_id,
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=created,
            finished_at=created,
        )
        await insert_snapshot(
            session,
            run,
            snapshot_data(competitors=[domain_entry("site1.ru", position=3)]),
            created_at=created,
        )
        await session.commit()

    async with database.session() as session:
        series = await MonitoringService(session, settings).series(
            project_id,
            days=30,
            query_id=None,
            limit_domains=10,
            kind="all",
            now=msk(3, 12),
        )

    assert [point.date for point in series.points] == ["2026-12-02"]


async def test_manual_start_creates_runs_and_skips_active(
    database: Database,
    settings: Settings,
) -> None:
    project_id, _ = await create_project(database, settings, queries=["один", "два"])
    await configure_services(database, settings)
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        service = MonitoringService(session, settings, dispatcher=dispatcher)
        result = await service.start_monitoring(
            project_id,
            query_ids=None,
            force_refresh=False,
            actor=Actor.UI,
        )

    assert len(result.runs) == 2
    assert result.skipped == []
    assert len(dispatcher.runs) == 2

    async with database.session() as session:
        service = MonitoringService(session, settings, dispatcher=dispatcher)
        second = await service.start_monitoring(
            project_id,
            query_ids=None,
            force_refresh=False,
            actor=Actor.UI,
        )

    assert second.runs == []
    assert len(second.skipped) == 2
    assert all(item.reason == "run_in_progress" for item in second.skipped)
    assert all(item.run_id is not None for item in second.skipped)


async def test_manual_start_validates_queries(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(database, settings)
    await configure_services(database, settings)

    async with database.session() as session:
        service = MonitoringService(session, settings)
        with pytest.raises(ValidationFailed):
            await service.start_monitoring(
                project_id,
                query_ids=[9999],
                force_refresh=False,
                actor=Actor.UI,
            )

    async with database.session() as session:
        await session.execute(delete(Run).where(Run.project_id == project_id))
        from research_panel.models.query import KeyQuery

        await session.execute(delete(KeyQuery).where(KeyQuery.project_id == project_id))
        await session.commit()
        service = MonitoringService(session, settings)
        with pytest.raises(ValidationFailed):
            await service.start_monitoring(
                project_id,
                query_ids=None,
                force_refresh=False,
                actor=Actor.UI,
            )

    assert query_ids


async def test_manual_start_requires_sources(database: Database, settings: Settings) -> None:
    project_id, _ = await create_project(database, settings)

    async with database.session() as session:
        service = MonitoringService(session, settings)
        with pytest.raises(ValidationFailed) as error:
            await service.start_monitoring(
                project_id,
                query_ids=None,
                force_refresh=False,
                actor=Actor.UI,
            )

    assert error.value.code == "sources_not_configured"


async def test_scheduler_only_takes_enabled_projects(
    database: Database,
    settings: Settings,
) -> None:
    await configure_services(database, settings)
    await create_project(database, settings, name="Без мониторинга")
    enabled_id, _ = await create_project(database, settings, name="С мониторингом", monitoring_enabled=True)
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        summary = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(
            datetime.now(tz=UTC)
        )

    assert summary.created == 1
    assert len(dispatcher.runs) == 1
    async with database.session() as session:
        runs = (await session.execute(select(Run).where(Run.project_id == enabled_id))).scalars().all()
    assert len(runs) == 1
    assert runs[0].kind is RunKind.MONITORING
    assert runs[0].triggered_by is TriggeredBy.SCHEDULE


async def test_scheduler_is_idempotent_within_day(database: Database, settings: Settings) -> None:
    project_id, _ = await create_project(database, settings, monitoring_enabled=True)
    await configure_services(database, settings)
    dispatcher = RecordingDispatcher()
    now = datetime.now(tz=UTC)

    async with database.session() as session:
        first = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(now)
        second = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(now)

    assert first.created == 1
    assert second.created == 0
    assert second.skipped == 1
    async with database.session() as session:
        runs = (await session.execute(select(Run).where(Run.project_id == project_id))).scalars().all()
    assert len(runs) == 1


async def test_scheduler_skips_active_runs(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(database, settings, monitoring_enabled=True)
    await configure_services(database, settings)
    async with database.session() as session:
        await insert_run(
            session,
            project_id=project_id,
            query_id=query_ids[0],
            status=RunStatus.PENDING,
            triggered_by=TriggeredBy.UI,
        )
        await session.commit()
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        summary = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(
            datetime.now(tz=UTC)
        )

    assert summary.created == 0
    assert summary.skipped == 1
    assert dispatcher.runs == []


async def test_scheduler_skips_project_without_sources(
    database: Database,
    settings: Settings,
) -> None:
    project_id, _ = await create_project(database, settings, monitoring_enabled=True)
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        summary = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(
            datetime.now(tz=UTC)
        )

    assert summary.created == 0
    assert summary.skipped == 1
    async with database.session() as session:
        runs = (await session.execute(select(Run).where(Run.project_id == project_id))).scalars().all()
    assert runs == []


async def test_scheduler_isolates_failures(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, query_ids = await create_project(database, settings, monitoring_enabled=True)
    await configure_services(database, settings)
    bad_query_id = query_ids[0]
    original = ResearchService.start_research

    async def flaky(self: ResearchService, *args: Any, **kwargs: Any) -> Any:
        request = args[1]
        if isinstance(request, ResearchRequest) and request.query_id == bad_query_id:
            raise RuntimeError("boom")
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(ResearchService, "start_research", flaky)
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        summary = await MonitoringService(session, settings, dispatcher=dispatcher).schedule_due(
            datetime.now(tz=UTC)
        )

    assert summary.created == 0
    assert summary.failed == 1


async def test_monitoring_run_skips_llm_and_stores_diff(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"monitoring_enabled": True},
    )
    providers, llm = provider_set()
    async with database.session() as session:
        service = ResearchService(
            session,
            settings,
            provider_factory=FakeFactory(providers),
        )
        summary = await service.start_research(
            project_id,
            ResearchRequest(),
            actor=Actor.UI,
            kind=RunKind.MONITORING,
        )
        await service.execute_run(summary.id)

    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(summary.id)
        recommendations = (await session.execute(select(Recommendation))).scalars().all()

    assert snapshot is not None
    assert snapshot.source_statuses["llm"]["status"] == "skipped"
    assert snapshot.source_statuses["llm"]["message"] == "LLM не вызывается для мониторинга"
    assert snapshot.diff is not None
    assert snapshot.diff["baseline"] is True
    assert recommendations == []
    assert llm.models == []


async def test_regeneration_updates_llm_status(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"monitoring_enabled": True},
    )
    providers, _ = provider_set()
    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        summary = await service.start_research(
            project_id,
            ResearchRequest(),
            actor=Actor.UI,
            kind=RunKind.MONITORING,
        )
        await service.execute_run(summary.id)

    llm = FakeLlm(payload=llm_payload())
    async with database.session() as session:
        await RecommendationService(session, settings).generate(summary.id, llm=llm)

    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(summary.id)

    assert snapshot is not None
    assert snapshot.source_statuses["llm"]["status"] == "success"
    assert snapshot.source_statuses["llm"]["items"] == 1


async def test_diff_finds_previous_snapshot_by_query_text(
    database: Database,
    settings: Settings,
) -> None:
    project_id, _ = await create_project(database, settings)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        previous = await insert_run(
            session,
            project_id=project_id,
            query_id=None,
            created_at=now - timedelta(days=1),
            finished_at=now - timedelta(days=1),
        )
        await insert_snapshot(
            session,
            previous,
            snapshot_data(query="запрос без id", competitors=[domain_entry("site1.ru", position=5)]),
            created_at=now - timedelta(days=1),
        )
        current = await insert_run(
            session,
            project_id=project_id,
            query_id=None,
            created_at=now,
            finished_at=now,
        )
        await insert_snapshot(
            session,
            current,
            snapshot_data(query="запрос без id", competitors=[domain_entry("site1.ru", position=3)]),
            created_at=now,
        )
        await session.commit()

    async with database.session() as session:
        diff = await MonitoringService(session, settings).diff(project_id, current.id)

    assert diff.baseline is False
    assert diff.previous_run_id == previous.id
    assert diff.query == "запрос без id"
    assert diff.summary.improved == 1
