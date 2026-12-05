"""Content brief API endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from research_panel.api.deps import get_dispatcher
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RunStatus
from research_panel.repositories.query import QueryRepository
from research_panel.services.run import RunService
from tests.conftest import create_project
from tests.fakes import RecordingDispatcher
from tests.monitoring_data import insert_run, insert_snapshot, snapshot_data
from tests.scenario import prepare_project, provider_set, run_research


@pytest.fixture(autouse=True)
def recording_dispatcher(app: FastAPI) -> AsyncIterator[RecordingDispatcher]:
    dispatcher = RecordingDispatcher()
    app.dependency_overrides[get_dispatcher] = lambda: dispatcher
    yield dispatcher
    app.dependency_overrides.pop(get_dispatcher, None)


async def _run_with_cluster(database: Database, settings: Settings) -> tuple[int, str]:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
    return run_id, analysis.clusters[0].id


async def test_briefs_require_token(client: AsyncClient) -> None:
    assert (await client.get("/api/runs/1/briefs")).status_code == 401
    assert (await client.get("/api/briefs/1")).status_code == 401
    response = await client.post("/api/runs/1/briefs", json={})
    assert response.status_code == 401


async def test_create_list_and_get_brief(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    run_id, cluster_id = await _run_with_cluster(database, settings)

    created = await auth_client.post(
        f"/api/runs/{run_id}/briefs",
        json={"cluster_id": cluster_id},
    )

    assert created.status_code == 202
    body = created.json()
    assert body["status"] == "pending"
    assert body["cluster_id"] == cluster_id
    assert body["run_id"] == run_id
    assert body["payload"] is None
    assert recording_dispatcher.briefs == [body["id"]]

    listed = await auth_client.get(f"/api/runs/{run_id}/briefs")
    detail = await auth_client.get(f"/api/briefs/{body['id']}")

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [body["id"]]
    assert detail.status_code == 200
    assert detail.json()["id"] == body["id"]


async def test_create_brief_without_body_picks_first_cluster(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    run_id, _ = await _run_with_cluster(database, settings)

    response = await auth_client.post(f"/api/runs/{run_id}/briefs")

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["target_keyword"]


async def test_unknown_cluster_returns_404(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    run_id, _ = await _run_with_cluster(database, settings)

    response = await auth_client.post(
        f"/api/runs/{run_id}/briefs",
        json={"cluster_id": "missing-cluster"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_missing_snapshot_returns_409(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    async with database.session() as session:
        run = await insert_run(
            session,
            project_id=project["id"],
            query_id=project["queries"][0]["id"],
            status=RunStatus.SUCCESS,
            created_at=datetime.now(tz=UTC),
            finished_at=datetime.now(tz=UTC),
        )
        await session.commit()
        run_id = run.id

    response = await auth_client.post(f"/api/runs/{run_id}/briefs", json={})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "snapshot_not_found"


async def test_missing_llm_returns_422(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings, with_services=False)
    async with database.session() as session:
        query_id = (await QueryRepository(session).list_by_project(project_id))[0].id
        run = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            created_at=datetime.now(tz=UTC),
            finished_at=datetime.now(tz=UTC),
        )
        await insert_snapshot(session, run, snapshot_data())
        await session.commit()
        run_id = run.id

    response = await auth_client.post(f"/api/runs/{run_id}/briefs", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "llm_not_configured"


async def test_unknown_brief_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/briefs/9999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_generated_brief_is_returned_by_api(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.services.brief import BriefService
    from tests.brief_data import brief_payload
    from tests.fakes import FakeLlm

    run_id, cluster_id = await _run_with_cluster(database, settings)
    created = await auth_client.post(
        f"/api/runs/{run_id}/briefs",
        json={"cluster_id": cluster_id},
    )
    brief_id = created.json()["id"]
    async with database.session() as session:
        await BriefService(session, settings).generate(
            brief_id,
            llm=FakeLlm(payload=brief_payload()),
        )

    response = await auth_client.get(f"/api/briefs/{brief_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["error_code"] is None
    assert body["payload"]["meta_title"]
    assert body["payload"]["outline"]
    assert body["payload"]["competitor_analysis"][0]["domain"] == "site1.ru"
