"""SemRush v4 insight tools through the MCP client."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from mcp import ClientSession
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.providers.base import (
    DomainBacklinksData,
    DomainMetricData,
    DomainPageData,
    KeywordGapData,
    KeywordMetricData,
    PositionChangeData,
    ProviderError,
    ProviderKind,
    SerpResultData,
    UrlKeywordData,
)
from research_panel.providers.breaker import ProviderCooldown
from research_panel.providers.cache import MemoryCache
from research_panel.providers.registry import ProviderSet

from tests.conftest import audit_entries, call_tool, mcp_client, text_of
from tests.fakes import FakeSemrush

V4_KEY = "v4-secret-key-1234"


class _FakeFactory:
    def __init__(self, providers: ProviderSet) -> None:
        self.providers = providers

    async def build(self, *, use_cache: bool = True, project_id: int | None = None) -> ProviderSet:
        return self.providers


def _patch_factory(
    monkeypatch: Any,
    fake: FakeSemrush,
    *,
    cooldown: ProviderCooldown | None = None,
) -> None:
    providers = ProviderSet(semrush=fake, cooldown=cooldown)
    monkeypatch.setattr(
        "research_panel.services.semrush_insights.ConfiguredProviderFactory",
        lambda configs, settings: _FakeFactory(providers),
    )


async def _create_project(
    session: ClientSession,
    *,
    name: str = "SemRush инсайты",
    site_url: str | None = "https://own.ru",
) -> dict[str, Any]:
    arguments: dict[str, Any] = {
        "name": name,
        "description": "Продвижение услуг",
        "queries": ["пластиковые окна", "монтаж окон"],
        "region": "Москва",
        "serp_type": "organic",
        "search_engine": "google",
        "device": "desktop",
    }
    if site_url is not None:
        arguments["site_url"] = site_url
    project = await call_tool(session, "create_project", arguments)
    assert isinstance(project, dict)
    return project


async def _configure_v4(session: ClientSession) -> None:
    await call_tool(
        session,
        "update_service_settings",
        {
            "service": "semrush",
            "api_key_v4": V4_KEY,
            "api_version": "v4",
        },
    )


def _fake_semrush() -> FakeSemrush:
    return FakeSemrush(
        metrics={
            "пластиковые окна": KeywordMetricData(
                keyword="пластиковые окна",
                search_volume=18100,
                keyword_difficulty=47,
                intents=["commercial"],
                trends=[1, 2, 3],
                serp_features=["people_also_ask"],
            ),
            "монтаж окон": KeywordMetricData(
                keyword="монтаж окон",
                search_volume=3200,
                keyword_difficulty=33,
            ),
        },
        summary_data=DomainMetricData(
            month=datetime.now(tz=UTC).strftime("%Y-%m"),
            rank=12,
            organic_positions=4500,
            organic_traffic=120000,
        ),
        backlinks_data=DomainBacklinksData(
            score=42.5,
            backlinks_count=1200,
            domains_count=150,
            follows=900,
            nofollows=300,
            new_backlinks=45,
            lost_backlinks=10,
        ),
        serp_rows=[
            SerpResultData(
                position=1,
                domain="competitor.ru",
                url="https://competitor.ru/okna",
                traffic=2500,
                keyword_serp_features=["people_also_ask"],
            )
        ],
        gap_rows=[
            KeywordGapData(
                keyword="монтаж пластиковых окон",
                gap_type="missing",
                competitor_position=3,
                own_position=None,
                competitor_url="https://competitor.ru/okna",
                own_url=None,
                volume=3200,
                keyword_difficulty=47,
                intents=["commercial"],
            )
        ],
        page_rows=[
            DomainPageData(
                url="https://own.ru/okna",
                organic_positions=120,
                organic_traffic=2500,
                traffic_percent=12.5,
                intent_breakdown={"commercial": 4},
            )
        ],
        url_keyword_rows=[
            UrlKeywordData(
                keyword="пластиковые окна",
                position=3,
                position_previous=5,
                volume=12000,
                keyword_difficulty=47,
                intents=["commercial"],
                traffic=450,
                url="https://own.ru/okna",
            )
        ],
        change_rows=[
            PositionChangeData(
                change="rise",
                keyword="монтаж пластиковых окон",
                url="https://own.ru/montazh",
                position=12,
                position_previous=18,
            ),
            PositionChangeData(
                change="new",
                keyword="окна пвх",
                url="https://own.ru/okna",
                position=9,
            ),
        ],
    )


async def test_semrush_tools_success_cache_and_read_only(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    monkeypatch: Any,
) -> None:
    fake = _fake_semrush()
    _patch_factory(monkeypatch, fake)
    async with mcp_client(server_url) as session:
        project = await _create_project(session)
        project_id = project["id"]
        await _configure_v4(session)
        audit_before = await audit_entries(database)
        metrics = await call_tool(session, "get_keyword_metrics", {"project_id": project_id})
        cached_metrics = await call_tool(session, "get_keyword_metrics", {"project_id": project_id})
        overview = await call_tool(
            session,
            "get_domain_overview",
            {"project_id": project_id, "months": 1},
        )
        cached_overview = await call_tool(
            session,
            "get_domain_overview",
            {"project_id": project_id, "months": 1},
        )
        backlinks = await call_tool(session, "get_domain_backlinks", {"project_id": project_id})
        cached_backlinks = await call_tool(
            session,
            "get_domain_backlinks",
            {"project_id": project_id},
        )
        serp = await call_tool(
            session,
            "get_serp_features",
            {"project_id": project_id, "limit": 5},
        )
        cached_serp = await call_tool(
            session,
            "get_serp_features",
            {"project_id": project_id, "limit": 5},
        )
        gap = await call_tool(
            session,
            "get_keyword_gap",
            {"project_id": project_id, "competitor": "competitor.ru"},
        )
        cached_gap = await call_tool(
            session,
            "get_keyword_gap",
            {"project_id": project_id, "competitor": "competitor.ru"},
        )
        pages = await call_tool(session, "get_domain_pages", {"project_id": project_id})
        cached_pages = await call_tool(session, "get_domain_pages", {"project_id": project_id})
        url_keywords = await call_tool(
            session,
            "get_url_keywords",
            {"project_id": project_id, "url": " https://www.own.ru/okna/ "},
        )
        cached_url_keywords = await call_tool(
            session,
            "get_url_keywords",
            {"project_id": project_id, "url": "https://own.ru/okna"},
        )
        changes = await call_tool(
            session,
            "get_position_changes",
            {"project_id": project_id, "kind": "keywords"},
        )
        cached_changes = await call_tool(
            session,
            "get_position_changes",
            {"project_id": project_id, "kind": "keywords"},
        )
        rises = await call_tool(
            session,
            "get_position_changes",
            {"project_id": project_id, "kind": "keywords", "change": "rise"},
        )
        audit_after = await audit_entries(database)

    assert metrics["source"] == "semrush"
    assert metrics["requests"] == 1
    assert [item["keyword"] for item in metrics["items"]] == ["пластиковые окна", "монтаж окон"]
    assert metrics["items"][0]["keyword_difficulty"] == 47
    assert cached_metrics["source"] == "stored"
    assert cached_metrics["requests"] == 0
    assert fake.metric_calls == [["пластиковые окна", "монтаж окон"]]

    assert overview["domain"] == "own.ru"
    assert overview["source"] == "semrush"
    assert overview["latest"]["rank"] == 12
    assert cached_overview["source"] == "stored"
    assert len(fake.summary_calls) == 1

    assert backlinks["domain"] == "own.ru"
    assert backlinks["score"] == 42.5
    assert cached_backlinks["source"] == "stored"
    assert fake.backlinks_calls == ["own.ru"]

    assert serp["keyword"] == "пластиковые окна"
    assert serp["paa_present"] is True
    assert serp["results"][0]["position"] == 1
    assert cached_serp["source"] == "stored"
    assert fake.serp_calls == [("пластиковые окна", 5)]

    assert gap["competitor"] == "competitor.ru"
    assert gap["own_domain"] == "own.ru"
    assert gap["gap_type"] == "missing"
    assert gap["source"] == "semrush"
    assert gap["items"][0]["keyword"] == "монтаж пластиковых окон"
    assert gap["items"][0]["competitor_position"] == 3
    assert cached_gap["source"] == "stored"
    assert fake.gap_calls == [("competitor.ru", "own.ru", "missing", 50, 0)]

    assert pages["domain"] == "own.ru"
    assert pages["source"] == "semrush"
    assert pages["items"][0]["url"] == "https://own.ru/okna"
    assert pages["items"][0]["intent_breakdown"] == {"commercial": 4}
    assert cached_pages["source"] == "stored"
    assert fake.page_calls == [("own.ru", 100, 0)]

    assert url_keywords["url"] == "https://own.ru/okna"
    assert url_keywords["source"] == "semrush"
    assert url_keywords["items"][0]["keyword"] == "пластиковые окна"
    assert url_keywords["items"][0]["position_previous"] == 5
    assert cached_url_keywords["source"] == "stored"
    assert fake.url_keyword_calls == [("https://own.ru/okna", 100, 0)]

    assert changes["kind"] == "keywords"
    assert changes["domain"] == "own.ru"
    assert changes["source"] == "semrush"
    assert changes["summary"] == {"new": 1, "lost": 0, "rise": 1, "fall": 0}
    assert cached_changes["source"] == "stored"
    assert rises["source"] == "stored"
    assert [item["keyword"] for item in rises["items"]] == ["монтаж пластиковых окон"]
    assert rises["summary"] == {"new": 1, "lost": 0, "rise": 1, "fall": 0}
    assert fake.change_calls == [("keywords", "own.ru", None, 100, 0)]

    serialized = json.dumps(
        [
            metrics,
            overview,
            backlinks,
            serp,
            gap,
            pages,
            url_keywords,
            changes,
        ],
        ensure_ascii=False,
    )
    assert V4_KEY not in serialized
    assert audit_before == audit_after


async def test_semrush_tools_dry_run_limits_and_validation(
    server_url: str,
    database: Database,
    monkeypatch: Any,
) -> None:
    fake = _fake_semrush()
    _patch_factory(monkeypatch, fake)
    async with mcp_client(server_url) as session:
        project = await _create_project(session)
        no_site = await _create_project(session, name="Без сайта", site_url=None)
        await _configure_v4(session)
        project_id = project["id"]
        metrics_dry = await call_tool(
            session,
            "get_keyword_metrics",
            {"project_id": project_id, "dry_run": True},
        )
        gap_dry = await call_tool(
            session,
            "get_keyword_gap",
            {"project_id": project_id, "competitor": "competitor.ru", "dry_run": True},
        )
        bad_limits = [
            await session.call_tool(
                "get_domain_pages",
                {"project_id": project_id, "limit": 0},
            ),
            await session.call_tool(
                "get_domain_pages",
                {"project_id": project_id, "limit": 501},
            ),
            await session.call_tool(
                "get_keyword_gap",
                {"project_id": project_id, "competitor": "competitor.ru", "offset": -1},
            ),
            await session.call_tool(
                "get_url_keywords",
                {"project_id": project_id, "url": "https://own.ru/okna", "limit": 501},
            ),
            await session.call_tool(
                "get_position_changes",
                {"project_id": project_id, "limit": 0},
            ),
            await session.call_tool(
                "get_domain_overview",
                {"project_id": project_id, "months": 25},
            ),
            await session.call_tool(
                "get_keyword_gap",
                {"project_id": project_id, "competitor": "competitor.ru", "month": "2026-13"},
            ),
        ]
        no_site_gap = await session.call_tool(
            "get_keyword_gap",
            {"project_id": no_site["id"], "competitor": "competitor.ru"},
        )
        bad_url = await session.call_tool(
            "get_url_keywords",
            {"project_id": project_id, "url": "not-a-url"},
        )
        empty_competitor = await session.call_tool(
            "get_keyword_gap",
            {"project_id": project_id, "competitor": "   "},
        )
        empty_url = await session.call_tool(
            "get_url_keywords",
            {"project_id": project_id, "url": "   "},
        )

    assert metrics_dry["dry_run"] is True
    assert metrics_dry["requests"] == 1
    assert metrics_dry["estimated_units"] == 20.0
    assert metrics_dry["items"] == []
    assert gap_dry["dry_run"] is True
    assert gap_dry["estimated_units"] == 1000.0
    assert gap_dry["total"] == 50
    assert gap_dry["items"] == []
    assert fake.metric_calls == []
    assert fake.gap_calls == []
    for result in bad_limits:
        assert result.isError
    assert no_site_gap.isError
    assert "validation_failed:" in text_of(no_site_gap)
    assert bad_url.isError
    assert "validation_failed:" in text_of(bad_url)
    assert empty_competitor.isError
    assert "validation_failed:" in text_of(empty_competitor)
    assert empty_url.isError
    assert "validation_failed:" in text_of(empty_url)
    assert fake.page_calls == []
    assert fake.url_keyword_calls == []
    assert fake.change_calls == []


async def test_semrush_tools_module_not_available_and_isolation(
    server_url: str,
    database: Database,
    monkeypatch: Any,
) -> None:
    fake = _fake_semrush()
    _patch_factory(monkeypatch, fake)
    async with mcp_client(server_url) as session:
        project = await _create_project(session)
        project_id = project["id"]
        calls = [
            ("get_keyword_metrics", {"project_id": project_id}),
            ("get_domain_overview", {"project_id": project_id}),
            ("get_domain_backlinks", {"project_id": project_id}),
            ("get_serp_features", {"project_id": project_id}),
            ("get_keyword_gap", {"project_id": project_id, "competitor": "competitor.ru"}),
            ("get_domain_pages", {"project_id": project_id}),
            ("get_url_keywords", {"project_id": project_id, "url": "https://own.ru/okna"}),
            ("get_position_changes", {"project_id": project_id}),
        ]
        results = [await session.call_tool(name, args) for name, args in calls]
        projects = await call_tool(session, "list_projects", {})
        await _configure_v4(session)
        await call_tool(
            session,
            "update_service_settings",
            {"service": "semrush", "enabled": False},
        )
        disabled = await session.call_tool(
            "get_keyword_gap",
            {"project_id": project_id, "competitor": "competitor.ru"},
        )

    for result in results:
        assert result.isError
        text = text_of(result)
        assert "module_not_available:" in text
        assert '"module": "semrush"' in text
    assert disabled.isError
    assert "module_not_available:" in text_of(disabled)
    assert [item["id"] for item in projects] == [project_id]
    assert fake.metric_calls == []
    assert fake.summary_calls == []
    assert fake.backlinks_calls == []
    assert fake.serp_calls == []
    assert fake.gap_calls == []
    assert fake.page_calls == []
    assert fake.url_keyword_calls == []
    assert fake.change_calls == []


async def test_semrush_tools_provider_error_and_cooldown(
    server_url: str,
    database: Database,
    monkeypatch: Any,
) -> None:
    fake = _fake_semrush()
    fake.insights_error = ProviderError(
        ProviderKind.AUTH,
        f"Неверный ключ SemRush {V4_KEY}",
        provider="semrush",
    )
    _patch_factory(monkeypatch, fake)
    async with mcp_client(server_url) as session:
        project = await _create_project(session)
        project_id = project["id"]
        await _configure_v4(session)
        failed = await session.call_tool(
            "get_domain_pages",
            {"project_id": project_id},
        )
    assert failed.isError
    text = text_of(failed)
    assert "provider_error:" in text
    assert '"provider": "semrush"' in text
    assert '"code": "auth"' in text
    assert V4_KEY not in text
    assert len(fake.page_calls) == 1

    cooldown = ProviderCooldown(MemoryCache())
    await cooldown.trip("semrush", "auth", "Неверный ключ", ttl=600)
    fake = _fake_semrush()
    _patch_factory(monkeypatch, fake, cooldown=cooldown)
    async with mcp_client(server_url) as session:
        paused = await session.call_tool(
            "get_domain_pages",
            {"project_id": project_id},
        )
        pages = await call_tool(session, "list_projects", {})
    assert paused.isError
    paused_text = text_of(paused)
    assert "provider_error:" in paused_text
    assert '"code": "cooldown"' in paused_text
    assert fake.page_calls == []
    assert [item["id"] for item in pages] == [project_id]
