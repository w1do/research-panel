from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import ServiceName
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
from research_panel.providers.registry import ProviderSet
from tests.conftest import add_service_setting, create_project
from tests.fakes import FakeFactory, FakeSemrush

V4_KEY = "v4-secret-key-1234"


def _current_month() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m")


async def _configure_v4(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            None,
            api_key_v4=V4_KEY,
            api_version="v4",
        )


def _patch_factory(monkeypatch: pytest.MonkeyPatch, fake: FakeSemrush) -> None:
    factory = FakeFactory(ProviderSet(semrush=fake))
    monkeypatch.setattr(
        "research_panel.services.semrush_insights.ConfiguredProviderFactory",
        lambda configs, settings: factory,
    )


async def _project(
    auth_client: AsyncClient,
    *,
    site_url: str | None = "https://own.ru",
    name: str = "Мой проект",
) -> int:
    body = await create_project(
        auth_client,
        name=name,
        site_url=site_url,
        queries=["пластиковые окна", "монтаж окон"],
        main_query="пластиковые окна",
    )
    return int(body["id"])


async def test_semrush_endpoints_require_token(client: AsyncClient) -> None:
    assert (await client.post("/api/projects/1/semrush/keyword-metrics", json={})).status_code == 401
    assert (await client.get("/api/projects/1/semrush/domains/competitor.ru/overview")).status_code == 401
    assert (await client.get("/api/projects/1/semrush/domains/competitor.ru/backlinks")).status_code == 401
    assert (await client.get("/api/projects/1/semrush/serp")).status_code == 401
    assert (
        await client.get("/api/projects/1/semrush/gap", params={"competitor": "competitor.ru"})
    ).status_code == 401
    assert (await client.get("/api/projects/1/semrush/domains/competitor.ru/pages")).status_code == 401
    assert (
        await client.get(
            "/api/projects/1/semrush/url-keywords",
            params={"url": "https://own.ru/okna"},
        )
    ).status_code == 401
    assert (await client.get("/api/projects/1/semrush/changes")).status_code == 401


async def test_semrush_endpoints_return_module_not_available(
    auth_client: AsyncClient,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    fake = FakeSemrush()
    _patch_factory(monkeypatch, fake)

    calls = [
        auth_client.post(f"/api/projects/{project_id}/semrush/keyword-metrics", json={}),
        auth_client.get(f"/api/projects/{project_id}/semrush/domains/competitor.ru/overview"),
        auth_client.get(f"/api/projects/{project_id}/semrush/domains/competitor.ru/backlinks"),
        auth_client.get(f"/api/projects/{project_id}/semrush/serp"),
        auth_client.get(
            f"/api/projects/{project_id}/semrush/gap",
            params={"competitor": "competitor.ru"},
        ),
        auth_client.get(f"/api/projects/{project_id}/semrush/domains/competitor.ru/pages"),
        auth_client.get(
            f"/api/projects/{project_id}/semrush/url-keywords",
            params={"url": "https://own.ru/okna"},
        ),
        auth_client.get(f"/api/projects/{project_id}/semrush/changes"),
    ]
    for call in calls:
        response = await call
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "module_not_available"
        assert error["details"]["module"] == "semrush"

    assert fake.metric_calls == []
    assert fake.summary_calls == []
    assert fake.backlinks_calls == []
    assert fake.serp_calls == []
    assert fake.gap_calls == []
    assert fake.page_calls == []
    assert fake.url_keyword_calls == []
    assert fake.change_calls == []


async def test_keyword_metrics_endpoint_dry_run_success_and_cache(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        metrics={
            "пластиковые окна": KeywordMetricData(
                keyword="пластиковые окна",
                search_volume=18100,
                keyword_difficulty=47,
                intents=["commercial"],
            ),
            "монтаж окон": KeywordMetricData(
                keyword="монтаж окон",
                search_volume=3200,
                keyword_difficulty=33,
            ),
        }
    )
    _patch_factory(monkeypatch, fake)

    dry = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"dry_run": True},
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True
    assert dry.json()["requests"] == 1
    assert dry.json()["total"] == 2
    assert dry.json()["estimated_units"] == 20.0
    assert dry.json()["items"] == []
    assert fake.metric_calls == []

    first = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"month": _current_month()},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["source"] == "semrush"
    assert body["requests"] == 1
    assert [item["keyword"] for item in body["items"]] == ["пластиковые окна", "монтаж окон"]
    assert body["items"][0]["keyword_difficulty"] == 47
    assert body["fetched_at"] is not None
    assert V4_KEY not in first.text

    second = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"month": _current_month()},
    )
    assert second.status_code == 200
    assert second.json()["source"] == "stored"
    assert second.json()["requests"] == 0
    assert len(fake.metric_calls) == 1


async def test_keyword_metrics_endpoint_validates_input(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush()
    _patch_factory(monkeypatch, fake)

    bad_month = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"month": "2026-13"},
    )
    assert bad_month.status_code == 422
    assert bad_month.json()["error"]["code"] == "validation_failed"

    foreign = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"query_ids": [999999]},
    )
    assert foreign.status_code == 422
    assert foreign.json()["error"]["code"] == "validation_failed"

    empty = await auth_client.post(
        f"/api/projects/{project_id}/semrush/keyword-metrics",
        json={"keywords": ["   "]},
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "validation_failed"
    assert fake.metric_calls == []


async def test_domain_overview_and_backlinks_endpoints(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        summary_data=DomainMetricData(
            month=_current_month(),
            rank=12,
            organic_positions=4500,
            organic_traffic=120000,
            positions_top3=120,
            positions_top4_10=450,
            positions_top11_20=600,
            new_keywords=80,
            lost_keywords=30,
            branded_traffic=15000,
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
    )
    _patch_factory(monkeypatch, fake)

    overview = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/overview",
        params={"months": 1},
    )
    assert overview.status_code == 200
    body = overview.json()
    assert body["domain"] == "competitor.ru"
    assert body["source"] == "semrush"
    assert body["latest"]["month"] == _current_month()
    assert body["latest"]["rank"] == 12
    assert body["latest"]["organic_traffic"] == 120000
    assert len(body["history"]) == 1
    assert body["warnings"] == []
    assert V4_KEY not in overview.text
    assert fake.summary_calls == [("competitor.ru", _current_month())]
    assert fake.trend_calls == []

    cached = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/overview",
        params={"months": 1},
    )
    assert cached.status_code == 200
    assert cached.json()["source"] == "stored"
    assert len(fake.summary_calls) == 1

    backlinks = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/backlinks",
    )
    assert backlinks.status_code == 200
    links = backlinks.json()
    assert links["domain"] == "competitor.ru"
    assert links["score"] == 42.5
    assert links["backlinks_count"] == 1200
    assert links["domains_count"] == 150
    assert links["follows"] == 900
    assert links["nofollows"] == 300
    assert links["new_backlinks"] == 45
    assert links["lost_backlinks"] == 10
    assert links["source"] == "semrush"
    assert links["fetched_at"] is not None
    assert V4_KEY not in backlinks.text

    cached_links = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/backlinks",
    )
    assert cached_links.json()["source"] == "stored"
    assert fake.backlinks_calls == ["competitor.ru"]


async def test_serp_endpoint_defaults_and_validation(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        serp_rows=[
            SerpResultData(
                position=1,
                domain="competitor.ru",
                url="https://competitor.ru/okna",
                traffic=2500,
                keyword_serp_features=["people_also_ask"],
            ),
            SerpResultData(
                position=2,
                domain="own.ru",
                url="https://own.ru/okna",
                traffic=1800,
                keyword_serp_features=["ai_overview"],
                serp_feature="ai_overview",
            ),
        ]
    )
    _patch_factory(monkeypatch, fake)

    response = await auth_client.get(
        f"/api/projects/{project_id}/semrush/serp",
        params={"limit": 5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["keyword"] == "пластиковые окна"
    assert body["source"] == "semrush"
    assert body["paa_present"] is True
    assert body["ai_overview_present"] is True
    assert [item["position"] for item in body["results"]] == [1, 2]
    assert body["results"][1]["serp_feature"] == "ai_overview"
    assert V4_KEY not in response.text
    assert fake.serp_calls == [("пластиковые окна", 5)]

    cached = await auth_client.get(
        f"/api/projects/{project_id}/semrush/serp",
        params={"limit": 1},
    )
    assert cached.status_code == 200
    assert cached.json()["source"] == "stored"
    assert [item["position"] for item in cached.json()["results"]] == [1]
    assert len(fake.serp_calls) == 1

    bad_limit = await auth_client.get(
        f"/api/projects/{project_id}/semrush/serp",
        params={"limit": 101},
    )
    assert bad_limit.status_code == 422
    assert bad_limit.json()["error"]["code"] == "validation_failed"

    bad_month = await auth_client.get(
        f"/api/projects/{project_id}/semrush/serp",
        params={"month": "2026-13"},
    )
    assert bad_month.status_code == 422
    assert bad_month.json()["error"]["code"] == "validation_failed"


async def test_domain_overview_validates_months(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush()
    _patch_factory(monkeypatch, fake)

    too_deep = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/overview",
        params={"months": 25},
    )
    assert too_deep.status_code == 422
    assert too_deep.json()["error"]["code"] == "validation_failed"
    assert fake.summary_calls == []


async def test_provider_error_returns_502_without_secret(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        insights_error=ProviderError(
            ProviderKind.AUTH,
            f"Неверный ключ SemRush {V4_KEY}",
            provider="semrush",
        ),
    )
    _patch_factory(monkeypatch, fake)

    response = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/competitor.ru/backlinks",
    )
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "provider_error"
    assert body["error"]["details"] == {"provider": "semrush", "code": "auth"}
    assert V4_KEY not in response.text


async def test_unknown_project_returns_404(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSemrush()
    _patch_factory(monkeypatch, fake)
    response = await auth_client.get("/api/projects/999999/semrush/serp")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_gap_pages_url_keywords_and_changes_endpoints(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        gap_rows=[
            KeywordGapData(
                keyword="монтаж пластиковых окон",
                gap_type="missing",
                competitor_position=3,
                own_position=None,
                competitor_url="https://competitor.ru/okna",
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
            PositionChangeData(change="lost", keyword="старые окна", position_previous=15),
        ],
    )
    _patch_factory(monkeypatch, fake)

    dry = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru", "dry_run": True},
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True
    assert dry.json()["estimated_units"] == 1000.0
    assert dry.json()["items"] == []
    assert fake.gap_calls == []

    gap = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru"},
    )
    assert gap.status_code == 200
    body = gap.json()
    assert body["competitor"] == "competitor.ru"
    assert body["own_domain"] == "own.ru"
    assert body["gap_type"] == "missing"
    assert body["source"] == "semrush"
    assert body["items"][0]["keyword"] == "монтаж пластиковых окон"
    assert body["items"][0]["competitor_position"] == 3
    assert body["items"][0]["own_url"] is None
    assert body["fetched_at"] is not None
    assert V4_KEY not in gap.text

    cached_gap = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru"},
    )
    assert cached_gap.json()["source"] == "stored"
    assert len(fake.gap_calls) == 1

    pages = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/own.ru/pages",
        params={"limit": 50, "offset": 0},
    )
    assert pages.status_code == 200
    page_body = pages.json()
    assert page_body["domain"] == "own.ru"
    assert page_body["source"] == "semrush"
    assert page_body["limit"] == 50
    assert page_body["offset"] == 0
    assert page_body["items"][0]["url"] == "https://own.ru/okna"
    assert page_body["items"][0]["intent_breakdown"] == {"commercial": 4}
    assert V4_KEY not in pages.text
    cached_pages = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/own.ru/pages",
        params={"limit": 50, "offset": 0},
    )
    assert cached_pages.json()["source"] == "stored"

    keywords = await auth_client.get(
        f"/api/projects/{project_id}/semrush/url-keywords",
        params={"url": "https://www.own.ru/okna/"},
    )
    assert keywords.status_code == 200
    keyword_body = keywords.json()
    assert keyword_body["url"] == "https://own.ru/okna"
    assert keyword_body["source"] == "semrush"
    assert keyword_body["items"][0]["keyword"] == "пластиковые окна"
    assert keyword_body["items"][0]["position_previous"] == 5
    assert V4_KEY not in keywords.text
    cached_keywords = await auth_client.get(
        f"/api/projects/{project_id}/semrush/url-keywords",
        params={"url": "https://own.ru/okna"},
    )
    assert cached_keywords.json()["source"] == "stored"

    changes = await auth_client.get(f"/api/projects/{project_id}/semrush/changes")
    assert changes.status_code == 200
    change_body = changes.json()
    assert change_body["kind"] == "keywords"
    assert change_body["domain"] == "own.ru"
    assert change_body["source"] == "semrush"
    assert len(change_body["items"]) == 3
    assert change_body["summary"] == {"new": 1, "lost": 1, "rise": 1, "fall": 0}
    assert V4_KEY not in changes.text
    rises = await auth_client.get(
        f"/api/projects/{project_id}/semrush/changes",
        params={"change": "rise"},
    )
    assert rises.json()["source"] == "stored"
    assert [item["keyword"] for item in rises.json()["items"]] == ["монтаж пластиковых окон"]
    assert rises.json()["summary"] == {"new": 1, "lost": 1, "rise": 1, "fall": 0}
    pages_changes = await auth_client.get(
        f"/api/projects/{project_id}/semrush/changes",
        params={"kind": "pages"},
    )
    assert pages_changes.json()["kind"] == "pages"
    assert pages_changes.json()["source"] == "semrush"
    assert [call[0] for call in fake.change_calls] == ["keywords", "pages"]


async def test_gap_pages_url_keywords_and_changes_validate_input(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    no_site_id = await _project(auth_client, name="Без сайта", site_url=None)
    await _configure_v4(database, settings)
    fake = FakeSemrush()
    _patch_factory(monkeypatch, fake)

    bad_gap_limit = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru", "limit": 501},
    )
    bad_gap_offset = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru", "offset": -1},
    )
    bad_gap_type = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru", "gap_type": "weird"},
    )
    bad_gap_month = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru", "month": "2026-13"},
    )
    missing_competitor = await auth_client.get(f"/api/projects/{project_id}/semrush/gap")
    no_site = await auth_client.get(
        f"/api/projects/{no_site_id}/semrush/gap",
        params={"competitor": "competitor.ru"},
    )
    bad_pages_limit = await auth_client.get(
        f"/api/projects/{project_id}/semrush/domains/own.ru/pages",
        params={"limit": 0},
    )
    bad_url = await auth_client.get(
        f"/api/projects/{project_id}/semrush/url-keywords",
        params={"url": "not-a-url"},
    )
    bad_kind = await auth_client.get(
        f"/api/projects/{project_id}/semrush/changes",
        params={"kind": "weird"},
    )
    bad_change = await auth_client.get(
        f"/api/projects/{project_id}/semrush/changes",
        params={"change": "up"},
    )
    bad_changes_limit = await auth_client.get(
        f"/api/projects/{project_id}/semrush/changes",
        params={"limit": 501},
    )

    for response in (
        bad_gap_limit,
        bad_gap_offset,
        bad_gap_type,
        bad_gap_month,
        missing_competitor,
        no_site,
        bad_pages_limit,
        bad_url,
        bad_kind,
        bad_change,
        bad_changes_limit,
    ):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_failed"
    assert fake.gap_calls == []
    assert fake.page_calls == []
    assert fake.url_keyword_calls == []
    assert fake.change_calls == []


async def test_gap_provider_error_returns_502_without_secret(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await _project(auth_client)
    await _configure_v4(database, settings)
    fake = FakeSemrush(
        insights_error=ProviderError(
            ProviderKind.AUTH,
            f"Неверный ключ SemRush {V4_KEY}",
            provider="semrush",
        )
    )
    _patch_factory(monkeypatch, fake)

    response = await auth_client.get(
        f"/api/projects/{project_id}/semrush/gap",
        params={"competitor": "competitor.ru"},
    )
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "provider_error"
    assert body["error"]["details"] == {"provider": "semrush", "code": "auth"}
    assert V4_KEY not in response.text
