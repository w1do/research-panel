"""Persistence of project competitors."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, func, select

from research_panel.models.competitor import Competitor
from research_panel.repositories.base import BaseRepository


class CompetitorRepository(BaseRepository):
    """Queries and mutations of the ``competitors`` table."""

    async def list_by_project(self, project_id: int) -> Sequence[Competitor]:
        result = await self._session.execute(
            select(Competitor).where(Competitor.project_id == project_id).order_by(Competitor.id)
        )
        return result.scalars().all()

    async def get(self, project_id: int, competitor_id: int) -> Competitor | None:
        result = await self._session.execute(
            select(Competitor).where(
                Competitor.project_id == project_id,
                Competitor.id == competitor_id,
            )
        )
        return result.scalar_one_or_none()

    async def count_valid(self, project_id: int) -> int:
        result = await self._session.execute(
            select(func.count())
            .select_from(Competitor)
            .where(Competitor.project_id == project_id, Competitor.is_valid.is_(True))
        )
        return int(result.scalar_one())

    async def count_by_project(self, project_id: int) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Competitor).where(Competitor.project_id == project_id)
        )
        return int(result.scalar_one())

    async def existing_urls(self, project_id: int) -> set[str]:
        result = await self._session.execute(
            select(Competitor.url).where(Competitor.project_id == project_id)
        )
        return set(result.scalars().all())

    async def create_many(self, competitors: Sequence[Competitor]) -> Sequence[Competitor]:
        self._session.add_all(competitors)
        await self.flush()
        return competitors

    async def delete(self, competitor: Competitor) -> None:
        await self._session.execute(delete(Competitor).where(Competitor.id == competitor.id))
        await self.flush()
