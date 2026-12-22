"""Tools exercised through the official MCP client."""

from __future__ import annotations

from typing import Any

from mcp import ClientSession
from research_panel.core.db import Database

from tests.conftest import (
    audit_actions,
    call_tool,
    mcp_client,
    text_of,
)

EXPECTED_TOOLS = {
    "list_projects",
    "get_project",
    "create_project",
    "update_project",
    "delete_project",
    "list_queries",
    "add_queries",
    "prune_irrelevant_queries",
    "update_query",
    "delete_query",
    "list_competitors",
    "add_competitors",
    "delete_competitor",
    "start_research",
    "list_runs",
    "get_run",
    "wait_run",
    "retry_run",
    "regenerate_recommendation",
    "get_recommendation",
    "get_research_report",
    "research_keyword",
    "list_regions",
    "get_monitoring",
    "set_monitoring",
    "run_monitoring",
    "get_monitoring_series",
    "get_monitoring_diff",
    "list_service_settings",
    "get_service_settings",
    "update_service_settings",
    "test_service_connection",
    "list_llm_models",
    "get_app_settings",
    "update_app_settings",
    "list_modules",
    "get_module",
    "update_module",
    "test_module",
    "get_run_analysis",
    "list_keyword_gaps",
    "list_keyword_clusters",
    "get_run_opportunities",
    "generate_content_brief",
    "list_content_briefs",
    "get_content_brief",
    "discover_competitors",
    "get_competitor_discovery",
    "accept_competitor_candidates",
    "reject_competitor_candidates",
    "recalibrate_competitor_discovery",
    "get_spend_summary",
    "get_keyword_metrics",
    "get_domain_overview",
    "get_domain_backlinks",
    "get_serp_features",
    "get_keyword_gap",
    "get_domain_pages",
    "get_url_keywords",
    "get_position_changes",
}

COMPETITOR_URLS = [f"https://site{index}.ru" for index in range(10)]


def _project_arguments(name: str, queries: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": "Продвижение услуг",
        "queries": queries,
        "region": "Москва",
        "serp_type": "organic",
        "search_engine": "google",
        "device": "desktop",
    }


async def _create_project(session: ClientSession, name: str) -> dict[str, Any]:
    created = await call_tool(session, "create_project", _project_arguments(name, ["seo продвижение"]))
    assert isinstance(created, dict)
    return created


async def test_tools_list_contains_every_tool(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        listing = await session.list_tools()

    names = {tool.name for tool in listing.tools}
    assert names == EXPECTED_TOOLS
    assert all(tool.description for tool in listing.tools)


async def test_project_queries_and_competitors_workflow(server_url: str, database: Database) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "SEO-проект")
        assert project["name"] == "SEO-проект"
        assert project["region"] == "Москва"
        assert project["serp_type"] == "organic"
        assert [query["text"] for query in project["queries"]] == ["seo продвижение"]
        assert project["queries"][0]["is_main"] is True
        assert project["main_query_id"] == project["queries"][0]["id"]
        assert project["competitors_count"] == 0
        assert project["competitors_ready"] is False
        project_id = project["id"]

        projects = await call_tool(session, "list_projects", {})
        assert [item["id"] for item in projects] == [project_id]

        added_queries = await call_tool(
            session,
            "add_queries",
            {"project_id": project_id, "queries": ["seo аудит", "SEO ПРОДВИЖЕНИЕ"]},
        )
        assert [query["text"] for query in added_queries["added"]] == ["seo аудит"]
        assert added_queries["duplicates"] == ["SEO ПРОДВИЖЕНИЕ"]
        assert added_queries["total"] == 2

        added_competitors = await call_tool(
            session,
            "add_competitors",
            {"project_id": project_id, "urls": COMPETITOR_URLS},
        )
        assert [item["url"] for item in added_competitors["added"]] == COMPETITOR_URLS
        assert added_competitors["total"] == 10
        assert added_competitors["invalid"] == []
        assert added_competitors["duplicates"] == []

        refreshed = await call_tool(session, "get_project", {"project_id": project_id})
        assert refreshed["competitors_count"] == 10
        assert refreshed["competitors_ready"] is True
        assert refreshed["warnings"] == []

        competitors = await call_tool(session, "list_competitors", {"project_id": project_id})
        assert [item["url"] for item in competitors] == COMPETITOR_URLS

    assert await audit_actions(database) == [
        ("mcp", "project.create"),
        ("mcp", "query.add"),
        ("mcp", "competitor.add"),
    ]


async def test_update_project_and_query(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Обновляемый проект")
        project_id = project["id"]

        updated = await call_tool(
            session,
            "update_project",
            {"project_id": project_id, "city": "Санкт-Петербург", "monitoring_enabled": True},
        )
        assert updated["city"] == "Санкт-Петербург"
        assert updated["monitoring_enabled"] is True
        assert updated["region"] == "Москва"

        query_id = project["queries"][0]["id"]
        renamed = await call_tool(
            session,
            "update_query",
            {"project_id": project_id, "query_id": query_id, "text": "seo услуги"},
        )
        assert renamed["text"] == "seo услуги"
        assert renamed["is_main"] is True


async def test_unknown_project_returns_not_found_error(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_project", {"project_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_delete_project_requires_confirmation(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Удаляемый проект")
        project_id = project["id"]

        rejected = await session.call_tool("delete_project", {"project_id": project_id})
        assert rejected.isError
        assert "confirm=true" in text_of(rejected)

        still_there = await call_tool(session, "get_project", {"project_id": project_id})
        assert still_there["id"] == project_id

        deleted = await call_tool(
            session,
            "delete_project",
            {"project_id": project_id, "confirm": True},
        )
        assert deleted["id"] == project_id
        assert deleted["name"] == "Удаляемый проект"

        gone = await session.call_tool("get_project", {"project_id": project_id})
        assert gone.isError
        assert "not_found:" in text_of(gone)


async def test_create_project_with_site_url(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {"name": "Проект с сайтом", "queries": ["seo"], "site_url": "https://example.com/page"},
        )

    assert project["site_url"] == "https://example.com/page"
    assert project["site_domain"] == "example.com"


async def test_update_project_clears_optional_fields(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(
            session,
            "create_project",
            {
                "name": "Очистка полей",
                "queries": ["seo"],
                "region": "Москва",
                "city": "Москва",
                "competitor_criteria": "агентства",
                "site_url": "https://own.ru",
            },
        )
        updated = await call_tool(
            session,
            "update_project",
            {
                "project_id": project["id"],
                "clear_fields": ["region", "city", "site_url", "competitor_criteria"],
            },
        )

    assert updated["region"] is None
    assert updated["city"] is None
    assert updated["site_url"] is None
    assert updated["site_domain"] is None
    assert updated["competitor_criteria"] is None
    assert updated["name"] == "Очистка полей"


async def test_update_project_rejects_unknown_clear_field(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Неизвестное поле")
        result = await session.call_tool(
            "update_project",
            {"project_id": project["id"], "clear_fields": ["bogus_field"]},
        )

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_update_project_forwards_backend_null_rejection(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Обязательное поле")
        result = await session.call_tool(
            "update_project",
            {"project_id": project["id"], "clear_fields": ["name"]},
        )

    assert result.isError
    text = text_of(result)
    assert "validation_failed:" in text
    assert "не может быть null" in text


async def test_delete_query_and_competitor_return_read_schema(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Удаление сущностей")
        query = project["queries"][0]

        deleted_query = await call_tool(
            session,
            "delete_query",
            {"project_id": project["id"], "query_id": query["id"]},
        )
        assert deleted_query["id"] == query["id"]
        assert deleted_query["text"] == query["text"]

        added = await call_tool(
            session,
            "add_competitors",
            {"project_id": project["id"], "urls": ["https://competitor.ru"]},
        )
        competitor_id = added["added"][0]["id"]
        deleted_competitor = await call_tool(
            session,
            "delete_competitor",
            {"project_id": project["id"], "competitor_id": competitor_id},
        )

    assert deleted_competitor["id"] == competitor_id
    assert deleted_competitor["url"] == "https://competitor.ru"
    assert deleted_competitor["is_valid"] is True
