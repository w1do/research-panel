"""Research, run and meta API endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from research_panel.api.deps import get_dispatcher
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import ServiceName
from research_panel.providers.registry import ProviderSet
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.services.research import ResearchService
from tests.conftest import add_service_setting, create_project
from tests.fakes import FakeFactory, RecordingDispatcher
from tests.scenario import provider_set


@pytest.fixture(autouse=True)
def recording_dispatcher(app: FastAPI) -> AsyncIterator[RecordingDispatcher]:
    dispatcher = RecordingDispatcher()
    app.dependency_overrides[get_dispatcher] = lambda: dispatcher
    yield dispatcher
    app.dependency_overrides.pop(get_dispatcher, None)


@pytest.fixture(autouse=True)
async def configured_services(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(session, settings, ServiceName.SERPAPI, "serp-key")
        await add_service_setting(session, settings, ServiceName.KEYSSO, "keys-key")
        await add_service_setting(session, settings, ServiceName.SEMRUSH, "semrush-key")
        await add_service_setting(session, settings, ServiceName.LLM, "llm-key", model="test-model")


async def execute_run(
    database: Database,
    settings: Settings,
    run_id: int,
    provider_set_: ProviderSet,
) -> None:
    async with database.session() as session:
        service = ResearchService(
            session,
            settings,
            provider_factory=FakeFactory(provider_set_),
        )
        await service.execute_run(run_id)


async def test_start_research_requires_token(client: AsyncClient) -> None:
    response = await client.post("/api/projects/1/research", json={})

    assert response.status_code == 401


async def test_start_research_returns_pending_run(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    assert body["kind"] == "research"
    assert body["query_text"] == "seo продвижение"
    assert recording_dispatcher.runs == [body["id"]]


async def test_new_query_is_added_to_project(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/research",
        json={"query": " Окна под ключ "},
    )
    queries = await auth_client.get(f"/api/projects/{project['id']}/queries")

    assert response.status_code == 202
    assert response.json()["query_text"] == "Окна под ключ"
    assert "Окна под ключ" in [query["text"] for query in queries.json()]
    assert recording_dispatcher.runs


async def test_duplicate_active_run_returns_409(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    first = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    second = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    assert second.status_code == 409
    body = second.json()
    assert body["error"]["code"] == "run_in_progress"
    assert body["error"]["details"] == {"run_id": first.json()["id"]}


async def test_research_without_sources_returns_422(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    from sqlalchemy import delete

    from research_panel.models.service_setting import ServiceSetting

    async with database.session() as session:
        await session.execute(delete(ServiceSetting))
        await session.commit()
    project = await create_project(auth_client)

    response = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "sources_not_configured"


async def test_list_runs_returns_newest_first(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    first = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    second = await auth_client.post(
        f"/api/projects/{project['id']}/research",
        json={"query": "seo аудит"},
    )

    response = await auth_client.get(f"/api/projects/{project['id']}/runs")

    assert response.status_code == 200
    ids = [item["id"] for item in response.json()]
    assert ids == [second.json()["id"], first.json()["id"]]


async def test_run_detail_contains_analysis(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    providers, _ = provider_set()
    await execute_run(database, settings, started.json()["id"], providers)

    response = await auth_client.get(f"/api/runs/{started.json()['id']}")
    project_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["params"]["engine"] == "google"
    assert len(body["serp"]) == 3
    assert len(body["competitors_analysis"]) == 3
    assert body["keywords"]
    assert body["missed_keywords"]
    assert body["related"]["suggestions"]
    assert body["recommendation"]["status"] == "success"
    assert body["recommendation"]["error_code"] is None
    assert body["recommendation"]["title"]
    by_domain = {item["domain"]: item for item in body["competitors_analysis"]}
    assert by_domain["site1.ru"]["meta_title"] == "Окна под ключ"
    assert by_domain["site1.ru"]["title_suggestion"] == "Наш title"
    assert project_response.json()["last_run"]["id"] == started.json()["id"]


async def test_retry_creates_linked_run(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    providers, _ = provider_set()
    await execute_run(database, settings, started.json()["id"], providers)

    response = await auth_client.post(f"/api/runs/{started.json()['id']}/retry")

    assert response.status_code == 202
    body = response.json()
    assert body["parent_run_id"] == started.json()["id"]
    assert body["status"] == "pending"
    assert recording_dispatcher.runs[-1] == body["id"]


async def test_recommendation_requires_snapshot(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    response = await auth_client.post(f"/api/runs/{started.json()['id']}/recommendation")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "snapshot_not_found"


async def test_recommendation_is_dispatched(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    providers, _ = provider_set()
    await execute_run(database, settings, started.json()["id"], providers)

    response = await auth_client.post(f"/api/runs/{started.json()['id']}/recommendation")

    assert response.status_code == 202
    assert recording_dispatcher.recommendations == [started.json()["id"]]


async def test_unknown_run_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/runs/9999")

    assert response.status_code == 404


async def test_regions_catalogue(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/meta/regions")

    assert response.status_code == 200
    regions = response.json()
    assert len(regions) == 25
    assert regions[0]["code"] == "msk"
    assert regions[0]["yandex"]["lr"] == 213


async def test_regions_require_token(client: AsyncClient) -> None:
    response = await client.get("/api/meta/regions")

    assert response.status_code == 401


async def test_list_runs_supports_kind_and_limit(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    first = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    second = await auth_client.post(
        f"/api/projects/{project['id']}/research",
        json={"query": "seo аудит"},
    )

    research_runs = await auth_client.get(f"/api/projects/{project['id']}/runs?kind=research")
    monitoring_runs = await auth_client.get(f"/api/projects/{project['id']}/runs?kind=monitoring")
    limited = await auth_client.get(f"/api/projects/{project['id']}/runs?limit=1")

    assert len(research_runs.json()) == 2
    assert monitoring_runs.json() == []
    assert [item["id"] for item in limited.json()] == [second.json()["id"]]
    assert first.json()["id"] != second.json()["id"]


async def test_run_detail_flags_and_recommendation_count(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    providers, _ = provider_set()
    await execute_run(database, settings, started.json()["id"], providers)

    response = await auth_client.get(f"/api/runs/{started.json()['id']}")

    body = response.json()
    assert body["recommendations_count"] == 1
    assert all(row["is_competitor"] for row in body["serp"])
    assert not any(row["is_own"] for row in body["serp"])
    assert body["own"] is None
    assert body["source_statuses"]["llm"]["status"] == "success"


async def test_recommendation_requires_llm(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    from sqlalchemy import delete

    from research_panel.models.service_setting import ServiceSetting

    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    providers, _ = provider_set()
    await execute_run(database, settings, started.json()["id"], providers)
    async with database.session() as session:
        await session.execute(delete(ServiceSetting).where(ServiceSetting.service == ServiceName.LLM))
        await session.commit()

    response = await auth_client.post(f"/api/runs/{started.json()['id']}/recommendation")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "llm_not_configured"


async def test_retry_accepts_force_refresh_body(
    auth_client: AsyncClient,
    database: Database,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    from datetime import UTC, datetime

    from research_panel.models.enums import RunStatus
    from research_panel.repositories.run import RunRepository
    from tests.monitoring_data import insert_run

    project = await create_project(auth_client)
    async with database.session() as session:
        original = await insert_run(
            session,
            project_id=project["id"],
            query_id=project["queries"][0]["id"],
            status=RunStatus.SUCCESS,
            created_at=datetime.now(tz=UTC),
            force_refresh=True,
        )
        await session.commit()

    response = await auth_client.post(
        f"/api/runs/{original.id}/retry",
        json={"force_refresh": False},
    )

    assert response.status_code == 202
    async with database.session() as session:
        retried = await RunRepository(session).get(response.json()["id"])
    assert retried is not None
    assert retried.force_refresh is False


async def test_research_starts_with_fewer_than_ten_competitors(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    add = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": [f"https://site{index}.ru" for index in range(5)]},
    )
    assert add.status_code == 201

    response = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    assert response.status_code == 202
    assert response.json()["kind"] == "research"
    assert recording_dispatcher.runs


async def test_run_analysis_returns_keyword_layer(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project = await create_project(auth_client, queries=["пластиковые окна"], main_query="пластиковые окна")
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    run_id = started.json()["id"]
    await execute_run(database, settings, run_id, provider_set()[0])

    response = await auth_client.get(f"/api/runs/{run_id}/analysis")

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "пластиковые окна"
    assert body["competitors"]
    assert body["keywords"]
    assert all(item["is_relevant"] for item in body["keywords"])
    assert body["summary"]["excluded_count"] >= 0
    assert body["summary"]["total_keywords"] == len(body["keywords"])
    assert body["summary"]["clusters_count"] == len(body["clusters"])
    assert body["summary"]["gaps_count"] == len(body["gaps"])
    assert 3 <= len(body["summary"]["insights"]) <= 7
    assert body["coverage_matrix"]["rows"]
    assert {item["intent"] for item in body["keywords"]} <= {
        "commercial",
        "transactional",
        "informational",
        "navigational",
    }
    assert all(0 <= item["priority_score"] <= 100 for item in body["keywords"])
    assert body["serp_patterns"]["top_size"] == 3
    assert [stage["name"] for stage in body["pipeline"]] == ["demand", "serp", "competitors", "final"]
    assert body["summary"]["untapped_count"] == len(body["opportunities"])
    assert all(item["sources"] for item in body["opportunities"])
    assert all({"difficulty", "cpc", "competition"} <= set(item) for item in body["opportunities"])
    assert all({"difficulty", "cpc", "competition", "sources"} <= set(item) for item in body["keywords"])


async def test_run_analysis_recomputes_for_snapshot_without_stored_copy(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project = await create_project(auth_client, queries=["пластиковые окна"], main_query="пластиковые окна")
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})
    run_id = started.json()["id"]
    await execute_run(database, settings, run_id, provider_set()[0])
    stored = await auth_client.get(f"/api/runs/{run_id}/analysis")
    assert stored.status_code == 200
    assert stored.json()["keywords"]

    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
        assert snapshot is not None
        data = dict(snapshot.data)
        data.pop("analysis")
        snapshot.data = data
        await session.commit()

    response = await auth_client.get(f"/api/runs/{run_id}/analysis")

    assert response.status_code == 200
    body = response.json()
    assert body["keywords"] == stored.json()["keywords"]
    assert body["gaps"] == stored.json()["gaps"]
    assert body["clusters"] == stored.json()["clusters"]
    assert body["summary"]["total_keywords"] == stored.json()["summary"]["total_keywords"]


async def test_run_analysis_requires_snapshot_gracefully(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client)
    started = await auth_client.post(f"/api/projects/{project['id']}/research", json={})

    response = await auth_client.get(f"/api/runs/{started.json()['id']}/analysis")

    assert response.status_code == 200
    body = response.json()
    assert body["keywords"] == []
    assert body["query"] == "seo продвижение"
    assert len(body["summary"]["insights"]) >= 3


async def test_run_analysis_unknown_run_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/runs/9999/analysis")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_run_analysis_requires_token(client: AsyncClient) -> None:
    response = await client.get("/api/runs/1/analysis")

    assert response.status_code == 401
