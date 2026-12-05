"""Celery task bodies executed with a fake provider factory."""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import Actor, RunStatus
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.repositories.run import RunRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.services.research import ResearchService
from research_panel.tasks.research import run_recommendation_task, run_research_task
from tests.fakes import FakeFactory, FakeLlm
from tests.scenario import llm_payload, prepare_project, provider_set


async def _start_run(database: Database, settings: Settings, project_id: int) -> int:
    async with database.session() as session:
        service = ResearchService(session, settings)
        summary = await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)
        return summary.id


async def test_research_task_body_executes_run(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    run_id = await _start_run(database, settings, project_id)
    providers, _ = provider_set()

    await asyncio.to_thread(
        run_research_task,
        run_id,
        settings=settings,
        provider_factory=FakeFactory(providers),
    )

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)

    assert run is not None
    assert run.status is RunStatus.SUCCESS


async def test_recommendation_task_body_adds_recommendation(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    run_id = await _start_run(database, settings, project_id)
    providers, _ = provider_set()
    await asyncio.to_thread(
        run_research_task,
        run_id,
        settings=settings,
        provider_factory=FakeFactory(providers),
    )

    await asyncio.to_thread(
        run_recommendation_task,
        run_id,
        settings=settings,
        llm=FakeLlm(payload=llm_payload()),
    )

    async with database.session() as session:
        recommendations = (
            (
                await session.execute(
                    select(Recommendation).where(Recommendation.run_id == run_id).order_by(Recommendation.id)
                )
            )
            .scalars()
            .all()
        )
        run = await RunRepository(session).get(run_id)

    assert len(recommendations) == 2
    assert recommendations[-1].model == "test-model"
    assert all(item.status.value == "success" for item in recommendations)
    assert run is not None
    assert run.status is RunStatus.SUCCESS


async def test_task_ignores_already_finished_run(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    run_id = await _start_run(database, settings, project_id)
    providers, _ = provider_set()
    await asyncio.to_thread(
        run_research_task,
        run_id,
        settings=settings,
        provider_factory=FakeFactory(providers),
    )

    await asyncio.to_thread(
        run_research_task,
        run_id,
        settings=settings,
        provider_factory=FakeFactory(providers),
    )

    async with database.session() as session:
        runs = (await session.execute(select(Run))).scalars().all()

    assert len(runs) == 1


async def test_brief_task_body_generates_brief(database: Database, settings: Settings) -> None:
    from research_panel.models.content_brief import ContentBrief
    from research_panel.repositories.content_brief import ContentBriefRepository
    from research_panel.schemas.brief import ContentBriefCreate
    from research_panel.services.brief import BriefService
    from research_panel.tasks.research import run_brief_task
    from tests.brief_data import brief_payload

    project_id = await prepare_project(database, settings)
    run_id = await _start_run(database, settings, project_id)
    providers, _ = provider_set()
    await asyncio.to_thread(
        run_research_task,
        run_id,
        settings=settings,
        provider_factory=FakeFactory(providers),
    )

    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(),
            actor=Actor.UI,
        )

    await asyncio.to_thread(
        run_brief_task,
        brief.id,
        settings=settings,
        llm=FakeLlm(payload=brief_payload()),
    )

    async with database.session() as session:
        stored: ContentBrief | None = await ContentBriefRepository(session).get(brief.id)

    assert stored is not None
    assert stored.status.value == "success"
    assert stored.payload["target_keyword"] == "пластиковые окна"
