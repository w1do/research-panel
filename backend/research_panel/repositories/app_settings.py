"""Persistence of global application settings."""

from __future__ import annotations

from sqlalchemy import select

from research_panel.models.app_settings import DEFAULT_RETENTION_DAYS, AppSettings
from research_panel.repositories.base import BaseRepository


class AppSettingsRepository(BaseRepository):
    """Reads the single-row global settings table."""

    async def get(self) -> AppSettings | None:
        """Return the single settings row if it exists."""
        result = await self._session.execute(select(AppSettings).order_by(AppSettings.id).limit(1))
        return result.scalar_one_or_none()

    async def get_retention_days(self) -> int:
        """Return the configured retention window in days."""
        result = await self._session.execute(
            select(AppSettings.retention_days).order_by(AppSettings.id).limit(1)
        )
        value = result.scalar_one_or_none()
        return int(value) if value is not None else DEFAULT_RETENTION_DAYS
