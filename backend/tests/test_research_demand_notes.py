"""Demand stage notes: empty SemRush reports versus provider errors."""

from __future__ import annotations

from typing import Any

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.providers.base import DemandKeyword, ProviderError, ProviderKind
from research_panel.repositories.snapshot import SnapshotRepository
from tests.scenario import prepare_project, provider_set, run_research


async def _snapshot(database: Database, run_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    return snapshot.data, snapshot.source_statuses


async def test_demand_notes_mark_empty_semrush_report(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.related = []
    providers.semrush.questions = [DemandKeyword("сколько стоит окно", 3000, "semrush")]

    run_id = await run_research(database, settings, project_id, providers)
    data, statuses = await _snapshot(database, run_id)

    notes = data["pipeline"][0]["notes"]
    assert "semrush:" in notes
    assert "broad match 0 (пусто)" in notes
    assert "related 0 (пусто)" in notes
    assert "questions 1" in notes
    assert statuses["semrush"]["status"] == "success"


async def test_demand_notes_separate_provider_errors_from_empty_reports(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.error = ProviderError(
        ProviderKind.RATE_LIMIT,
        "SemRush ограничил частоту запросов",
        provider="semrush",
    )

    run_id = await run_research(database, settings, project_id, providers)
    data, statuses = await _snapshot(database, run_id)

    notes = data["pipeline"][0]["notes"]
    assert "related ошибка" in notes
    assert "related 0 (пусто)" not in notes
    assert statuses["semrush"]["status"] == "error"
    assert "ограничил частоту" in statuses["semrush"]["error"]
