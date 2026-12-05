"""Audit trail of every MCP write operation."""

from __future__ import annotations

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import ServiceName

from tests.conftest import audit_entries, call_tool, mcp_client
from tests.records import add_service_setting, seed_project, seed_run


async def _assert_last(
    database: Database,
    *,
    action: str,
    entity: str,
    entity_id: int,
) -> None:
    entries = await audit_entries(database)
    assert entries, "audit_log пуст"
    assert entries[-1] == {
        "actor": "mcp",
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
    }


async def test_project_writes_are_audited(server_url: str, database: Database) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {"name": "Аудит проекта", "queries": ["seo"]},
        )
        project_id = project["id"]
        await _assert_last(database, action="project.create", entity="project", entity_id=project_id)

        await call_tool(session, "update_project", {"project_id": project_id, "city": "Казань"})
        await _assert_last(database, action="project.update", entity="project", entity_id=project_id)

        await call_tool(session, "delete_project", {"project_id": project_id, "confirm": True})
        await _assert_last(database, action="project.delete", entity="project", entity_id=project_id)


async def test_query_writes_are_audited(server_url: str, database: Database) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {"name": "Аудит запросов", "queries": ["seo продвижение"]},
        )
        project_id = project["id"]
        added = await call_tool(
            session,
            "add_queries",
            {"project_id": project_id, "queries": ["seo аудит"]},
        )
        await _assert_last(database, action="query.add", entity="project", entity_id=project_id)

        query_id = added["added"][0]["id"]
        await call_tool(
            session,
            "update_query",
            {"project_id": project_id, "query_id": query_id, "text": "seo аудит цена"},
        )
        await _assert_last(database, action="query.update", entity="key_query", entity_id=query_id)

        await call_tool(session, "delete_query", {"project_id": project_id, "query_id": query_id})
        await _assert_last(database, action="query.delete", entity="key_query", entity_id=query_id)


async def test_competitor_writes_are_audited(server_url: str, database: Database) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {"name": "Аудит конкурентов", "queries": ["seo продвижение"]},
        )
        project_id = project["id"]
        added = await call_tool(
            session,
            "add_competitors",
            {"project_id": project_id, "urls": ["https://competitor.ru"]},
        )
        await _assert_last(database, action="competitor.add", entity="project", entity_id=project_id)

        competitor_id = added["added"][0]["id"]
        await call_tool(
            session,
            "delete_competitor",
            {"project_id": project_id, "competitor_id": competitor_id},
        )
        await _assert_last(
            database,
            action="competitor.delete",
            entity="competitor",
            entity_id=competitor_id,
        )


async def test_research_writes_are_audited(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        await add_service_setting(db, backend_settings, ServiceName.SERPAPI)
        await add_service_setting(db, backend_settings, ServiceName.LLM)
        start_project = await seed_project(db, "Аудит старта")
        retry_project = await seed_project(db, "Аудит повтора")
        finished = await seed_run(db, retry_project, with_recommendation=False)
        start_project_id = start_project.id
        finished_id = finished.id
    async with mcp_client(server_url) as session:
        started = await call_tool(session, "start_research", {"project_id": start_project_id})
        await _assert_last(database, action="run.create", entity="run", entity_id=started["id"])

        retried = await call_tool(session, "retry_run", {"run_id": finished_id})
        await _assert_last(database, action="run.retry", entity="run", entity_id=retried["id"])

        accepted = await call_tool(session, "regenerate_recommendation", {"run_id": finished_id})
        assert accepted == {"run_id": finished_id, "status": "accepted"}
        await _assert_last(
            database,
            action="recommendation.regenerate",
            entity="run",
            entity_id=finished_id,
        )
