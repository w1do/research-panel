from __future__ import annotations

from research_panel.core.db import Database

from tests.conftest import audit_entries, call_tool, mcp_client, text_of


async def test_prune_irrelevant_queries_dry_run_and_confirm(
    server_url: str,
    database: Database,
) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {
                "name": "Очистка ключей",
                "queries": ["установка гбо", "дом ростов", "гбо 4 поколение", "мерседес"],
            },
        )
        dry = await call_tool(
            session,
            "prune_irrelevant_queries",
            {"project_id": project["id"]},
        )
        blocked = await session.call_tool(
            "prune_irrelevant_queries",
            {"project_id": project["id"], "dry_run": False},
        )
        confirmed = await call_tool(
            session,
            "prune_irrelevant_queries",
            {"project_id": project["id"], "dry_run": False, "confirm": True},
        )
        queries = await call_tool(session, "list_queries", {"project_id": project["id"]})

    assert dry["dry_run"] is True
    assert dry["removed"] == 0
    assert [item["text"] for item in dry["queries"]] == ["дом ростов", "мерседес"]
    assert blocked.isError
    assert "confirmation_required:" in text_of(blocked)
    assert confirmed["dry_run"] is False
    assert confirmed["removed"] == 2
    assert confirmed["total_after"] == 2
    assert [item["text"] for item in queries] == ["установка гбо", "гбо 4 поколение"]
    entries = await audit_entries(database)
    assert entries[-1]["action"] == "query.prune"
    assert entries[-1]["actor"] == "mcp"
