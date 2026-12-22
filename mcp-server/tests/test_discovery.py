"""Automatic competitor discovery tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from mcp import ClientSession
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.competitor_discovery import CompetitorCandidate, CompetitorDiscovery
from research_panel.models.enums import CandidateStatus, DiscoveryStatus

from tests.conftest import audit_entries, call_tool, mcp_client, text_of
from tests.fakes import FakeDispatcher


async def _create_project(
    session: ClientSession, name: str, *, site_url: str | None = "https://own.ru"
) -> dict[str, Any]:
    arguments: dict[str, Any] = {"name": name, "queries": ["seo продвижение"]}
    if site_url is not None:
        arguments["site_url"] = site_url
    project = await call_tool(session, "create_project", arguments)
    assert isinstance(project, dict)
    return project


def _discovery_hook(settings: Settings, domains: list[str]) -> Any:
    async def hook(discovery_id: int) -> None:
        handle = Database.create(settings.database_url)
        try:
            async with handle.session() as db:
                discovery = await db.get(CompetitorDiscovery, discovery_id)
                assert discovery is not None
                discovery.status = DiscoveryStatus.SUCCESS
                discovery.finished_at = datetime.now(tz=UTC)
                discovery.stats = {"candidates": len(domains)}
                for index, domain in enumerate(domains):
                    db.add(
                        CompetitorCandidate(
                            project_id=discovery.project_id,
                            discovery_id=discovery_id,
                            domain=domain,
                            url=f"https://{domain}",
                            best_url=f"https://{domain}/services",
                            score=0.9 - index * 0.1,
                            sources=["serp", "keysso"],
                            signals={"serp": index + 1},
                            reason=f"В топе SERP по {index + 1} запросам",
                            status=CandidateStatus.PENDING,
                        )
                    )
                await db.commit()
        finally:
            await handle.dispose()

    return hook


async def test_discover_competitors_starts_pending(
    server_url: str,
    database: Database,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Автопоиск")
        discovery = await call_tool(session, "discover_competitors", {"project_id": project["id"]})

    assert discovery["project_id"] == project["id"]
    assert discovery["status"] == "pending"
    assert discovery["candidates"] == []
    assert discovery["timed_out"] is False
    assert fake_dispatcher.dispatched_discoveries == [discovery["id"]]
    entries = await audit_entries(database)
    assert entries[-1] == {
        "actor": "mcp",
        "action": "competitor.discover",
        "entity": "project",
        "entity_id": project["id"],
    }


async def test_discover_competitors_attaches_to_running(
    server_url: str,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Активный автопоиск")
        first = await call_tool(session, "discover_competitors", {"project_id": project["id"]})
        second = await call_tool(session, "discover_competitors", {"project_id": project["id"]})

    assert second["id"] == first["id"]
    assert second["status"] == "pending"
    assert fake_dispatcher.dispatched_discoveries == [first["id"]]


async def test_discover_competitors_waits_for_finished(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Ожидание автопоиска")
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru", "beta.ru"])
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )

    assert discovery["status"] == "success"
    assert discovery["timed_out"] is False
    assert discovery["stats"] == {"candidates": 2}
    domains = [candidate["domain"] for candidate in discovery["candidates"]]
    assert domains == ["alpha.ru", "beta.ru"]
    scores = [candidate["score"] for candidate in discovery["candidates"]]
    assert scores == sorted(scores, reverse=True)
    first = discovery["candidates"][0]
    assert first["best_url"] == "https://alpha.ru/services"
    assert first["sources"] == ["serp", "keysso"]
    assert first["reason"]


async def test_discover_competitors_wait_times_out(
    server_url: str,
    backend_settings: Settings,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Таймаут автопоиска")
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 1},
        )

    assert discovery["status"] == "pending"
    assert discovery["timed_out"] is True


async def test_discover_competitors_requires_site_url(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Без сайта", site_url=None)
        result = await session.call_tool("discover_competitors", {"project_id": project["id"]})

    assert result.isError
    text = text_of(result)
    assert "validation_failed:" in text
    assert "site_url" in text


async def test_get_competitor_discovery_latest_and_by_id(
    server_url: str,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Просмотр автопоиска")
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru", "beta.ru"])
        started = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )
        latest = await call_tool(
            session,
            "get_competitor_discovery",
            {"project_id": project["id"]},
        )
        by_id = await call_tool(
            session,
            "get_competitor_discovery",
            {"project_id": project["id"], "discovery_id": started["id"]},
        )
        missing = await session.call_tool(
            "get_competitor_discovery",
            {"project_id": project["id"], "discovery_id": 999_999},
        )
        empty_project = await _create_project(session, "Без автопоиска")
        no_discovery = await session.call_tool(
            "get_competitor_discovery",
            {"project_id": empty_project["id"]},
        )

    assert latest["id"] == started["id"]
    assert len(latest["candidates"]) == 2
    assert by_id == latest
    assert missing.isError
    assert "not_found:" in text_of(missing)
    assert no_discovery.isError
    assert "not_found:" in text_of(no_discovery)


async def test_accept_competitor_candidates(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Приём кандидатов")
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru", "beta.ru"])
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )
        candidate_ids = [candidate["id"] for candidate in discovery["candidates"]]
        accepted = await call_tool(
            session,
            "accept_competitor_candidates",
            {"project_id": project["id"], "candidate_ids": candidate_ids},
        )
        competitors = await call_tool(session, "list_competitors", {"project_id": project["id"]})

    assert len(accepted["added"]) == 2
    assert accepted["duplicates"] == []
    assert accepted["total"] == 2
    assert {item["domain"] for item in competitors} == {"alpha.ru", "beta.ru"}
    assert all(item["source"] == "serp" for item in competitors)
    assert all(item["score"] is not None for item in competitors)
    assert all(item["best_url"] for item in competitors)
    assert all(item["discovered_at"] for item in competitors)
    entries = await audit_entries(database)
    assert entries[-1]["action"] == "competitor.accept"
    assert entries[-1]["actor"] == "mcp"


async def test_accept_competitor_candidates_keeps_duplicates(
    server_url: str,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Дубли кандидатов")
        await call_tool(
            session,
            "add_competitors",
            {"project_id": project["id"], "urls": ["https://alpha.ru"]},
        )
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru", "beta.ru"])
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )
        accepted = await call_tool(
            session,
            "accept_competitor_candidates",
            {
                "project_id": project["id"],
                "candidate_ids": [candidate["id"] for candidate in discovery["candidates"]],
            },
        )

    assert [item["domain"] for item in accepted["added"]] == ["beta.ru"]
    assert accepted["duplicates"] == ["https://alpha.ru"]


async def test_reject_competitor_candidates(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Отклонение кандидатов")
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru", "beta.ru"])
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )
        candidate_ids = [candidate["id"] for candidate in discovery["candidates"]]
        rejected = await call_tool(
            session,
            "reject_competitor_candidates",
            {"project_id": project["id"], "candidate_ids": candidate_ids},
        )
        repeated = await call_tool(
            session,
            "reject_competitor_candidates",
            {"project_id": project["id"], "candidate_ids": candidate_ids},
        )

    assert rejected == {"rejected": 2}
    assert repeated == {"rejected": 0}
    entries = await audit_entries(database)
    assert entries[-1]["action"] == "competitor.reject"


async def test_accept_rejects_empty_candidate_list(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Пустой список")
        result = await session.call_tool(
            "accept_competitor_candidates",
            {"project_id": project["id"], "candidate_ids": []},
        )

    assert result.isError


async def test_update_app_settings_competitor_fields(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        defaults = await call_tool(session, "get_app_settings", {})
        updated = await call_tool(
            session,
            "update_app_settings",
            {
                "competitor_exclude_domains": ["vk.com", "youtube.com"],
                "competitor_autoadd_threshold": 0.7,
                "competitor_serp_keywords": 15,
                "competitor_min_sources": 2,
                "competitor_portal_pagesinindex": 50_000,
                "competitor_portal_vis": 10_000,
            },
        )
        cleared = await call_tool(
            session,
            "update_app_settings",
            {"competitor_exclude_domains": []},
        )

    assert defaults["competitor_autoadd_threshold"] == 0.5
    assert defaults["competitor_serp_keywords"] == 20
    assert defaults["competitor_min_sources"] == 2
    assert defaults["competitor_exclude_domains"]
    assert updated["competitor_exclude_domains"] == ["vk.com", "youtube.com"]
    assert updated["competitor_autoadd_threshold"] == 0.7
    assert updated["competitor_serp_keywords"] == 15
    assert updated["competitor_min_sources"] == 2
    assert updated["competitor_portal_pagesinindex"] == 50_000
    assert updated["competitor_portal_vis"] == 10_000
    assert cleared["competitor_exclude_domains"] == []


async def test_update_app_settings_rejects_bad_threshold(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "update_app_settings",
            {"competitor_autoadd_threshold": 1.5},
        )

    assert result.isError


async def test_recalibrate_competitor_discovery(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "Калибровка кандидатов")
        fake_dispatcher.discovery_hook = _discovery_hook(backend_settings, ["alpha.ru"])
        discovery = await call_tool(
            session,
            "discover_competitors",
            {"project_id": project["id"], "wait": True, "timeout_seconds": 10},
        )
        async with database.session() as db:
            for index in range(3):
                db.add(
                    CompetitorCandidate(
                        project_id=project["id"],
                        discovery_id=discovery["id"],
                        domain=f"accepted-{index}.ru",
                        url=f"https://accepted-{index}.ru/",
                        score=0.8,
                        sources=["serp", "keysso"],
                        signals={
                            "serp_frequency": 0.9,
                            "theme": 45,
                            "common_keywords": 30,
                            "avg_position": 1.5,
                        },
                        reason="Принят.",
                        status=CandidateStatus.ACCEPTED,
                    )
                )
                db.add(
                    CompetitorCandidate(
                        project_id=project["id"],
                        discovery_id=discovery["id"],
                        domain=f"rejected-{index}.ru",
                        url=f"https://rejected-{index}.ru/",
                        score=0.2,
                        sources=["serp"],
                        signals={
                            "serp_frequency": 0.1,
                            "theme": 5,
                            "common_keywords": 2,
                            "avg_position": 9.0,
                        },
                        reason="Отклонён.",
                        status=CandidateStatus.REJECTED,
                    )
                )
            db.add(
                CompetitorCandidate(
                    project_id=project["id"],
                    discovery_id=discovery["id"],
                    domain="pending.ru",
                    url="https://pending.ru/",
                    score=0.4,
                    sources=["serp"],
                    signals={
                        "serp_frequency": 0.1,
                        "theme": 5,
                        "common_keywords": 2,
                        "avg_position": 9.0,
                    },
                    reason="Найден в выдаче.",
                    status=CandidateStatus.PENDING,
                )
            )
            await db.commit()
        result = await call_tool(
            session,
            "recalibrate_competitor_discovery",
            {"project_id": project["id"]},
        )

    assert result["calibration"]["active"] is True
    assert result["calibration"]["n_pos"] == 3
    assert result["calibration"]["n_neg"] == 3
    pending = next(item for item in result["candidates"] if item["domain"] == "pending.ru")
    assert pending["score"] < 0.5
    assert "штраф" in pending["reason"].lower()
    entries = await audit_entries(database)
    assert entries[-1]["action"] == "competitor.recalibrate"
    assert entries[-1]["actor"] == "mcp"


async def test_discover_competitors_semrush_mode_with_keywords(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        await call_tool(
            session,
            "update_module",
            {"module_id": "semrush", "settings": {"api_key": "sk-test-semrush"}},
        )
        project = await _create_project(session, "SemRush автопоиск", site_url=None)
        base_hook = _discovery_hook(backend_settings, ["alpha.ru"])

        async def hook(discovery_id: int) -> None:
            await base_hook(discovery_id)
            handle = Database.create(backend_settings.database_url)
            try:
                async with handle.session() as db:
                    discovery = await db.get(CompetitorDiscovery, discovery_id)
                    assert discovery is not None
                    discovery.stats = {
                        "candidates": 50,
                        "auto_added": 10,
                        "suggestions": 40,
                        "keywords": {
                            "status": "success",
                            "added": 2,
                            "duplicates": 1,
                            "skipped_limit": 0,
                            "remaining": 197,
                            "added_items": ["ключ 1", "ключ 2"],
                        },
                    }
                    discovery.source_statuses = {
                        "serpapi": {"status": "disabled", "items": 0},
                        "keysso": {"status": "disabled", "items": 0},
                        "semrush": {"status": "disabled", "items": 0},
                        "semrush_query": {"status": "success", "items": 50},
                        "semrush_backlinks": {"status": "success", "items": 10},
                        "keywords": {"status": "success", "items": 2},
                    }
                    await db.commit()
            finally:
                await handle.dispose()

        fake_dispatcher.discovery_hook = hook
        discovery = await call_tool(
            session,
            "discover_competitors",
            {
                "project_id": project["id"],
                "mode": "semrush",
                "query": "разработка ии агентов",
                "include_keywords": True,
                "wait": True,
                "timeout_seconds": 10,
            },
        )
        latest = await call_tool(
            session,
            "get_competitor_discovery",
            {"project_id": project["id"]},
        )

    assert discovery["mode"] == "semrush"
    assert discovery["status"] == "success"
    assert discovery["stats"]["keywords"]["added"] == 2
    assert discovery["stats"]["keywords"]["added_items"] == ["ключ 1", "ключ 2"]
    assert discovery["stats"]["keywords"]["remaining"] == 197
    assert discovery["source_statuses"]["semrush_query"]["status"] == "success"
    assert discovery["source_statuses"]["semrush_backlinks"]["status"] == "success"
    assert discovery["source_statuses"]["keywords"]["status"] == "success"
    assert discovery["candidates"][0]["domain"] == "alpha.ru"
    assert latest["mode"] == "semrush"
    assert latest["stats"]["keywords"]["duplicates"] == 1


async def test_discover_competitors_semrush_mode_requires_configured_module(
    server_url: str,
    fake_dispatcher: FakeDispatcher,
) -> None:
    async with mcp_client(server_url) as session:
        project = await _create_project(session, "SemRush выключен", site_url=None)
        result = await session.call_tool(
            "discover_competitors",
            {
                "project_id": project["id"],
                "mode": "semrush",
                "query": "разработка ии агентов",
            },
        )
        tools = await session.list_tools()

    assert result.isError
    text = text_of(result)
    assert "module_not_available:" in text
    assert "semrush" in text
    assert fake_dispatcher.dispatched_discoveries == []
    discover = next(tool for tool in tools.tools if tool.name == "discover_competitors")
    properties = discover.inputSchema["properties"]
    assert {"mode", "query", "include_keywords"} <= set(properties)
