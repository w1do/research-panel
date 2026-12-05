"""Monitoring API endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete, select

from research_panel.api.deps import get_dispatcher
from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RunKind, RunStatus, ServiceName
from research_panel.models.run import Run
from research_panel.models.service_setting import ServiceSetting
from research_panel.repositories.snapshot import SnapshotRepository
from tests.conftest import add_service_setting, create_project
from tests.fakes import RecordingDispatcher
from tests.monitoring_data import domain_entry, insert_run, insert_snapshot, serp_item, snapshot_data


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


async def test_overview_contract(auth_client: AsyncClient, database: Database) -> None:
    project = await create_project(auth_client, monitoring_enabled=True, site_url="https://own.ru")
    query_id = project["queries"][0]["id"]
    async with database.session() as session:
        previous = await insert_run(
            session,
            project_id=project["id"],
            query_id=query_id,
            created_at=datetime.now(tz=UTC) - timedelta(days=1),
            finished_at=datetime.now(tz=UTC) - timedelta(days=1),
        )
        await insert_snapshot(
            session,
            previous,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=6)],
                own=domain_entry("own.ru", position=8),
            ),
        )
        latest = await insert_run(
            session,
            project_id=project["id"],
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=datetime.now(tz=UTC) - timedelta(hours=1),
            finished_at=datetime.now(tz=UTC) - timedelta(hours=1),
        )
        await insert_snapshot(
            session,
            latest,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=4)],
                own=domain_entry("own.ru", position=5),
            ),
        )
        await session.commit()

    response = await auth_client.get(f"/api/projects/{project['id']}/monitoring")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "project_id",
        "enabled",
        "schedule",
        "timezone",
        "next_run_at",
        "last_run_at",
        "queries",
    }
    assert body["project_id"] == project["id"]
    assert body["enabled"] is True
    assert body["schedule"] == "00:00"
    assert body["timezone"] == "Europe/Moscow"
    assert body["next_run_at"] is not None
    assert body["last_run_at"] is not None
    query = body["queries"][0]
    assert set(query) == {
        "query_id",
        "text",
        "is_main",
        "last_run",
        "own_position",
        "own_position_delta",
        "summary",
    }
    assert query["last_run"]["kind"] == "monitoring"
    assert query["own_position"] == 5
    assert query["own_position_delta"] == 3
    assert set(query["summary"]) == {
        "improved",
        "declined",
        "unchanged",
        "entered",
        "left",
        "meta_changed",
        "new_keywords",
        "lost_keywords",
    }


async def test_overview_disabled(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.get(f"/api/projects/{project['id']}/monitoring")

    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["next_run_at"] is None
    assert body["last_run_at"] is None


async def test_manual_run_creates_runs_and_skips_active(
    auth_client: AsyncClient,
    recording_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, monitoring_enabled=True)

    first = await auth_client.post(f"/api/projects/{project['id']}/monitoring/run", json={})
    second = await auth_client.post(f"/api/projects/{project['id']}/monitoring/run", json={})

    assert first.status_code == 202
    body = first.json()
    assert len(body["runs"]) == 2
    assert body["skipped"] == []
    assert [item["kind"] for item in body["runs"]] == ["monitoring", "monitoring"]
    assert len(recording_dispatcher.runs) == 2
    assert second.status_code == 202
    skipped = second.json()
    assert skipped["runs"] == []
    assert len(skipped["skipped"]) == 2
    assert {item["reason"] for item in skipped["skipped"]} == {"run_in_progress"}
    assert all(item["run_id"] for item in skipped["skipped"])


async def test_manual_run_with_query_ids(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)
    query_id = project["queries"][1]["id"]

    response = await auth_client.post(
        f"/api/projects/{project['id']}/monitoring/run",
        json={"query_ids": [query_id], "force_refresh": True},
    )

    assert response.status_code == 202
    runs = response.json()["runs"]
    assert len(runs) == 1
    assert runs[0]["query_id"] == query_id


async def test_manual_run_rejects_foreign_query(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    other = await create_project(auth_client, name="Другой")
    foreign_id = other["queries"][0]["id"]

    response = await auth_client.post(
        f"/api/projects/{project['id']}/monitoring/run",
        json={"query_ids": [foreign_id]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_manual_run_without_queries(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    from research_panel.models.query import KeyQuery

    async with database.session() as session:
        await session.execute(delete(KeyQuery).where(KeyQuery.project_id == project["id"]))
        await session.commit()

    response = await auth_client.post(f"/api/projects/{project['id']}/monitoring/run", json={})

    assert response.status_code == 422
    assert "ключев" in response.json()["error"]["message"].lower()


async def test_manual_run_without_sources(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    async with database.session() as session:
        await session.execute(delete(ServiceSetting))
        await session.commit()

    response = await auth_client.post(f"/api/projects/{project['id']}/monitoring/run", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "sources_not_configured"


async def test_series_contract(auth_client: AsyncClient, database: Database) -> None:
    project = await create_project(auth_client, site_url="https://own.ru")
    query_id = project["queries"][0]["id"]
    created = datetime.now(tz=UTC) - timedelta(hours=2)
    async with database.session() as session:
        run = await insert_run(
            session,
            project_id=project["id"],
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=created,
            finished_at=created,
        )
        await insert_snapshot(
            session,
            run,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=3, visibility=0.18)],
                own=domain_entry("own.ru", position=2, visibility=0.24),
                serp=[serp_item("site1.ru", 3), serp_item("own.ru", 2)],
            ),
            created_at=created,
        )
        await session.commit()

    response = await auth_client.get(
        f"/api/projects/{project['id']}/monitoring/series?days=30&limit_domains=10"
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"project_id", "days", "query_id", "own_domain", "domains", "points"}
    assert body["days"] == 30
    assert body["query_id"] is None
    assert body["own_domain"] == "own.ru"
    assert body["domains"][0] == "own.ru"
    point = body["points"][0]
    assert set(point) == {
        "date",
        "domain",
        "avg_position",
        "best_position",
        "visibility",
        "keywords_count",
        "traffic",
        "is_own",
    }
    assert point["domain"] == "own.ru"
    assert point["best_position"] == 2
    assert point["is_own"] is True


async def test_series_validates_params(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.get(
        f"/api/projects/{project['id']}/monitoring/series?days=0&limit_domains=100"
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_diff_contract_and_persistence(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    query_id = project["queries"][0]["id"]
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        previous = await insert_run(
            session,
            project_id=project["id"],
            query_id=query_id,
            created_at=now - timedelta(days=1),
            finished_at=now - timedelta(days=1),
        )
        await insert_snapshot(
            session,
            previous,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=6, meta_title="Старый")],
                serp=[serp_item("site1.ru", 6)],
                union=[],
            ),
            created_at=now - timedelta(days=1),
        )
        current = await insert_run(
            session,
            project_id=project["id"],
            kind=RunKind.MONITORING,
            query_id=query_id,
            created_at=now,
            finished_at=now,
        )
        await insert_snapshot(
            session,
            current,
            snapshot_data(
                competitors=[domain_entry("site1.ru", position=2, meta_title="Новый")],
                serp=[serp_item("site1.ru", 2)],
                union=[],
            ),
            created_at=now,
        )
        await session.commit()

    response = await auth_client.get(f"/api/projects/{project['id']}/monitoring/diff/{current.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == current.id
    assert body["previous_run_id"] == previous.id
    assert body["query_id"] == query_id
    assert body["query"] == "seo продвижение"
    assert body["baseline"] is False
    assert body["has_changes"] is True
    assert body["summary"]["improved"] == 1
    assert body["summary"]["meta_changed"] == 1
    assert body["positions"][0]["delta"] == 4
    assert body["meta_changes"][0]["field"] == "title"

    async with database.session() as session:
        stored = await SnapshotRepository(session).get_by_run(current.id)
    assert stored is not None
    assert stored.diff is not None


async def test_diff_run_of_another_project_returns_404(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    other = await create_project(auth_client, name="Другой")
    async with database.session() as session:
        run = await insert_run(
            session,
            project_id=other["id"],
            query_id=other["queries"][0]["id"],
            created_at=datetime.now(tz=UTC),
            finished_at=datetime.now(tz=UTC),
        )
        await insert_snapshot(session, run, snapshot_data())
        await session.commit()

    response = await auth_client.get(f"/api/projects/{project['id']}/monitoring/diff/{run.id}")

    assert response.status_code == 404


async def test_diff_without_snapshot_returns_409(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    async with database.session() as session:
        run = await insert_run(
            session,
            project_id=project["id"],
            query_id=project["queries"][0]["id"],
            status=RunStatus.PENDING,
            created_at=datetime.now(tz=UTC),
        )
        await session.commit()

    response = await auth_client.get(f"/api/projects/{project['id']}/monitoring/diff/{run.id}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "snapshot_not_found"


async def test_patch_monitoring_enabled_adds_warning(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(auth_client)
    async with database.session() as session:
        await session.execute(delete(ServiceSetting))
        await session.commit()

    response = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"monitoring_enabled": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["monitoring_enabled"] is True
    assert any("Мониторинг включён" in warning for warning in body["warnings"])


async def test_monitoring_endpoints_require_token(client: AsyncClient) -> None:
    for path in (
        "/api/projects/1/monitoring",
        "/api/projects/1/monitoring/series",
        "/api/projects/1/monitoring/diff/1",
    ):
        response = await client.get(path)
        assert response.status_code == 401
    response = await client.post("/api/projects/1/monitoring/run", json={})
    assert response.status_code == 401


async def test_project_delete_returns_removed_schema_in_service(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.enums import Actor
    from research_panel.schemas.project import ProjectCreate
    from research_panel.services.project import ProjectService

    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Удаляемый", queries=["запрос"]),
            actor=Actor.UI,
        )
        deleted = await ProjectService(session).delete_project(project.id, actor=Actor.UI)

    assert deleted.id == project.id
    assert deleted.name == "Удаляемый"
    async with database.session() as session:
        assert (await session.execute(select(Run).where(Run.project_id == project.id))).scalars().all() == []
