"""Run dispatchers: Celery in production, inline tasks in tests and dev."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.logging import get_logger
from research_panel.providers.registry import ProviderFactory
from research_panel.services.brief import BriefService
from research_panel.services.competitor_discovery_service import CompetitorDiscoveryService
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.recommendation import RecommendationService
from research_panel.services.research import ResearchService

logger = get_logger(__name__)

CELERY_RUN_TASK = "research_panel.execute_run"
CELERY_RECOMMENDATION_TASK = "research_panel.generate_recommendation"
CELERY_BRIEF_TASK = "research_panel.generate_brief"
CELERY_COMPETITOR_DISCOVERY_TASK = "research_panel.discover_competitors"


class CeleryDispatcher:
    """Sends task names to Celery without importing the task modules."""

    async def dispatch_run(self, run_id: int) -> None:
        await asyncio.to_thread(_send_task, CELERY_RUN_TASK, run_id)

    async def dispatch_recommendation(self, run_id: int) -> None:
        await asyncio.to_thread(_send_task, CELERY_RECOMMENDATION_TASK, run_id)

    async def dispatch_brief(self, brief_id: int) -> None:
        await asyncio.to_thread(_send_task, CELERY_BRIEF_TASK, brief_id)

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None:
        await asyncio.to_thread(_send_task, CELERY_COMPETITOR_DISCOVERY_TASK, discovery_id)


class InlineDispatcher:
    """Runs tasks as asyncio tasks inside the current process."""

    def __init__(
        self,
        settings: Settings,
        provider_factory: ProviderFactory | None = None,
    ) -> None:
        self._settings = settings
        self._provider_factory = provider_factory
        self._tasks: set[asyncio.Task[None]] = set()

    async def dispatch_run(self, run_id: int) -> None:
        self._spawn(self._execute_run(run_id))

    async def dispatch_recommendation(self, run_id: int) -> None:
        self._spawn(self._generate_recommendation(run_id))

    async def dispatch_brief(self, brief_id: int) -> None:
        self._spawn(self._generate_brief(brief_id))

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None:
        self._spawn(self._discover_competitors(discovery_id))

    async def _execute_run(self, run_id: int) -> None:
        database = Database.create(self._settings.database_url)
        try:
            async with database.session() as session:
                await ResearchService(
                    session,
                    self._settings,
                    provider_factory=self._provider_factory,
                ).execute_run(run_id)
        finally:
            await database.dispose()

    async def _generate_recommendation(self, run_id: int) -> None:
        database = Database.create(self._settings.database_url)
        try:
            async with database.session() as session:
                await RecommendationService(session, self._settings).generate(run_id)
        finally:
            await database.dispose()

    async def _generate_brief(self, brief_id: int) -> None:
        database = Database.create(self._settings.database_url)
        try:
            async with database.session() as session:
                await BriefService(session, self._settings).generate(brief_id)
        finally:
            await database.dispose()

    async def _discover_competitors(self, discovery_id: int) -> None:
        database = Database.create(self._settings.database_url)
        try:
            async with database.session() as session:
                await CompetitorDiscoveryService(
                    session,
                    self._settings,
                    provider_factory=self._provider_factory,
                ).execute(discovery_id)
        finally:
            await database.dispose()

    def _spawn(self, coroutine: Coroutine[object, object, None]) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._on_done)

    def _on_done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            logger.error("inline task failed: %s", error)


def _send_task(name: str, run_id: int) -> None:
    from research_panel.tasks.celery_app import celery_app

    celery_app.send_task(name, args=[run_id])


def build_dispatcher(settings: Settings) -> RunDispatcher:
    """Create the dispatcher for the configured task mode."""
    if settings.task_mode == "inline":
        return InlineDispatcher(settings)
    return CeleryDispatcher()
