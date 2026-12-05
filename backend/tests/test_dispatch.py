"""Run dispatchers."""

from __future__ import annotations

import asyncio

import pytest

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import Actor, RunStatus
from research_panel.repositories.run import RunRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.services.dispatch import CeleryDispatcher, InlineDispatcher
from research_panel.services.research import ResearchService
from tests.fakes import FakeFactory
from tests.scenario import prepare_project, provider_set


async def test_celery_dispatcher_sends_task_names(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[tuple[str, int]] = []
    monkeypatch.setattr(
        "research_panel.services.dispatch._send_task",
        lambda name, run_id: recorded.append((name, run_id)),
    )
    dispatcher = CeleryDispatcher()

    await dispatcher.dispatch_run(7)
    await dispatcher.dispatch_recommendation(8)
    await dispatcher.dispatch_brief(9)
    await dispatcher.dispatch_competitor_discovery(10)

    assert recorded == [
        ("research_panel.execute_run", 7),
        ("research_panel.generate_recommendation", 8),
        ("research_panel.generate_brief", 9),
        ("research_panel.discover_competitors", 10),
    ]


async def test_inline_dispatcher_executes_run(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        summary = await ResearchService(session, settings).start_research(
            project_id,
            ResearchRequest(),
            actor=Actor.UI,
        )
    providers, _ = provider_set()
    dispatcher = InlineDispatcher(settings, provider_factory=FakeFactory(providers))

    await dispatcher.dispatch_run(summary.id)

    run = None
    for _ in range(100):
        async with database.session() as session:
            run = await RunRepository(session).get(summary.id)
        if run is not None and run.status is not RunStatus.PENDING:
            break
        await asyncio.sleep(0.05)

    assert run is not None
    assert run.status is RunStatus.SUCCESS
