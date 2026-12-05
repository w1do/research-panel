"""Common repository plumbing."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class BaseRepository:
    """Holds the session shared by repositories of one unit of work."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def flush(self) -> None:
        """Send pending changes to the database inside the current transaction."""
        await self._session.flush()
