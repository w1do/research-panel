"""Research start, retry and recommendation tools."""

from __future__ import annotations

from typing import Any

from mcp import ClientSession
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RunStatus, ServiceName
from research_panel.models.run import Run

from tests.conftest import audit_actions, call_tool, mcp_client, text_of
from tests.fakes import FakeDispatcher
from tests.records import QUERY_TEXT, add_service_setting, seed_project, seed_run


async def _create_project(session: ClientSession, name: str) -> dict[str, Any]:
    project = await call_tool(session, "create_project", {"name": name, "queries": [QUERY_TEXT]})
    assert isinstance(project, dict)
    return project


async def _configure_source(database: Database, settings: Settings) -> None:
    async with database.session() as db:
        await add_service_setting(db, settings, ServiceName.SERPAPI)


async def test_start_research_creates_run_for_main_query(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Ресерч")
        await _configure_source(database, backend_settings)
        summary = await call_tool(session, "start_research", {"project_id": project["id"]})

    assert summary["project_id"] == project["id"]
    assert summary["status"] == "pending"
    assert summary["kind"] == "research"
    assert summary["triggered_by"] == "mcp"
    assert summary["query_text"] == QUERY_TEXT
    assert summary["query_id"] == project["queries"][0]["id"]
    assert summary["parent_run_id"] is None
    assert fake_dispatcher.dispatched_runs == [summary["id"]]
    assert ("mcp", "run.create") in await audit_actions(database)


async def test_start_research_with_explicit_query_and_force_refresh(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Новый запрос")
        await _configure_source(database, backend_settings)
        summary = await call_tool(
            session,
            "start_research",
            {"project_id": project["id"], "query": "seo под ключ", "force_refresh": True},
        )

    assert summary["query_text"] == "seo под ключ"
    async with database.session() as db:
        run = await db.get(Run, summary["id"])
    assert run is not None
    assert run.force_refresh is True


async def test_start_research_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("start_research", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_start_research_requires_configured_sources(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Без источников")
        result = await session.call_tool("start_research", {"project_id": project["id"]})

    assert result.isError
    assert "sources_not_configured:" in text_of(result)


async def test_start_research_reports_active_run(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Активный прогон")
        active = await seed_run(
            db,
            project,
            status=RunStatus.RUNNING,
            with_snapshot=False,
            with_recommendation=False,
        )
        project_id = project.id
        active_id = active.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        result = await session.call_tool("start_research", {"project_id": project_id})

    assert result.isError
    text = text_of(result)
    assert "run_in_progress:" in text
    assert f'"run_id": {active_id}' in text


async def test_start_research_fails_without_queries(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Без запросов")
        await call_tool(
            session,
            "delete_query",
            {"project_id": project["id"], "query_id": project["queries"][0]["id"]},
        )
        result = await session.call_tool("start_research", {"project_id": project["id"]})

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_retry_run_links_new_run_and_overrides_force_refresh(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Повтор прогона")
        original = await seed_run(db, project, force_refresh=False)
        original_id = original.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        summary = await call_tool(session, "retry_run", {"run_id": original_id, "force_refresh": True})

    assert summary["parent_run_id"] == original_id
    assert summary["status"] == "pending"
    assert summary["query_text"] == QUERY_TEXT
    assert fake_dispatcher.dispatched_runs == [summary["id"]]
    async with database.session() as db:
        retried = await db.get(Run, summary["id"])
    assert retried is not None
    assert retried.force_refresh is True
    actions = await audit_actions(database)
    assert ("mcp", "run.retry") in actions


async def test_retry_run_inherits_force_refresh(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Повтор с наследованием")
        original = await seed_run(db, project, force_refresh=True)
        original_id = original.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        summary = await call_tool(session, "retry_run", {"run_id": original_id})

    async with database.session() as db:
        retried = await db.get(Run, summary["id"])
    assert retried is not None
    assert retried.force_refresh is True


async def test_retry_run_overrides_force_refresh(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Повтор с переопределением")
        original = await seed_run(db, project, force_refresh=True)
        original_id = original.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        summary = await call_tool(
            session,
            "retry_run",
            {"run_id": original_id, "force_refresh": False},
        )

    async with database.session() as db:
        retried = await db.get(Run, summary["id"])
    assert retried is not None
    assert retried.force_refresh is False


async def test_retry_run_reports_active_run(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Повтор во время прогона")
        original = await seed_run(db, project)
        active = await seed_run(
            db,
            project,
            status=RunStatus.RUNNING,
            with_snapshot=False,
            with_recommendation=False,
        )
        original_id = original.id
        active_id = active.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        result = await session.call_tool("retry_run", {"run_id": original_id})

    assert result.isError
    text = text_of(result)
    assert "run_in_progress:" in text
    assert f'"run_id": {active_id}' in text


async def test_retry_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("retry_run", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_regenerate_recommendation_queues_job(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with database.session() as db:
        await add_service_setting(db, backend_settings, ServiceName.LLM)
        project = await seed_project(db, "Новая рекомендация")
        run = await seed_run(db, project, with_recommendation=False)
        run_id = run.id
    async with mcp_client(server_url) as session:
        accepted = await call_tool(session, "regenerate_recommendation", {"run_id": run_id})

    assert accepted == {"run_id": run_id, "status": "accepted"}
    assert fake_dispatcher.dispatched_recommendations == [run_id]
    assert ("mcp", "recommendation.regenerate") in await audit_actions(database)


async def test_regenerate_requires_snapshot(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        await add_service_setting(db, backend_settings, ServiceName.LLM)
        project = await seed_project(db, "Без снимка")
        run = await seed_run(db, project, with_snapshot=False, with_recommendation=False)
        run_id = run.id
    async with mcp_client(server_url) as session:
        result = await session.call_tool("regenerate_recommendation", {"run_id": run_id})

    assert result.isError
    assert "snapshot_not_found:" in text_of(result)


async def test_regenerate_requires_llm(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Без LLM")
        run = await seed_run(db, project, with_recommendation=False)
        run_id = run.id
    async with mcp_client(server_url) as session:
        result = await session.call_tool("regenerate_recommendation", {"run_id": run_id})

    assert result.isError
    assert "llm_not_configured:" in text_of(result)


async def test_get_recommendation_returns_stored_payload(
    server_url: str,
    database: Database,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Готовая рекомендация")
        run = await seed_run(db, project)
        run_id = run.id
    async with mcp_client(server_url) as session:
        recommendation = await call_tool(session, "get_recommendation", {"run_id": run_id})

    assert recommendation["status"] == "success"
    assert recommendation["model"] == "deepseek-flash"
    assert recommendation["title"] == "SEO-продвижение под ключ"
    assert recommendation["h1"] == "SEO-продвижение под ключ"
    assert recommendation["content_plan"]["sections"]
    assert len(recommendation["competitor_insights"]) == 2


async def test_get_recommendation_returns_null_without_one(
    server_url: str,
    database: Database,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Рекомендации нет")
        run = await seed_run(db, project, with_recommendation=False)
        run_id = run.id
    async with mcp_client(server_url) as session:
        recommendation = await call_tool(session, "get_recommendation", {"run_id": run_id})

    assert recommendation is None


async def test_get_recommendation_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_recommendation", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)
