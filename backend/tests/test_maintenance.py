"""Retention purge and stale run cleanup."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.app_settings import AppSettings
from research_panel.models.enums import Actor, RunKind, RunStatus
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.models.semrush import (
    DomainBacklink,
    DomainMetricMonthly,
    KeywordMetric,
    SemrushInsight,
)
from research_panel.models.snapshot import Snapshot
from research_panel.schemas.project import ProjectCreate
from research_panel.services.maintenance import STALE_ERROR, MaintenanceService
from research_panel.services.project import ProjectService
from tests.monitoring_data import domain_entry, insert_run, insert_snapshot, snapshot_data

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


async def create_project(database: Database, settings: Settings) -> tuple[int, list[int]]:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["запрос один", "запрос два"]),
            actor=Actor.UI,
        )
        return project.id, [query.id for query in project.queries]


async def test_purge_removes_old_runs_and_keeps_latest_success(
    database: Database,
    settings: Settings,
) -> None:
    project_id, query_ids = await create_project(database, settings)
    query_id = query_ids[0]
    old = NOW - timedelta(days=10)
    recent = NOW - timedelta(days=5)
    async with database.session() as session:
        session.add(AppSettings(retention_days=1))
        older_success = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            kind=RunKind.MONITORING,
            created_at=old,
            finished_at=old,
        )
        older_snapshot = await insert_snapshot(
            session,
            older_success,
            snapshot_data(competitors=[domain_entry("site1.ru", position=1)]),
            created_at=old,
        )
        session.add(
            Recommendation(
                run_id=older_success.id,
                project_id=project_id,
                query_id=query_id,
                model="test",
                prompt="prompt",
                status="success",
                payload={},
            )
        )
        latest_success = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            kind=RunKind.MONITORING,
            created_at=recent,
            finished_at=recent,
        )
        latest_snapshot = await insert_snapshot(
            session,
            latest_success,
            snapshot_data(competitors=[domain_entry("site1.ru", position=2)]),
            created_at=recent,
        )
        old_error = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.ERROR,
            kind=RunKind.MONITORING,
            created_at=NOW - timedelta(days=3),
            finished_at=NOW - timedelta(days=3),
        )
        error_snapshot = await insert_snapshot(
            session,
            old_error,
            snapshot_data(),
            created_at=NOW - timedelta(days=3),
        )
        fresh = await insert_run(
            session,
            project_id=project_id,
            query_id=query_ids[1],
            status=RunStatus.PARTIAL,
            kind=RunKind.MONITORING,
            created_at=NOW - timedelta(hours=1),
            finished_at=NOW - timedelta(hours=1),
        )
        fresh_snapshot = await insert_snapshot(
            session, fresh, snapshot_data(), created_at=NOW - timedelta(hours=1)
        )
        await session.commit()

    async with database.session() as session:
        deleted = await MaintenanceService(session, settings).purge_expired(NOW)

    assert deleted == 2
    async with database.session() as session:
        remaining_runs = {run.id for run in (await session.execute(select(Run))).scalars().all()}
        remaining_snapshots = {
            snapshot.id for snapshot in (await session.execute(select(Snapshot))).scalars().all()
        }
        recommendations = (await session.execute(select(Recommendation))).scalars().all()
    assert remaining_runs == {latest_success.id, fresh.id}
    assert remaining_snapshots == {latest_snapshot.id, fresh_snapshot.id}
    assert older_snapshot.id not in remaining_snapshots
    assert error_snapshot.id not in remaining_snapshots
    assert recommendations == []


async def test_purge_keeps_latest_per_each_query(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["один", "два"]),
            actor=Actor.UI,
        )
        project_id = project.id
        query_ids = [query.id for query in project.queries]

    async with database.session() as session:
        session.add(AppSettings(retention_days=1))
        for query_id in query_ids:
            old = await insert_run(
                session,
                project_id=project_id,
                query_id=query_id,
                status=RunStatus.SUCCESS,
                kind=RunKind.MONITORING,
                created_at=NOW - timedelta(days=30),
                finished_at=NOW - timedelta(days=30),
            )
            await insert_snapshot(session, old, snapshot_data(), created_at=NOW - timedelta(days=30))
        await session.commit()

    async with database.session() as session:
        deleted = await MaintenanceService(session, settings).purge_expired(NOW)
        runs = (await session.execute(select(Run))).scalars().all()

    assert deleted == 0
    assert {run.query_id for run in runs} == set(query_ids)


async def test_cleanup_cancels_stale_runs(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(database, settings)
    query_id = query_ids[0]
    async with database.session() as session:
        stale_running = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.RUNNING,
            kind=RunKind.RESEARCH,
            created_at=NOW - timedelta(hours=3),
            started_at=NOW - timedelta(hours=2),
        )
        stale_pending = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.PENDING,
            kind=RunKind.RESEARCH,
            created_at=NOW - timedelta(hours=2),
        )
        fresh_running = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.RUNNING,
            kind=RunKind.RESEARCH,
            created_at=NOW - timedelta(minutes=5),
            started_at=NOW - timedelta(minutes=5),
        )
        fresh_pending = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.PENDING,
            kind=RunKind.RESEARCH,
            created_at=NOW - timedelta(minutes=5),
        )
        await session.commit()

    async with database.session() as session:
        cancelled = await MaintenanceService(session, settings).cleanup_stale_runs(NOW)

    assert cancelled == 2
    async with database.session() as session:
        runs = {run.id: run for run in (await session.execute(select(Run))).scalars().all()}
    for run_id in (stale_running.id, stale_pending.id):
        assert runs[run_id].status is RunStatus.ERROR
        assert runs[run_id].error == STALE_ERROR
        assert runs[run_id].finished_at is not None
    assert runs[fresh_running.id].status is RunStatus.RUNNING
    assert runs[fresh_pending.id].status is RunStatus.PENDING


async def test_cleanup_uses_configured_thresholds(database: Database, settings: Settings) -> None:
    project_id, query_ids = await create_project(database, settings)
    query_id = query_ids[0]
    short_settings = settings.model_copy(update={"stale_running_minutes": 5, "stale_pending_minutes": 10})
    async with database.session() as session:
        running = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.RUNNING,
            created_at=NOW - timedelta(minutes=20),
            started_at=NOW - timedelta(minutes=10),
        )
        pending = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.PENDING,
            created_at=NOW - timedelta(minutes=20),
        )
        await session.commit()

    async with database.session() as session:
        cancelled = await MaintenanceService(session, short_settings).cleanup_stale_runs(NOW)

    assert cancelled == 2
    assert running.id and pending.id


async def test_purge_removes_stale_semrush_insights(database: Database, settings: Settings) -> None:
    project_id, _ = await create_project(database, settings)
    old = NOW - timedelta(days=30)
    fresh = NOW - timedelta(hours=1)
    async with database.session() as session:
        session.add(AppSettings(retention_days=7))
        session.add_all(
            [
                KeywordMetric(
                    project_id=project_id,
                    keyword="old",
                    keyword_norm="old",
                    month="2026-10",
                    fetched_at=old,
                ),
                KeywordMetric(
                    project_id=project_id,
                    keyword="new",
                    keyword_norm="new",
                    month="2026-12",
                    fetched_at=fresh,
                ),
                DomainMetricMonthly(
                    project_id=project_id,
                    domain="example.ru",
                    month="2026-10",
                    fetched_at=old,
                ),
                DomainMetricMonthly(
                    project_id=project_id,
                    domain="example.ru",
                    month="2026-12",
                    fetched_at=fresh,
                ),
                DomainBacklink(project_id=project_id, domain="old.ru", fetched_at=old),
                DomainBacklink(project_id=project_id, domain="fresh.ru", fetched_at=fresh),
                SemrushInsight(
                    project_id=project_id,
                    kind="gap",
                    subject="old.ru",
                    payload={"items": []},
                    fetched_at=old,
                ),
                SemrushInsight(
                    project_id=project_id,
                    kind="gap",
                    subject="fresh.ru",
                    payload={"items": []},
                    fetched_at=fresh,
                ),
            ]
        )
        await session.commit()

    async with database.session() as session:
        await MaintenanceService(session, settings).purge_expired(NOW)

    async with database.session() as session:
        keywords = (await session.execute(select(KeywordMetric))).scalars().all()
        domains = (await session.execute(select(DomainMetricMonthly))).scalars().all()
        backlinks = (await session.execute(select(DomainBacklink))).scalars().all()
        insights = (await session.execute(select(SemrushInsight))).scalars().all()

    assert [row.keyword for row in keywords] == ["new"]
    assert [row.month for row in domains] == ["2026-12"]
    assert [row.domain for row in backlinks] == ["fresh.ru"]
    assert [row.subject for row in insights] == ["fresh.ru"]
