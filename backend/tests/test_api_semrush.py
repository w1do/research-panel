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
    KeywordMetricData,
    ProviderError,
    ProviderKind,
    SerpResultData,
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


async def _project(auth_client: AsyncClient, *, site_url: str = "https://own.ru") -> int:
    body = await create_project(
        auth_client,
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
