"""Persistence of the audit trail."""

from __future__ import annotations

from research_panel.models.audit_log import AuditLog
from research_panel.repositories.base import BaseRepository


class AuditRepository(BaseRepository):
    """Appends records to the ``audit_log`` table."""

    async def add(self, entry: AuditLog) -> AuditLog:
        self._session.add(entry)
        await self.flush()
        return entry
