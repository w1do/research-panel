"""Celery tasks for monitoring schedule, retention and stale cleanup."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import UTC, datetime

from research_panel.core.config import Settings, get_settings
from research_panel.core.db import Database
from research_panel.services.dispatch import CeleryDispatcher
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.maintenance import MaintenanceService
from research_panel.services.monitoring import MonitoringService
from research_panel.tasks.celery_app import celery_app


@celery_app.task(name="research_panel.schedule_monitoring")  # type: ignore[untyped-decorator]
def schedule_monitoring() -> dict[str, int]:
    """Start monitoring runs for enabled projects."""
    return run_schedule_monitoring()


@celery_app.task(name="research_panel.cleanup_stale_runs")  # type: ignore[untyped-decorator]
def cleanup_stale_runs() -> int:
    """Cancel stuck pending and running runs."""
    return run_cleanup_stale_runs()


@celery_app.task(name="research_panel.purge_expired")  # type: ignore[untyped-decorator]
def purge_expired() -> int:
    """Delete finished runs outside the retention window."""
    return run_purge_expired()


def run_schedule_monitoring(
    now: datetime | None = None,
    *,
    settings: Settings | None = None,
    dispatcher: RunDispatcher | None = None,
) -> dict[str, int]:
    """Synchronous task body with injectable dependencies."""
    resolved = settings or get_settings()
    moment = now or datetime.now(tz=UTC)
    run_dispatcher = dispatcher or CeleryDispatcher()
    return asyncio.run(_schedule(resolved, moment, run_dispatcher))


def run_cleanup_stale_runs(
    now: datetime | None = None,
    *,
    settings: Settings | None = None,
) -> int:
    """Synchronous stale cleanup task body."""
    resolved = settings or get_settings()
    moment = now or datetime.now(tz=UTC)
    return asyncio.run(_cleanup(resolved, moment))


def run_purge_expired(
    now: datetime | None = None,
    *,
    settings: Settings | None = None,
) -> int:
    """Synchronous retention task body."""
    resolved = settings or get_settings()
    moment = now or datetime.now(tz=UTC)
    return asyncio.run(_purge(resolved, moment))


async def _schedule(
    settings: Settings,
    now: datetime,
    dispatcher: RunDispatcher,
) -> dict[str, int]:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            service = MonitoringService(session, settings, dispatcher=dispatcher)
            summary = await service.schedule_due(now)
            return asdict(summary)
    finally:
        await database.dispose()


async def _cleanup(settings: Settings, now: datetime) -> int:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            return await MaintenanceService(session, settings).cleanup_stale_runs(now)
    finally:
        await database.dispose()


async def _purge(settings: Settings, now: datetime) -> int:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            return await MaintenanceService(session, settings).purge_expired(now)
    finally:
        await database.dispose()
