"""Persistence of LLM content briefs."""

from __future__ import annotations

from sqlalchemy import select

from research_panel.models.content_brief import ContentBrief
from research_panel.repositories.base import BaseRepository


class ContentBriefRepository(BaseRepository):
    """Queries and mutations of the ``content_briefs`` table."""

    async def create(self, brief: ContentBrief) -> ContentBrief:
        self._session.add(brief)
        await self.flush()
        return brief

    async def get(self, brief_id: int) -> ContentBrief | None:
        return await self._session.get(ContentBrief, brief_id)

    async def list_by_run(self, run_id: int) -> list[ContentBrief]:
        result = await self._session.execute(
            select(ContentBrief)
            .where(ContentBrief.run_id == run_id)
            .order_by(ContentBrief.created_at.desc(), ContentBrief.id.desc())
        )
        return list(result.scalars().all())
