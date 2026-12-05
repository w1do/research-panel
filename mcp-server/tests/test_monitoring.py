"""Monitoring tools: overview, manual runs, series and diffs."""

from __future__ import annotations

from typing import Any

from mcp import ClientSession
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RunKind, ServiceName

from tests.conftest import audit_entries, call_tool, mcp_client, text_of
from tests.fakes import FakeDispatcher
from tests.records import add_service_setting, seed_project, seed_run, snapshot_data


async def _create_project(session: ClientSession, name: str) -> dict[str, Any]:
    project = await call_tool(
        session,
        "create_project",
        {"name": name, "queries": ["seo продвижение", "seo аудит"]},
    )
    assert isinstance(project, dict)
    return project


async def _configure_source(database: Database, settings: Settings) -> None:
    async with database.session() as db:
        await add_service_setting(db, settings, ServiceName.SERPAPI)


async def _assert_project_update_audited(database: Database, project_id: int) -> None:
    entries = await audit_entries(database)
    assert entries[-1] == {
        "actor": "mcp",
        "action": "project.update",
        "entity": "project",
        "entity_id": project_id,
    }


async def test_get_monitoring_overview(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Обзор мониторинга")
        await seed_run(db, project, kind=RunKind.MONITORING)
        project_id = project.id
        query_ids = [query.id for query in project.queries]
    async with mcp_client(server_url) as session:
        overview = await call_tool(session, "get_monitoring", {"project_id": project_id})

    assert overview["project_id"] == project_id
    assert overview["enabled"] is False
    assert overview["schedule"] == "00:00"
    assert overview["timezone"]
    assert [query["query_id"] for query in overview["queries"]] == query_ids
    first = overview["queries"][0]
    assert first["text"] == "seo продвижение"
    assert first["is_main"] is True
    assert first["last_run"]["kind"] == "monitoring"
    assert first["summary"] is not None


async def test_get_monitoring_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_monitoring", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_set_monitoring_toggles_flag_and_audits(
    server_url: str,
    database: Database,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Мониторинг проекта")
        project_id = project["id"]

        enabled = await call_tool(session, "set_monitoring", {"project_id": project_id, "enabled": True})
        assert enabled["enabled"] is True
        assert enabled["next_run_at"] is not None
        await _assert_project_update_audited(database, project_id)

        disabled = await call_tool(
            session,
            "set_monitoring",
            {"project_id": project_id, "enabled": False},
        )

    assert disabled["enabled"] is False
    assert disabled["next_run_at"] is None


async def test_run_monitoring_skips_active_query(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with database.session() as db:
        await add_service_setting(db, backend_settings, ServiceName.SERPAPI)
        project = await seed_project(db, "Мониторинг прогонов")
        project_id = project.id
        query_ids = [query.id for query in project.queries]
    async with mcp_client(server_url) as session:
        first = await call_tool(
            session,
            "run_monitoring",
            {"project_id": project_id, "query_ids": [query_ids[0]]},
        )
        second = await call_tool(session, "run_monitoring", {"project_id": project_id})

    assert len(first["runs"]) == 1
    assert first["skipped"] == []
    first_run = first["runs"][0]
    assert first_run["kind"] == "monitoring"
    assert first_run["triggered_by"] == "mcp"
    assert first_run["query_id"] == query_ids[0]

    assert len(second["runs"]) == 1
    assert second["runs"][0]["query_id"] == query_ids[1]
    assert second["skipped"] == [
        {
            "query_id": query_ids[0],
            "reason": "run_in_progress",
            "run_id": first_run["id"],
        }
    ]
    assert fake_dispatcher.dispatched_runs == [first_run["id"], second["runs"][0]["id"]]


async def test_run_monitoring_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("run_monitoring", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_monitoring_series(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Серия мониторинга")
        await seed_run(db, project, kind=RunKind.MONITORING)
        project_id = project.id
    async with mcp_client(server_url) as session:
        series = await call_tool(
            session,
            "get_monitoring_series",
            {"project_id": project_id, "days": 30, "limit_domains": 2, "kind": "monitoring"},
        )

    assert series["project_id"] == project_id
    assert series["days"] == 30
    assert series["query_id"] is None
    assert series["own_domain"] is None
    assert series["domains"] == ["alpha1.ru", "beta.ru"]
    assert series["points"]
    assert {point["domain"] for point in series["points"]} == {"alpha1.ru", "beta.ru"}
    alpha = next(point for point in series["points"] if point["domain"] == "alpha1.ru")
    assert alpha["avg_position"] == 1.0
    assert alpha["best_position"] == 1
    assert alpha["visibility"] == 0.31


async def test_monitoring_series_rejects_out_of_range_days(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        too_small = await session.call_tool("get_monitoring_series", {"project_id": 1, "days": 0})
        too_big = await session.call_tool("get_monitoring_series", {"project_id": 1, "days": 366})

    assert too_small.isError
    assert "days" in text_of(too_small)
    assert too_big.isError
    assert "days" in text_of(too_big)


async def test_monitoring_series_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_monitoring_series", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_monitoring_series_unknown_query(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Серия без запроса")
        project_id = project.id
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "get_monitoring_series",
            {"project_id": project_id, "query_id": 999_999},
        )

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_monitoring_diff_shows_changes(server_url: str, database: Database) -> None:
    changed = snapshot_data()
    changed["competitors"][0]["position"] = 2
    changed["competitors"][0]["meta"]["title"] = "Конкурент Альфа — новый title"
    async with database.session() as db:
        project = await seed_project(db, "Диф мониторинга")
        baseline_run = await seed_run(
            db,
            project,
            kind=RunKind.MONITORING,
            with_recommendation=False,
        )
        changed_run = await seed_run(
            db,
            project,
            kind=RunKind.MONITORING,
            with_recommendation=False,
            data=changed,
        )
        project_id = project.id
        baseline_id = baseline_run.id
        changed_id = changed_run.id
    async with mcp_client(server_url) as session:
        diff = await call_tool(
            session,
            "get_monitoring_diff",
            {"project_id": project_id, "run_id": changed_id},
        )
        baseline = await call_tool(
            session,
            "get_monitoring_diff",
            {"project_id": project_id, "run_id": baseline_id},
        )

    assert diff["run_id"] == changed_id
    assert diff["previous_run_id"] == baseline_id
    assert diff["baseline"] is False
    assert diff["has_changes"] is True
    assert diff["summary"]["declined"] >= 1
    assert diff["summary"]["meta_changed"] >= 1
    positions = {item["domain"]: item for item in diff["positions"]}
    assert positions["alpha1.ru"]["before"] == 1
    assert positions["alpha1.ru"]["after"] == 2
    assert positions["alpha1.ru"]["delta"] == -1

    assert baseline["baseline"] is True
    assert baseline["previous_run_id"] is None
    assert baseline["has_changes"] is False


async def test_monitoring_diff_unknown_run(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Диф без прогона")
        project_id = project.id
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "get_monitoring_diff",
            {"project_id": project_id, "run_id": 999_999},
        )

    assert result.isError
    assert "not_found:" in text_of(result)
