"""Celery monitoring tasks and beat schedule."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.app_settings import AppSettings
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor, RunStatus
from research_panel.models.run import Run
from research_panel.repositories.run import RunRepository
from research_panel.services.maintenance import STALE_ERROR
from research_panel.tasks.celery_app import celery_app
from research_panel.tasks.maintenance import (
    run_cleanup_stale_runs,
    run_purge_expired,
    run_schedule_monitoring,
)
from tests.fakes import RecordingDispatcher
from tests.monitoring_data import insert_run
from tests.scenario import prepare_project


def test_beat_schedule_contains_monitoring_tasks() -> None:
    schedule = celery_app.conf.beat_schedule

    assert set(schedule) == {"schedule-monitoring", "cleanup-stale-runs", "purge-expired"}
    monitoring = schedule["schedule-monitoring"]
    assert monitoring["task"] == "research_panel.schedule_monitoring"
    assert monitoring["schedule"].hour == {0}
    assert monitoring["schedule"].minute == {0}
    cleanup = schedule["cleanup-stale-runs"]
    assert cleanup["task"] == "research_panel.cleanup_stale_runs"
    assert cleanup["schedule"].minute == {0, 15, 30, 45}
    purge = schedule["purge-expired"]
    assert purge["task"] == "research_panel.purge_expired"
    assert purge["schedule"].hour == {3}
    assert purge["schedule"].minute == {30}
    assert celery_app.conf.timezone == os.environ.get("TZ", "Europe/Moscow")
    assert "research_panel.tasks.maintenance" in celery_app.conf.include
    assert "research_panel.tasks.research" in celery_app.conf.include


async def test_schedule_monitoring_task_creates_runs(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"monitoring_enabled": True},
    )
    dispatcher = RecordingDispatcher()

    summary = await asyncio.to_thread(
        run_schedule_monitoring,
        datetime.now(tz=UTC),
        settings=settings,
        dispatcher=dispatcher,
    )

    assert summary == {"created": 1, "skipped": 0, "failed": 0}
    assert len(dispatcher.runs) == 1
    async with database.session() as session:
        run = await RunRepository(session).get(dispatcher.runs[0])
        audit = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.action == "run.create",
                        AuditLog.actor == Actor.SYSTEM,
                    )
                )
            )
            .scalars()
            .all()
        )
    assert run is not None
    assert run.project_id == project_id
    assert run.kind.value == "monitoring"
    assert run.triggered_by.value == "schedule"
    assert audit


async def test_cleanup_task_cancels_stale_runs(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        await insert_run(
            session,
            project_id=project_id,
            status=RunStatus.RUNNING,
            created_at=now - timedelta(hours=3),
            started_at=now - timedelta(hours=2),
        )
        await session.commit()

    cancelled = await asyncio.to_thread(run_cleanup_stale_runs, now, settings=settings)

    assert cancelled == 1
    async with database.session() as session:
        runs = (await session.execute(select(Run))).scalars().all()
    assert runs[0].status is RunStatus.ERROR
    assert runs[0].error == STALE_ERROR


async def test_purge_task_removes_old_runs(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        session.add(AppSettings(retention_days=1))
        old = await insert_run(
            session,
            project_id=project_id,
            status=RunStatus.SUCCESS,
            created_at=now - timedelta(days=10),
            finished_at=now - timedelta(days=10),
        )
        old_id = old.id
        latest = await insert_run(
            session,
            project_id=project_id,
            status=RunStatus.SUCCESS,
            created_at=now - timedelta(hours=1),
            finished_at=now - timedelta(hours=1),
        )
        latest_id = latest.id
        await session.commit()

    deleted = await asyncio.to_thread(run_purge_expired, now, settings=settings)

    assert deleted == 1
    async with database.session() as session:
        remaining = {run.id for run in (await session.execute(select(Run))).scalars().all()}
    assert remaining == {latest_id}
    assert old_id not in remaining
