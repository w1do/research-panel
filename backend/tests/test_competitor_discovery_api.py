"""Automatic competitor discovery API and worker task."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.providers.base import CompetitorDomain, SerpItem, SerpResult
from research_panel.providers.registry import ProviderSet
from research_panel.tasks.research import run_competitor_discovery_task
from tests.conftest import create_project
from tests.fakes import FakeFactory, FakeKeys, FakeSemrush, FakeSerp, RecordingDispatcher


@pytest.fixture
async def discovery_dispatcher(app: FastAPI) -> AsyncIterator[RecordingDispatcher]:
    dispatcher = RecordingDispatcher()
    app.state.dispatcher = dispatcher
    yield dispatcher


async def test_discover_api_and_task_auto_adds_strong_candidate(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo", "аудит"])
    response = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert discovery_dispatcher.discoveries == [response.json()["id"]]
    conflict = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["details"]["discovery_id"] == response.json()["id"]

    serp = FakeSerp(
        result=SerpResult(
            organic=[
                SerpItem(1, "https://strong.ru/seo", "strong.ru", "SEO", "snippet"),
                SerpItem(2, "https://weak.ru/", "weak.ru", "Weak", "snippet"),
                SerpItem(3, "https://portal.ru/", "portal.ru", "Portal", "snippet"),
            ]
        )
    )
    keys = FakeKeys(
        competitors=[
            CompetitorDomain(domain="strong.ru", source="keysso", theme=40.0, common_keywords=10),
            CompetitorDomain(domain="portal.ru", source="keysso", pages_in_index=200000),
        ]
    )
    semrush = FakeSemrush(
        competitors=[
            CompetitorDomain(domain="strong.ru", source="semrush", common_keywords=30, organic_traffic=1000)
        ]
    )
    factory = FakeFactory(ProviderSet(serpapi=serp, keysso=keys, semrush=semrush))

    await asyncio.to_thread(
        run_competitor_discovery_task,
        response.json()["id"],
        settings=settings,
        provider_factory=factory,
    )

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    assert latest.status_code == 200, latest.text
    body = latest.json()
    assert body["status"] == "success"
    assert body["source_statuses"]["serpapi"]["items"] == 6
    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["strong.ru"]["status"] == "auto_added"
    assert by_domain["strong.ru"]["best_url"] == "https://strong.ru/seo"
    assert by_domain["weak.ru"]["status"] == "pending"
    assert "portal.ru" not in by_domain

    competitors = await auth_client.get(f"/api/projects/{project['id']}/competitors")
    strong = next(item for item in competitors.json() if item["domain"] == "strong.ru")
    assert strong["source"] == "auto"
    assert strong["score"] is not None
    assert strong["best_url"] == "https://strong.ru/seo"
    assert strong["discovered_at"] is not None


async def test_accept_and_reject_candidates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    response = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    discovery_id = response.json()["id"]
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[
                        SerpItem(1, "https://one.ru/", "one.ru", "One", "snippet"),
                        SerpItem(2, "https://two.ru/", "two.ru", "Two", "snippet"),
                    ]
                )
            ),
            keysso=FakeKeys(),
            semrush=FakeSemrush(),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        discovery_id,
        settings=settings,
        provider_factory=fake,
    )

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/{discovery_id}")
    candidates = latest.json()["candidates"]
    accept_id = candidates[0]["id"]
    reject_id = candidates[1]["id"]

    accepted = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/candidates/accept",
        json={"candidate_ids": [accept_id]},
    )
    assert accepted.status_code == 200
    assert len(accepted.json()["added"]) == 1
    assert accepted.json()["added"][0]["source"] == "serp"

    rejected = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/candidates/reject",
        json={"candidate_ids": [reject_id]},
    )
    assert rejected.status_code == 200
    assert rejected.json()["rejected"] == 1

    refreshed = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/{discovery_id}")
    statuses = {item["id"]: item["status"] for item in refreshed.json()["candidates"]}
    assert statuses[accept_id] == "accepted"
    assert statuses[reject_id] == "rejected"


async def test_partial_status_and_manual_competitor_is_preserved(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    from research_panel.providers.base import ProviderError, ProviderKind

    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": ["https://manual.ru"]},
    )
    response = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[SerpItem(2, "https://manual.ru/page", "manual.ru", "Manual", "snippet")]
                )
            ),
            keysso=FakeKeys(error=ProviderError(ProviderKind.UNAVAILABLE, "недоступен", provider="keysso")),
            semrush=FakeSemrush(
                competitors=[CompetitorDomain(domain="manual.ru", source="semrush", common_keywords=30)]
            ),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        response.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    body = latest.json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["keysso"]["status"] == "error"

    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    manual = [item for item in competitors if item["domain"] == "manual.ru"]
    assert len(manual) == 1
    assert manual[0]["source"] == "manual"
    assert manual[0]["score"] is None


async def test_rejected_candidate_is_not_offered_again(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    first = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(organic=[SerpItem(1, "https://weak.ru/", "weak.ru", "Weak", "snippet")])
            ),
            keysso=FakeKeys(),
            semrush=FakeSemrush(),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        first.json()["id"],
        settings=settings,
        provider_factory=fake,
    )
    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    candidate_id = latest.json()["candidates"][0]["id"]
    await auth_client.post(
        f"/api/projects/{project['id']}/competitors/candidates/reject",
        json={"candidate_ids": [candidate_id]},
    )

    second = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    await asyncio.to_thread(
        run_competitor_discovery_task,
        second.json()["id"],
        settings=settings,
        provider_factory=fake,
    )
    refreshed = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")

    assert refreshed.json()["id"] == second.json()["id"]
    assert refreshed.json()["candidates"] == []
