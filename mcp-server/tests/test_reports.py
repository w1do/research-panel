"""Compact research report and the keyword shortcut."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp import ClientSession
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RunStatus, ServiceName

from tests.conftest import call_tool, mcp_client, text_of
from tests.fakes import FakeDispatcher
from tests.records import QUERY_TEXT, add_service_setting, seed_project, seed_run, set_run_status


async def _create_project(session: ClientSession, name: str) -> dict[str, Any]:
    project = await call_tool(
        session, "create_project", {"name": name, "queries": ["seo продвижение", "seo аудит"]}
    )
    assert isinstance(project, dict)
    return project


async def _configure_source(database: Database, settings: Settings) -> None:
    async with database.session() as db:
        await add_service_setting(db, settings, ServiceName.SERPAPI)


async def test_report_is_compact_and_complete(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Отчёт")
        run = await seed_run(db, project)
        run_id = run.id
    async with mcp_client(server_url) as session:
        report = await call_tool(session, "get_research_report", {"run_id": run_id, "top": 2})

    assert report["run"]["id"] == run_id
    assert report["query"] == QUERY_TEXT
    assert report["region"]["label"] == "Москва"
    assert report["engine"] == "google"
    assert report["status"] == "success"
    assert report["error"] is None
    assert report["serp"] == [
        {
            "position": 1,
            "domain": "alpha1.ru",
            "url": "https://alpha1.ru/page",
            "title": "Альфа 1 — SEO",
            "description": "Описание выдачи 1",
        },
        {
            "position": 2,
            "domain": "alpha2.ru",
            "url": "https://alpha2.ru/page",
            "title": "Альфа 2 — SEO",
            "description": "Описание выдачи 2",
        },
    ]

    alpha = report["competitors"][0]
    assert alpha["domain"] == "alpha1.ru"
    assert alpha["title"] == "Конкурент Альфа — SEO-продвижение"
    assert alpha["title_length"] == len("Конкурент Альфа — SEO-продвижение")
    assert alpha["description_length"] == len("Описание альфа-конкурента для выдачи")
    assert [item["keyword"] for item in alpha["keywords"]] == ["seo продвижение", "seo аудит"]
    assert alpha["title_suggestion"] == "SEO-продвижение: кейсы и цены"
    assert alpha["insight"] == "сильный контент / нет кейсов"

    assert [item["keyword"] for item in report["keywords"]] == ["seo продвижение", "seo услуги"]
    assert report["keywords"][0]["competitors_count"] == 2
    assert report["keywords"][0]["covered_by"] == ["alpha1.ru", "beta.ru"]

    assert report["missed_keywords"]["totals"] == {"missed": 1, "tail": 1, "gap": 1}
    assert report["missed_keywords"]["missed"][0]["keyword"] == "seo под ключ"
    assert report["missed_keywords"]["tail"][0]["keyword"] == "seo аудит цена"
    assert report["missed_keywords"]["gap"][0]["keyword"] == "seo продвижение москва"

    assert report["related"]["questions"] == ["Что такое SEO?", "Сколько стоит SEO?"]
    assert report["related"]["searches"] == ["seo цена"]
    assert report["own"]["domain"] == "own.ru"
    assert report["own"]["title"] == "Наш сайт — SEO"

    recommendation = report["recommendation"]
    assert recommendation["title"] == "SEO-продвижение под ключ"
    assert recommendation["description"].startswith("Запустим SEO")
    assert recommendation["h1"] == "SEO-продвижение под ключ"
    assert recommendation["summary"]
    assert recommendation["content_plan"]["sections"]
    assert len(recommendation["competitor_insights"]) == 2


async def test_report_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_research_report", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_research_keyword_unknown_project(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "research_keyword",
            {"project_id": 999_999, "query": QUERY_TEXT, "wait": False},
        )

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_research_keyword_without_wait_returns_run(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Ключ без ожидания")
        project_id = project.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        summary = await call_tool(
            session,
            "research_keyword",
            {"project_id": project_id, "query": "seo аудит", "wait": False},
        )

    assert summary["status"] == "pending"
    assert summary["query_text"] == "seo аудит"
    assert summary["triggered_by"] == "mcp"
    assert fake_dispatcher.dispatched_runs == [summary["id"]]


async def test_research_keyword_waits_for_active_run(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Активный ключ")
        active = await seed_run(db, project, status=RunStatus.RUNNING)
        project_id = project.id
        active_id = active.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        summary = await call_tool(
            session,
            "research_keyword",
            {"project_id": project_id, "query": QUERY_TEXT, "wait": False},
        )
        task = asyncio.create_task(
            call_tool(
                session,
                "research_keyword",
                {"project_id": project_id, "query": QUERY_TEXT, "timeout_seconds": 10},
            )
        )
        await asyncio.sleep(1.5)
        async with database.session() as db:
            await set_run_status(db, active_id, RunStatus.SUCCESS)
        report = await task

    assert summary["id"] == active_id
    assert summary["status"] == "running"
    assert fake_dispatcher.dispatched_runs == []
    assert report["run"]["id"] == active_id
    assert report["timed_out"] is False
    assert report["serp"]


async def test_research_keyword_times_out(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Ключ с таймаутом")
        project_id = project.id
    async with mcp_client(server_url) as session:
        await _configure_source(database, backend_settings)
        report = await call_tool(
            session,
            "research_keyword",
            {"project_id": project_id, "query": "seo с таймаутом", "timeout_seconds": 1},
        )

    assert report["timed_out"] is True
    assert report["run"]["status"] == "pending"
    assert report["serp"] == []
    assert report["recommendation"] is None


async def test_research_keyword_without_queries(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await call_tool(session, "create_project", {"name": "Пустой ключ", "queries": ["seo"]})
        await call_tool(
            session,
            "delete_query",
            {"project_id": project["id"], "query_id": project["queries"][0]["id"]},
        )
        result = await session.call_tool(
            "research_keyword",
            {"project_id": project["id"], "query": "   "},
        )

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_list_regions_returns_catalogue(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        regions = await call_tool(session, "list_regions", {})

    moscow = next(region for region in regions if region["code"] == "msk")
    assert moscow["label"] == "Москва"
    assert moscow["country"] == "RU"
    assert moscow["keysso_base"] == "msk"
    assert moscow["semrush_database"] == "ru"
    assert moscow["google"]["gl"] == "ru"
    assert moscow["yandex"]["lr"] == 213
    assert len(regions) > 10
