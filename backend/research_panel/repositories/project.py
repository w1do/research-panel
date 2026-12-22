"""Persistence of projects."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, func, select

from research_panel.models.project import Project
from research_panel.repositories.base import BaseRepository


class ProjectRepository(BaseRepository):
    """Queries and mutations of the ``projects`` table."""

    async def list(self) -> Sequence[Project]:
        result = await self._session.execute(select(Project).order_by(Project.id))
        return result.scalars().unique().all()

    async def get(self, project_id: int) -> Project | None:
        result = await self._session.execute(select(Project).where(Project.id == project_id))
        return result.scalar_one_or_none()

    async def get_for_update(self, project_id: int) -> Project | None:
        """Lock the project row until the current transaction ends."""
        result = await self._session.execute(
            select(Project).where(Project.id == project_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def reload(self, project_id: int) -> Project | None:
        """Re-read a project and its collections, overwriting cached state."""
        result = await self._session.execute(
            select(Project).where(Project.id == project_id).execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def list_monitoring_enabled(self) -> Sequence[Project]:
        result = await self._session.execute(
            select(Project).where(Project.monitoring_enabled.is_(True)).order_by(Project.id)
        )
        return result.scalars().unique().all()

    async def get_by_name(self, name: str) -> Project | None:
        result = await self._session.execute(
            select(Project).where(func.lower(Project.name) == name.casefold())
        )
        return result.scalar_one_or_none()

    async def create(self, project: Project) -> Project:
        self._session.add(project)
        await self.flush()
        return project

    async def delete(self, project: Project) -> None:
        await self._session.execute(delete(Project).where(Project.id == project.id))
        await self.flush()
