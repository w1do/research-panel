"""Run view fallback behavior for Literal payload fields."""

from __future__ import annotations

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.services.run_views import to_run_detail
from tests.monitoring_data import insert_run, insert_snapshot
from tests.scenario import prepare_project


async def test_unknown_status_and_kind_use_defaults(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        run = await insert_run(session, project_id=project_id)
        snapshot = await insert_snapshot(
            session,
            run,
            {"missed": [{"keyword": "неизвестный ключ", "kind": "weird"}]},
            source_statuses={"source": {"status": "weird"}},
        )
        await session.commit()

    detail = to_run_detail(run, None, snapshot, None, 0)

    assert detail.source_statuses["source"].status == "error"
    assert detail.missed_keywords[0].kind == "missed"


async def test_valid_status_and_kind_are_kept(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        run = await insert_run(session, project_id=project_id)
        snapshot = await insert_snapshot(
            session,
            run,
            {"missed": [{"keyword": "хвостовой ключ", "kind": "tail"}]},
            source_statuses={"source": {"status": "skipped"}},
        )
        await session.commit()

    detail = to_run_detail(run, None, snapshot, None, 0)

    assert detail.source_statuses["source"].status == "skipped"
    assert detail.missed_keywords[0].kind == "tail"
