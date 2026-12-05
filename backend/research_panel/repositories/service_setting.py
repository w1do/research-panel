"""Persistence of service settings."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select

from research_panel.models.enums import ServiceName
from research_panel.models.service_setting import ServiceSetting
from research_panel.repositories.base import BaseRepository


class ServiceSettingRepository(BaseRepository):
    """Queries of the ``service_settings`` table."""

    async def get_by_service(self, service: ServiceName) -> ServiceSetting | None:
        result = await self._session.execute(select(ServiceSetting).where(ServiceSetting.service == service))
        return result.scalar_one_or_none()

    async def list_all(self) -> list[ServiceSetting]:
        result = await self._session.execute(select(ServiceSetting).order_by(ServiceSetting.id))
        return list(result.scalars().all())

    async def configured_services(self, services: Sequence[ServiceName]) -> set[ServiceName]:
        """Return services that are enabled and have a stored key."""
        result = await self._session.execute(
            select(ServiceSetting.service).where(
                ServiceSetting.service.in_(services),
                ServiceSetting.enabled.is_(True),
                ServiceSetting.api_key_encrypted.is_not(None),
            )
        )
        return set(result.scalars().all())
