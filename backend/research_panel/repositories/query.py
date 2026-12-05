"""Persistence of project key queries."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, func, select

from research_panel.models.query import KeyQuery
from research_panel.repositories.base import BaseRepository


class QueryRepository(BaseRepository):
    """Queries and mutations of the ``key_queries`` table."""

    async def list_by_project(self, project_id: int) -> Sequence[KeyQuery]:
        result = await self._session.execute(
            select(KeyQuery).where(KeyQuery.project_id == project_id).order_by(KeyQuery.position, KeyQuery.id)
        )
        return result.scalars().all()

    async def get(self, project_id: int, query_id: int) -> KeyQuery | None:
        result = await self._session.execute(
            select(KeyQuery).where(KeyQuery.project_id == project_id, KeyQuery.id == query_id)
        )
        return result.scalar_one_or_none()

    async def count_by_project(self, project_id: int) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(KeyQuery).where(KeyQuery.project_id == project_id)
        )
        return int(result.scalar_one())

    async def max_position(self, project_id: int) -> int:
        result = await self._session.execute(
            select(func.max(KeyQuery.position)).where(KeyQuery.project_id == project_id)
        )
        maximum = result.scalar_one()
        return int(maximum) if maximum is not None else -1

    async def find_by_text(self, project_id: int, text: str) -> KeyQuery | None:
        result = await self._session.execute(
            select(KeyQuery).where(
                KeyQuery.project_id == project_id,
                func.lower(KeyQuery.text) == text.casefold(),
            )
        )
        return result.scalar_one_or_none()

    async def create(self, query: KeyQuery) -> KeyQuery:
        self._session.add(query)
        await self.flush()
        return query

    async def delete(self, query: KeyQuery) -> None:
        await self._session.execute(delete(KeyQuery).where(KeyQuery.id == query.id))
        await self.flush()

    async def clear_main(self, project_id: int, *, keep_id: int | None = None) -> None:
        """Reset the main flag on every query of a project except ``keep_id``."""
        queries = await self.list_by_project(project_id)
        for query in queries:
            if keep_id is not None and query.id == keep_id:
                continue
            query.is_main = False
        await self.flush()
