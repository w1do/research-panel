"""Automatic competitor discovery API and worker task."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any, cast

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.audit_log import AuditLog
from research_panel.models.competitor_discovery import CompetitorCandidate, CompetitorDiscovery
from research_panel.models.enums import Actor, CandidateStatus, DiscoveryStatus, ServiceName
from research_panel.models.project import Project
from research_panel.providers.base import (
    CompetitorDomain,
    DomainBacklinksData,
    ProviderError,
    ProviderKind,
    SerpItem,
    SerpResult,
)
from research_panel.providers.registry import ProviderSet
from research_panel.services.competitor_discovery_service import CompetitorDiscoveryService
from research_panel.tasks.research import run_competitor_discovery_task
from tests.conftest import add_service_setting, create_project
from tests.fakes import FakeFactory, FakeKeys, FakeSemrush, FakeSerp, RecordingDispatcher


@pytest.fixture
async def discovery_dispatcher(app: FastAPI) -> AsyncIterator[RecordingDispatcher]:
    dispatcher = RecordingDispatcher()
    app.state.dispatcher = dispatcher
    yield dispatcher


async def _seed_calibration_history(
    database: Database,
    project_id: int,
    discovery_id: int,
    *,
    pending: bool = False,
) -> None:
    async with database.session() as session:
        discovery = await session.get(CompetitorDiscovery, discovery_id)
        assert discovery is not None
        discovery.status = DiscoveryStatus.SUCCESS
        for index in range(3):
            session.add(
                CompetitorCandidate(
                    project_id=project_id,
                    discovery_id=discovery_id,
                    domain=f"history-accepted-{index}.ru",
                    url=f"https://history-accepted-{index}.ru/",
                    score=0.8,
                    sources=["serp", "keysso"],
                    signals={
                        "serp_frequency": 0.1,
                        "theme": 45,
                        "common_keywords": 30,
                        "avg_position": 1.5,
                    },
                    reason="Принят.",
                    status="accepted",
                )
            )
            session.add(
                CompetitorCandidate(
                    project_id=project_id,
                    discovery_id=discovery_id,
                    domain=f"history-rejected-{index}.ru",
                    url=f"https://history-rejected-{index}.ru/",
                    score=0.2,
                    sources=["serp"],
                    signals={
                        "serp_frequency": 1.0,
                        "theme": 5,
                        "common_keywords": 2,
                        "avg_position": 9.0,
                    },
                    reason="Отклонён.",
                    status="rejected",
                )
            )
        if pending:
            session.add(
                CompetitorCandidate(
                    project_id=project_id,
                    discovery_id=discovery_id,
                    domain="pending.ru",
                    url="https://pending.ru/",
                    score=0.4,
                    sources=["serp"],
                    signals={
                        "serp_frequency": 1.0,
                        "theme": 5,
                        "common_keywords": 2,
                        "avg_position": 9.0,
                    },
                    reason="Найден в выдаче.",
                    status="pending",
                )
            )
        await session.commit()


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
    assert body["stats"]["configured_min_sources"] == 2
    assert body["stats"]["effective_min_sources"] == 2
    assert body["stats"]["autoadd_threshold"] == 0.5
    assert body["stats"]["degraded"] is False
    assert body["stats"]["failed_sources"] == []
    assert body["stats"]["alive_sources"] == ["keysso", "semrush", "serpapi"]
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


async def test_recalibrate_pending_candidates_with_history(
    auth_client: AsyncClient,
    database: Database,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    discovery_id = started.json()["id"]

    async with database.session() as session:
        discovery = await session.get(CompetitorDiscovery, discovery_id)
        assert discovery is not None
        accepted = [
            CompetitorCandidate(
                project_id=project["id"],
                discovery_id=discovery_id,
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
                status="accepted",
            )
            for index in range(3)
        ]
        rejected = [
            CompetitorCandidate(
                project_id=project["id"],
                discovery_id=discovery_id,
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
                status="rejected",
            )
            for index in range(3)
        ]
        pending = CompetitorCandidate(
            project_id=project["id"],
            discovery_id=discovery_id,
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
            status="pending",
        )
        session.add_all([*accepted, *rejected, pending])
        await session.commit()

    response = await auth_client.post(f"/api/projects/{project['id']}/competitor-discovery/recalibrate")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["calibration"]["active"] is True
    assert body["calibration"]["n_pos"] == 3
    assert body["calibration"]["n_neg"] == 3
    assert body["calibration"]["threshold"] == 0.5
    rescored = next(item for item in body["candidates"] if item["domain"] == "pending.ru")
    assert rescored["score"] < 0.5
    assert "штраф" in rescored["reason"].lower()

    async with database.session() as session:
        audit = (
            await session.execute(select(AuditLog).where(AuditLog.action == "competitor.recalibrate"))
        ).scalar_one()
    assert audit.actor is Actor.UI


async def test_discovery_applies_project_calibration(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    first = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    async with database.session() as session:
        discovery = await session.get(CompetitorDiscovery, first.json()["id"])
        assert discovery is not None
        discovery.status = DiscoveryStatus.SUCCESS
        for index in range(3):
            session.add(
                CompetitorCandidate(
                    project_id=project["id"],
                    discovery_id=discovery.id,
                    domain=f"history-accepted-{index}.ru",
                    url=f"https://history-accepted-{index}.ru/",
                    score=0.8,
                    sources=["serp", "keysso"],
                    signals={
                        "serp_frequency": 0.1,
                        "theme": 45,
                        "common_keywords": 30,
                        "avg_position": 1.5,
                    },
                    reason="Принят.",
                    status="accepted",
                )
            )
            session.add(
                CompetitorCandidate(
                    project_id=project["id"],
                    discovery_id=discovery.id,
                    domain=f"history-rejected-{index}.ru",
                    url=f"https://history-rejected-{index}.ru/",
                    score=0.2,
                    sources=["serp"],
                    signals={
                        "serp_frequency": 1.0,
                        "theme": 5,
                        "common_keywords": 2,
                        "avg_position": 9.0,
                    },
                    reason="Отклонён.",
                    status="rejected",
                )
            )
        await session.commit()

    second = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[SerpItem(9, "https://pending.ru/", "pending.ru", "Pending", "snippet")]
                )
            ),
            keysso=FakeKeys(),
            semrush=FakeSemrush(),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        second.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    body = latest.json()
    assert body["id"] == second.json()["id"]
    assert body["calibration"]["active"] is True
    assert body["calibration"]["threshold"] == 0.5
    pending = next(item for item in body["candidates"] if item["domain"] == "pending.ru")
    assert "штраф" in pending["reason"].lower()


async def test_calibration_opt_out_disables_penalty(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    first = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    await _seed_calibration_history(database, project["id"], first.json()["id"])
    patched = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"extra_features": {"competitor_calibration": False}},
    )
    assert patched.status_code == 200, patched.text

    second = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[SerpItem(9, "https://pending.ru/", "pending.ru", "Pending", "snippet")]
                )
            ),
            keysso=FakeKeys(),
            semrush=FakeSemrush(),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        second.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    body = latest.json()
    assert body["calibration"]["active"] is False
    assert body["calibration"]["threshold"] == 0.5
    pending = next(item for item in body["candidates"] if item["domain"] == "pending.ru")
    assert "штраф" not in pending["reason"].lower()


async def test_recalibrate_respects_project_opt_out(
    auth_client: AsyncClient,
    database: Database,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    await _seed_calibration_history(
        database,
        project["id"],
        started.json()["id"],
        pending=True,
    )
    patched = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"extra_features": {"competitor_calibration": False}},
    )
    assert patched.status_code == 200, patched.text

    response = await auth_client.post(f"/api/projects/{project['id']}/competitor-discovery/recalibrate")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["calibration"]["active"] is False
    assert body["calibration"]["threshold"] == 0.5
    assert body["calibration"]["weights"] == {
        "serp_frequency": 0.45,
        "theme": 0.25,
        "common_keywords": 0.15,
        "position": 0.15,
    }
    pending = next(item for item in body["candidates"] if item["domain"] == "pending.ru")
    assert "штраф" not in pending["reason"].lower()


async def test_empty_extra_features_keeps_calibration_active(
    auth_client: AsyncClient,
    database: Database,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    await _seed_calibration_history(
        database,
        project["id"],
        started.json()["id"],
        pending=True,
    )
    patched = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"extra_features": {}},
    )
    assert patched.status_code == 200, patched.text

    response = await auth_client.post(f"/api/projects/{project['id']}/competitor-discovery/recalibrate")

    assert response.status_code == 200, response.text
    assert response.json()["calibration"]["active"] is True


async def test_none_extra_features_keeps_calibration_active(
    database: Database,
    settings: Settings,
) -> None:
    project = Project(name="none-extra-features", extra_features=cast(Any, None))
    candidates = [
        CompetitorCandidate(
            project_id=1,
            discovery_id=1,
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
        for index in range(3)
    ] + [
        CompetitorCandidate(
            project_id=1,
            discovery_id=1,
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
        for index in range(3)
    ]
    async with database.session() as session:
        service = CompetitorDiscoveryService(session, settings)
        calibration = service._calibration(
            candidates=candidates,
            manual_domains=set(),
            row=None,
            project=project,
        )

    assert calibration.active is True


async def test_single_live_source_auto_adds_strong_candidate(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                error=ProviderError(ProviderKind.AUTH, "нет ключа", provider="serpapi"),
            ),
            keysso=FakeKeys(
                competitors=[
                    CompetitorDomain(domain="strong.ru", source="keysso", theme=50.0, common_keywords=20)
                ]
            ),
            semrush=FakeSemrush(
                error=ProviderError(ProviderKind.QUOTA, "квота исчерпана", provider="semrush"),
            ),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["serpapi"]["status"] == "error"
    assert body["source_statuses"]["semrush"]["status"] == "error"
    assert body["source_statuses"]["keysso"]["status"] == "success"
    assert body["stats"]["configured_min_sources"] == 2
    assert body["stats"]["effective_min_sources"] == 1
    assert body["stats"]["degraded"] is True
    assert body["stats"]["alive_sources"] == ["keysso"]
    assert body["stats"]["failed_sources"] == ["semrush", "serpapi"]
    assert "semrush" in body["stats"]["degraded_reason"]
    assert body["stats"]["auto_added"] == 1

    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["strong.ru"]["status"] == "auto_added"
    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert [(item["domain"], item["source"]) for item in competitors] == [("strong.ru", "auto")]


async def test_two_live_sources_keep_min_sources_after_semrush_failure(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[
                        SerpItem(2, "https://strong.ru/seo", "strong.ru", "SEO", "snippet"),
                        SerpItem(4, "https://keysso-only.ru/", "keysso-only.ru", "Keysso", "snippet"),
                    ]
                )
            ),
            keysso=FakeKeys(
                competitors=[
                    CompetitorDomain(domain="strong.ru", source="keysso", theme=40.0, common_keywords=10)
                ]
            ),
            semrush=FakeSemrush(
                error=ProviderError(ProviderKind.UNAVAILABLE, "недоступен", provider="semrush"),
            ),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["semrush"]["status"] == "error"
    assert body["stats"]["effective_min_sources"] == 2
    assert body["stats"]["degraded"] is True
    assert body["stats"]["failed_sources"] == ["semrush"]
    assert body["stats"]["autoadd_threshold"] == 0.5

    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["strong.ru"]["status"] == "auto_added"
    assert by_domain["keysso-only.ru"]["status"] == "pending"


async def test_weak_candidate_is_not_auto_added_with_single_source(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                error=ProviderError(ProviderKind.AUTH, "нет ключа", provider="serpapi"),
            ),
            keysso=FakeKeys(
                competitors=[
                    CompetitorDomain(domain="weak.ru", source="keysso", theme=25.0, common_keywords=10)
                ]
            ),
            semrush=FakeSemrush(
                error=ProviderError(ProviderKind.QUOTA, "квота исчерпана", provider="semrush"),
            ),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["stats"]["effective_min_sources"] == 1
    assert body["stats"]["autoadd_threshold"] == pytest.approx(0.6)
    assert body["stats"]["auto_added"] == 0

    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["weak.ru"]["status"] == "pending"
    assert by_domain["weak.ru"]["score"] == pytest.approx(0.5)
    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert competitors == []


async def test_manual_single_source_setting_keeps_threshold_without_bonus(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    response = await auth_client.patch("/api/settings/app", json={"competitor_min_sources": 1})
    assert response.status_code == 200, response.text

    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    fake = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[SerpItem(1, "https://serp-only.ru/seo", "serp-only.ru", "SEO", "snippet")]
                )
            ),
            keysso=FakeKeys(),
            semrush=FakeSemrush(),
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=fake,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["stats"]["configured_min_sources"] == 1
    assert body["stats"]["effective_min_sources"] == 1
    assert body["stats"]["autoadd_threshold"] == 0.5
    assert body["stats"]["degraded"] is False
    assert body["stats"]["degraded_reason"] is None
    assert body["stats"]["failed_sources"] == []

    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["serp-only.ru"]["status"] == "auto_added"


async def _configure_semrush_v4(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            None,
            api_key_v4="v4-secret-key-1234",
            api_version="v4",
        )


async def test_backlinks_authority_enriches_top_candidates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _configure_semrush_v4(database, settings)
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    serp = FakeSerp(
        result=SerpResult(organic=[SerpItem(1, "https://strong.ru/seo", "strong.ru", "SEO", "snippet")])
    )
    semrush = FakeSemrush(
        backlinks_data=DomainBacklinksData(
            score=50.0,
            backlinks_count=100,
            domains_count=200,
        )
    )
    factory = FakeFactory(ProviderSet(serpapi=serp, keysso=FakeKeys(), semrush=semrush))
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=factory,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    by_domain = {item["domain"]: item for item in body["candidates"]}
    strong = by_domain["strong.ru"]
    assert strong["signals"]["backlinks_score"] == 50.0
    assert strong["signals"]["backlinks_count"] == 100
    assert strong["signals"]["backlinks_domains"] == 200
    assert strong["signals"]["authority"] == pytest.approx(0.5)
    assert "Авторитет домена по SemRush: 50/100." in strong["reason"]
    assert strong["score"] == pytest.approx(0.6071, abs=0.0002)
    assert body["source_statuses"]["semrush_backlinks"]["status"] == "success"
    assert body["source_statuses"]["semrush_backlinks"]["items"] == 1
    assert body["stats"]["semrush_backlinks"]["status"] == "success"
    assert body["stats"]["semrush_backlinks"]["candidates"] == 1
    assert body["stats"]["semrush_backlinks"]["enriched"] == 1
    assert semrush.backlinks_calls == ["strong.ru"]


async def test_backlinks_are_requested_for_no_more_than_ten_candidates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _configure_semrush_v4(database, settings)
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    organic = [
        SerpItem(index + 1, f"https://site{index}.ru/", f"site{index}.ru", "SEO", "snippet")
        for index in range(12)
    ]
    semrush = FakeSemrush(
        backlinks_data=DomainBacklinksData(score=30.0, domains_count=50, backlinks_count=60),
    )
    factory = FakeFactory(
        ProviderSet(serpapi=FakeSerp(result=SerpResult(organic=organic)), keysso=FakeKeys(), semrush=semrush)
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=factory,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert len(body["candidates"]) == 12
    assert len(semrush.backlinks_calls) == 10
    assert body["source_statuses"]["semrush_backlinks"]["items"] == 10
    assert body["stats"]["semrush_backlinks"]["candidates"] == 10


async def test_backlinks_error_does_not_cancel_discovery(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _configure_semrush_v4(database, settings)
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    semrush = FakeSemrush(
        insights_error=ProviderError(ProviderKind.UNAVAILABLE, "backlinks down", provider="semrush"),
    )
    factory = FakeFactory(
        ProviderSet(
            serpapi=FakeSerp(
                result=SerpResult(
                    organic=[SerpItem(1, "https://strong.ru/seo", "strong.ru", "SEO", "snippet")]
                )
            ),
            keysso=FakeKeys(),
            semrush=semrush,
        )
    )
    await asyncio.to_thread(
        run_competitor_discovery_task,
        started.json()["id"],
        settings=settings,
        provider_factory=factory,
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["semrush_backlinks"]["status"] == "error"
    assert "backlinks down" in body["source_statuses"]["semrush_backlinks"]["error"]
    assert {item["domain"] for item in body["candidates"]} == {"strong.ru"}
    assert "backlinks_score" not in body["candidates"][0]["signals"]
