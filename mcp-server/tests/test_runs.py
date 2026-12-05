"""Run listing, detail sections, truncation and waiting."""

from __future__ import annotations

import asyncio

from research_panel.core.db import Database
from research_panel.models.enums import RunKind, RunStatus

from tests.conftest import call_tool, mcp_client, text_of
from tests.records import QUERY_TEXT, seed_project, seed_run, set_run_status


async def test_list_runs_returns_newest_first_and_filters_kind(
    server_url: str,
    database: Database,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "История прогонов")
        research_run = await seed_run(db, project, kind=RunKind.RESEARCH)
        monitoring_run = await seed_run(db, project, kind=RunKind.MONITORING)
        project_id = project.id
        research_id = research_run.id
        monitoring_id = monitoring_run.id
    async with mcp_client(server_url) as session:
        runs = await call_tool(session, "list_runs", {"project_id": project_id})
        monitoring = await call_tool(
            session,
            "list_runs",
            {"project_id": project_id, "kind": "monitoring"},
        )
        page = await call_tool(
            session,
            "list_runs",
            {"project_id": project_id, "limit": 1, "offset": 1},
        )

    assert [run["id"] for run in runs] == [monitoring_id, research_id]
    assert [run["id"] for run in monitoring] == [monitoring_id]
    assert [run["id"] for run in page] == [research_id]


async def test_list_runs_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("list_runs", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_get_run_returns_full_detail(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Детали прогона")
        run = await seed_run(db, project)
        run_id = run.id
    async with mcp_client(server_url) as session:
        detail = await call_tool(session, "get_run", {"run_id": run_id})

    assert detail["id"] == run_id
    assert detail["query_text"] == QUERY_TEXT
    assert detail["status"] == "success"
    assert detail["triggered_by"] == "mcp"
    assert detail["params"]["region"]["label"] == "Москва"
    assert detail["source_statuses"]["serpapi"]["status"] == "success"
    assert len(detail["serp"]) == 12
    assert len(detail["competitors_analysis"]) == 2
    assert len(detail["keywords"]) == 4
    assert len(detail["missed_keywords"]) == 3
    assert detail["related"]["questions"] == ["Что такое SEO?", "Сколько стоит SEO?"]
    assert detail["own"]["domain"] == "own.ru"
    assert detail["recommendation"]["title"] == "SEO-продвижение под ключ"
    assert detail["truncated"] == {}


async def test_get_run_limits_sections_and_lists(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Обрезка прогона")
        run = await seed_run(db, project)
        run_id = run.id
    async with mcp_client(server_url) as session:
        sectioned = await call_tool(
            session,
            "get_run",
            {"run_id": run_id, "sections": ["serp", "params"], "limit": 2},
        )
        truncated = await call_tool(session, "get_run", {"run_id": run_id, "limit": 2})

    assert "keywords" not in sectioned
    assert "recommendation" not in sectioned
    assert sectioned["params"]["region"]["label"] == "Москва"
    assert len(sectioned["serp"]) == 2
    assert sectioned["truncated"] == {"serp": 10}

    assert len(truncated["serp"]) == 2
    assert truncated["truncated"]["serp"] == 10
    assert len(truncated["competitors_analysis"]) == 2
    assert all(len(entry["keywords"]) == 2 for entry in truncated["competitors_analysis"])
    assert truncated["truncated"]["competitor_keywords"] == 2
    assert len(truncated["keywords"]) == 2
    assert truncated["truncated"]["keywords"] == 2
    assert len(truncated["missed_keywords"]) == 2
    assert truncated["truncated"]["missed_keywords"] == 1


async def test_get_run_rejects_unknown_section(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Неизвестная секция")
        run = await seed_run(db, project)
        run_id = run.id
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "get_run",
            {"run_id": run_id, "sections": ["serp", "bogus"]},
        )

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_get_run_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_run", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_wait_run_times_out_on_running_run(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Таймаут ожидания")
        run = await seed_run(
            db,
            project,
            status=RunStatus.RUNNING,
            with_snapshot=False,
            with_recommendation=False,
        )
        run_id = run.id
    async with mcp_client(server_url) as session:
        waited = await call_tool(
            session,
            "wait_run",
            {"run_id": run_id, "timeout_seconds": 1, "poll_seconds": 1},
        )

    assert waited["timed_out"] is True
    assert waited["status"] == "running"
    assert waited["id"] == run_id


async def test_wait_run_returns_finished_run(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Завершение ожидания")
        run = await seed_run(
            db,
            project,
            status=RunStatus.RUNNING,
            with_snapshot=False,
            with_recommendation=False,
        )
        run_id = run.id
    async with mcp_client(server_url) as session:
        pending = asyncio.create_task(
            call_tool(session, "wait_run", {"run_id": run_id, "timeout_seconds": 10, "poll_seconds": 1})
        )
        await asyncio.sleep(1.5)
        async with database.session() as db:
            await set_run_status(db, run_id, RunStatus.SUCCESS)
        waited = await pending

    assert waited["timed_out"] is False
    assert waited["status"] == "success"
    assert waited["finished_at"] is not None


async def test_wait_run_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("wait_run", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)
