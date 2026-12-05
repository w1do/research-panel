"""Persistence of LLM recommendations."""

from __future__ import annotations

from sqlalchemy import func, select

from research_panel.models.enums import RecommendationStatus
from research_panel.models.recommendation import Recommendation
from research_panel.repositories.base import BaseRepository


class RecommendationRepository(BaseRepository):
    """Queries and mutations of the ``recommendations`` table."""

    async def create(self, recommendation: Recommendation) -> Recommendation:
        self._session.add(recommendation)
        await self.flush()
        return recommendation

    async def latest_by_run(self, run_id: int) -> Recommendation | None:
        result = await self._session.execute(
            select(Recommendation)
            .where(Recommendation.run_id == run_id)
            .order_by(Recommendation.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def count_by_run(self, run_id: int) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Recommendation).where(Recommendation.run_id == run_id)
        )
        return int(result.scalar_one())

    async def latest_successful_by_project(self, project_id: int) -> Recommendation | None:
        result = await self._session.execute(
            select(Recommendation)
            .where(
                Recommendation.project_id == project_id,
                Recommendation.status == RecommendationStatus.SUCCESS,
            )
            .order_by(Recommendation.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
