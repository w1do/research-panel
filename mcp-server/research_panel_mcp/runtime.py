"""Dependencies shared by every tool module."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from research_panel.core.config import Settings
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.factory import Services, build_services

from research_panel_mcp.db import DatabaseProvider


@dataclass(frozen=True, slots=True)
class ToolRuntime:
    """Database, settings and dispatcher handed to the registered tools."""

    database: DatabaseProvider
    settings: Settings
    dispatcher: RunDispatcher

    @asynccontextmanager
    async def services(self) -> AsyncIterator[Services]:
        """Bind the domain services of the backend to one database session."""
        async with self.database.session() as session:
            yield build_services(session, self.settings, dispatcher=self.dispatcher)
