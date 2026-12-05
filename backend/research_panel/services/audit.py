"""Audit trail helper used by write operations."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor
from research_panel.repositories.audit import AuditRepository


class AuditService:
    """Records mutations performed through the API or MCP."""

    def __init__(self, session: AsyncSession) -> None:
        self._audit = AuditRepository(session)

    async def record(
        self,
        *,
        actor: Actor,
        action: str,
        entity: str,
        entity_id: int | None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Append an entry inside the current transaction."""
        entry = AuditLog(
            actor=actor,
            action=action,
            entity=entity,
            entity_id=entity_id,
            payload=payload or {},
        )
        await self._audit.add(entry)
