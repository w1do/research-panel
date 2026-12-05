"""Celery tasks for research runs, recommendations and content briefs."""

from __future__ import annotations

import asyncio

from research_panel.core.config import Settings, get_settings
from research_panel.core.db import Database
from research_panel.providers.base import LlmClientProtocol
from research_panel.providers.registry import ProviderFactory
from research_panel.services.brief import BriefService
from research_panel.services.competitor_discovery_service import CompetitorDiscoveryService
from research_panel.services.recommendation import RecommendationService
from research_panel.services.research import ResearchService
from research_panel.tasks.celery_app import celery_app


@celery_app.task(name="research_panel.execute_run")  # type: ignore[untyped-decorator]
def execute_run(run_id: int) -> None:
    """Celery entry point for a research run."""
    run_research_task(run_id)


@celery_app.task(name="research_panel.generate_recommendation")  # type: ignore[untyped-decorator]
def generate_recommendation(run_id: int) -> None:
    """Celery entry point for a recommendation regeneration."""
    run_recommendation_task(run_id)


@celery_app.task(name="research_panel.generate_brief")  # type: ignore[untyped-decorator]
def generate_brief(brief_id: int) -> None:
    """Celery entry point for content brief generation."""
    run_brief_task(brief_id)


@celery_app.task(name="research_panel.discover_competitors")  # type: ignore[untyped-decorator]
def discover_competitors(discovery_id: int) -> None:
    """Celery entry point for automatic competitor discovery."""
    run_competitor_discovery_task(discovery_id)


def run_brief_task(
    brief_id: int,
    *,
    settings: Settings | None = None,
    llm: LlmClientProtocol | None = None,
) -> None:
    """Generate a content brief in a fresh event loop and database engine."""
    resolved = settings or get_settings()
    asyncio.run(_execute_brief(brief_id, resolved, llm))


def run_competitor_discovery_task(
    discovery_id: int,
    *,
    settings: Settings | None = None,
    provider_factory: ProviderFactory | None = None,
) -> None:
    """Run automatic competitor discovery in a fresh event loop."""
    resolved = settings or get_settings()
    asyncio.run(_execute_competitor_discovery(discovery_id, resolved, provider_factory))


def run_research_task(
    run_id: int,
    *,
    settings: Settings | None = None,
    provider_factory: ProviderFactory | None = None,
) -> None:
    """Execute a research run in a fresh event loop and database engine."""
    resolved = settings or get_settings()
    asyncio.run(_execute_research(run_id, resolved, provider_factory))


def run_recommendation_task(
    run_id: int,
    *,
    settings: Settings | None = None,
    llm: LlmClientProtocol | None = None,
) -> None:
    """Generate a recommendation in a fresh event loop and database engine."""
    resolved = settings or get_settings()
    asyncio.run(_execute_recommendation(run_id, resolved, llm))


async def _execute_brief(
    brief_id: int,
    settings: Settings,
    llm: LlmClientProtocol | None,
) -> None:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            await BriefService(session, settings).generate(brief_id, llm=llm)
    finally:
        await database.dispose()


async def _execute_research(
    run_id: int,
    settings: Settings,
    provider_factory: ProviderFactory | None,
) -> None:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            await ResearchService(
                session,
                settings,
                provider_factory=provider_factory,
            ).execute_run(run_id)
    finally:
        await database.dispose()


async def _execute_recommendation(
    run_id: int,
    settings: Settings,
    llm: LlmClientProtocol | None,
) -> None:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            await RecommendationService(session, settings).generate(run_id, llm=llm)
    finally:
        await database.dispose()


async def _execute_competitor_discovery(
    discovery_id: int,
    settings: Settings,
    provider_factory: ProviderFactory | None,
) -> None:
    database = Database.create(settings.database_url, use_null_pool=True)
    try:
        async with database.session() as session:
            await CompetitorDiscoveryService(
                session,
                settings,
                provider_factory=provider_factory,
            ).execute(discovery_id)
    finally:
        await database.dispose()
