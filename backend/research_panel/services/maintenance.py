"""Retention and stale run maintenance."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.logging import get_logger
from research_panel.models.enums import RunStatus
from research_panel.models.run import Run
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.semrush import (
    DomainBacklinkRepository,
    DomainMetricRepository,
    KeywordMetricRepository,
    SemrushInsightRepository,
)

logger = get_logger(__name__)

FINISHED_STATUSES = (RunStatus.SUCCESS, RunStatus.PARTIAL, RunStatus.ERROR)
KEPT_STATUSES = (RunStatus.SUCCESS, RunStatus.PARTIAL)
STALE_ERROR = "Прогон прерван: превышено время выполнения"


class MaintenanceService:
    """Deletes expired history and cancels stuck runs."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._app_settings = AppSettingsRepository(session)

    async def purge_expired(self, now: datetime) -> int:
        """Delete finished runs older than the retention window."""
        retention_days = await self._app_settings.get_retention_days()
        threshold = now - timedelta(days=retention_days)
        keep_latest = (
            select(Run.id)
            .where(Run.status.in_(KEPT_STATUSES))
            .ext(distinct_on(Run.project_id, Run.query_id))
            .order_by(Run.project_id, Run.query_id, Run.created_at.desc(), Run.id.desc())
        )
        statement = (
            delete(Run)
            .where(
                Run.status.in_(FINISHED_STATUSES),
                func.coalesce(Run.finished_at, Run.created_at) < threshold,
                Run.id.not_in(keep_latest),
            )
            .execution_options(synchronize_session=False)
        )
        result = await self._session.execute(statement)
        await KeywordMetricRepository(self._session).delete_stale(threshold)
        await DomainMetricRepository(self._session).delete_stale(threshold)
        await DomainBacklinkRepository(self._session).delete_stale(threshold)
        await SemrushInsightRepository(self._session).delete_stale(threshold)
        await self._session.commit()
        deleted = int(cast(CursorResult[Any], result).rowcount or 0)
        logger.info(
            "retention purge removed %s runs older than %s days",
            deleted,
            retention_days,
        )
        return deleted

    async def cleanup_stale_runs(self, now: datetime) -> int:
        """Mark stuck pending and running runs as failed."""
        running_before = now - timedelta(minutes=self._settings.stale_running_minutes)
        pending_before = now - timedelta(minutes=self._settings.stale_pending_minutes)
        statement = (
            update(Run)
            .where(
                or_(
                    and_(
                        Run.status == RunStatus.RUNNING,
                        func.coalesce(Run.started_at, Run.created_at) < running_before,
                    ),
                    and_(
                        Run.status == RunStatus.PENDING,
                        Run.created_at < pending_before,
                    ),
                )
            )
            .values(
                status=RunStatus.ERROR,
                error=STALE_ERROR,
                finished_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        result = await self._session.execute(statement)
        await self._session.commit()
        cancelled = int(cast(CursorResult[Any], result).rowcount or 0)
        logger.info("stale run cleanup cancelled %s runs", cancelled)
        return cancelled
