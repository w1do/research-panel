"""Process-wide database handle shared by the MCP tools."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from research_panel.core.db import Database
from sqlalchemy.ext.asyncio import AsyncSession


class DatabaseProvider:
    """Owns the single :class:`Database` started by the application lifespan."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._database: Database | None = None

    async def start(self) -> None:
        """Create the engine pool when the server starts."""
        if self._database is None:
            self._database = Database.create(self._database_url)

    async def stop(self) -> None:
        """Release pooled connections when the server stops."""
        if self._database is not None:
            await self._database.dispose()
            self._database = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a session scoped to one tool call."""
        if self._database is None:
            message = "База данных не инициализирована: сервер запущен без lifespan"
            raise RuntimeError(message)
        async with self._database.session() as session:
            yield session
