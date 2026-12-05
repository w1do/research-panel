"""Persistence of research runs."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from research_panel.models.enums import RunKind, RunStatus, TriggeredBy
from research_panel.models.query import KeyQuery
from research_panel.models.run import Run
from research_panel.repositories.base import BaseRepository

RunWithQuery = tuple[Run, str | None]


class RunRepository(BaseRepository):
    """Queries and mutations of the ``runs`` table."""

    async def create(self, run: Run) -> Run:
        self._session.add(run)
        await self.flush()
        return run

    async def get(self, run_id: int) -> Run | None:
        result = await self._session.execute(select(Run).where(Run.id == run_id))
        return result.scalar_one_or_none()

    async def get_with_query(self, run_id: int) -> RunWithQuery | None:
        result = await self._session.execute(
            select(Run, KeyQuery.text)
            .outerjoin(KeyQuery, Run.query_id == KeyQuery.id)
            .where(Run.id == run_id)
        )
        row = result.one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def list_by_project(
        self,
        project_id: int,
        *,
        kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[RunWithQuery]:
        query = (
            select(Run, KeyQuery.text)
            .outerjoin(KeyQuery, Run.query_id == KeyQuery.id)
            .where(Run.project_id == project_id)
            .order_by(Run.created_at.desc(), Run.id.desc())
            .limit(limit)
            .offset(offset)
        )
        if kind is not None:
            query = query.where(Run.kind == kind)
        result = await self._session.execute(query)
        return [(row[0], row[1]) for row in result.all()]

    async def latest_by_project(self, project_id: int) -> RunWithQuery | None:
        result = await self._session.execute(
            select(Run, KeyQuery.text)
            .outerjoin(KeyQuery, Run.query_id == KeyQuery.id)
            .where(Run.project_id == project_id)
            .order_by(Run.created_at.desc(), Run.id.desc())
            .limit(1)
        )
        row = result.one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def latest_by_projects(self, project_ids: Sequence[int]) -> dict[int, RunWithQuery]:
        if not project_ids:
            return {}
        result = await self._session.execute(
            select(Run, KeyQuery.text)
            .outerjoin(KeyQuery, Run.query_id == KeyQuery.id)
            .where(Run.project_id.in_(project_ids))
            .order_by(Run.project_id, Run.created_at.desc(), Run.id.desc())
            .ext(distinct_on(Run.project_id))
        )
        return {row[0].project_id: (row[0], row[1]) for row in result.all()}

    async def latest_by_query(
        self,
        project_id: int,
        query_id: int,
        *,
        kind: str | None = None,
    ) -> RunWithQuery | None:
        query = (
            select(Run, KeyQuery.text)
            .outerjoin(KeyQuery, Run.query_id == KeyQuery.id)
            .where(Run.project_id == project_id, Run.query_id == query_id)
            .order_by(Run.created_at.desc(), Run.id.desc())
            .limit(1)
        )
        if kind is not None:
            query = query.where(Run.kind == kind)
        result = await self._session.execute(query)
        row = result.one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def latest_monitoring(self, project_id: int) -> Run | None:
        result = await self._session.execute(
            select(Run)
            .where(Run.project_id == project_id, Run.kind == RunKind.MONITORING)
            .order_by(Run.created_at.desc(), Run.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def find_scheduled(
        self,
        project_id: int,
        query_id: int,
        *,
        since: datetime,
        until: datetime,
    ) -> Run | None:
        result = await self._session.execute(
            select(Run)
            .where(
                Run.project_id == project_id,
                Run.query_id == query_id,
                Run.kind == RunKind.MONITORING,
                Run.triggered_by == TriggeredBy.SCHEDULE,
                Run.created_at >= since,
                Run.created_at < until,
            )
            .order_by(Run.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def find_active(self, project_id: int, query_id: int) -> Run | None:
        result = await self._session.execute(
            select(Run)
            .where(
                Run.project_id == project_id,
                Run.query_id == query_id,
                Run.status.in_((RunStatus.PENDING, RunStatus.RUNNING)),
            )
            .order_by(Run.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def count_by_project(self, project_id: int) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Run).where(Run.project_id == project_id)
        )
        return int(result.scalar_one())
