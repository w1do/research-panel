"""Persistence of run snapshots."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, or_, select

from research_panel.models.enums import RunStatus
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.repositories.base import BaseRepository


class SnapshotRepository(BaseRepository):
    """Queries and mutations of the ``snapshots`` table."""

    async def create(self, snapshot: Snapshot) -> Snapshot:
        self._session.add(snapshot)
        await self.flush()
        return snapshot

    async def get_by_run(self, run_id: int) -> Snapshot | None:
        result = await self._session.execute(
            select(Snapshot).where(Snapshot.run_id == run_id).order_by(Snapshot.id.desc()).limit(1)
        )
        return result.scalar_one_or_none()

    async def latest_by_project(self, project_id: int) -> Snapshot | None:
        result = await self._session.execute(
            select(Snapshot)
            .where(Snapshot.project_id == project_id)
            .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def previous_for(
        self,
        *,
        project_id: int,
        query_id: int | None,
        query_text: str | None,
        before_created_at: datetime,
        before_id: int,
    ) -> tuple[Snapshot, Run] | None:
        """Find the latest successful snapshot created before the given one."""
        statement = (
            select(Snapshot, Run)
            .join(Run, Snapshot.run_id == Run.id)
            .where(
                Snapshot.project_id == project_id,
                Run.status.in_((RunStatus.SUCCESS, RunStatus.PARTIAL)),
                or_(
                    Snapshot.created_at < before_created_at,
                    and_(Snapshot.created_at == before_created_at, Snapshot.id < before_id),
                ),
            )
            .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
            .limit(1)
        )
        if query_id is not None:
            statement = statement.where(Run.query_id == query_id)
        elif query_text:
            statement = statement.where(Snapshot.data["params"]["query"].astext == query_text)
        else:
            return None
        result = await self._session.execute(statement)
        row = result.one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def recent_for_query(
        self,
        project_id: int,
        query_id: int,
        *,
        limit: int = 2,
    ) -> list[tuple[Snapshot, Run]]:
        """Return recent snapshots of one query, newest first."""
        result = await self._session.execute(
            select(Snapshot, Run)
            .join(Run, Snapshot.run_id == Run.id)
            .where(Snapshot.project_id == project_id, Run.query_id == query_id)
            .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
            .limit(limit)
        )
        return [(row[0], row[1]) for row in result.all()]

    async def series(
        self,
        project_id: int,
        *,
        since: datetime,
        query_id: int | None = None,
        kind: str | None = None,
    ) -> list[tuple[Snapshot, Run]]:
        """Return snapshots of finished runs inside the window, oldest first."""
        statement = (
            select(Snapshot, Run)
            .join(Run, Snapshot.run_id == Run.id)
            .where(
                Snapshot.project_id == project_id,
                Snapshot.created_at >= since,
                Run.status.in_((RunStatus.SUCCESS, RunStatus.PARTIAL)),
            )
            .order_by(Snapshot.created_at.asc(), Snapshot.id.asc())
        )
        if query_id is not None:
            statement = statement.where(Run.query_id == query_id)
        if kind is not None:
            statement = statement.where(Run.kind == kind)
        result = await self._session.execute(statement)
        return [(row[0], row[1]) for row in result.all()]
