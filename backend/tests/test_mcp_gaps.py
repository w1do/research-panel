"""MCP-facing gaps: partial updates, delete results and warnings."""

from __future__ import annotations

from httpx import AsyncClient

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import Actor
from research_panel.schemas.project import ProjectCreate
from research_panel.services.competitor import CompetitorService
from research_panel.services.project import ProjectService
from research_panel.services.query import QueryService
from tests.conftest import create_project


async def test_patch_clears_nullable_fields(auth_client: AsyncClient) -> None:
    project = await create_project(
        auth_client,
        description="Описание",
        city="Москва",
        site_url="https://example.com",
    )

    response = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"description": None, "city": None, "site_url": None},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["description"] == ""
    assert body["city"] is None
    assert body["site_url"] is None
    assert body["site_domain"] is None


async def test_patch_keeps_unspecified_fields(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client, city="Москва")

    response = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"description": "Новое описание"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["description"] == "Новое описание"
    assert body["city"] == "Москва"
    assert body["name"] == project["name"]


async def test_patch_rejects_null_for_non_nullable_fields(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    for field in ("name", "language", "monitoring_enabled", "extra_features"):
        response = await auth_client.patch(
            f"/api/projects/{project['id']}",
            json={field: None},
        )
        assert response.status_code == 422, field
        assert response.json()["error"]["code"] == "validation_failed"


async def test_query_patch_rejects_null_text(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)
    query_id = project["queries"][0]["id"]

    response = await auth_client.patch(
        f"/api/projects/{project['id']}/queries/{query_id}",
        json={"text": None},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_services_return_deleted_schemas(
    database: Database,
    settings: Settings,
) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["запрос"]),
            actor=Actor.UI,
        )
        query_id = project.queries[0].id
        competitor = await CompetitorService(session).add_competitors(
            project.id,
            ["https://site1.ru"],
            actor=Actor.UI,
        )
        competitor_id = competitor.added[0].id

        deleted_query = await QueryService(session).delete_query(
            project.id,
            query_id,
            actor=Actor.UI,
        )
        deleted_competitor = await CompetitorService(session).delete_competitor(
            project.id,
            competitor_id,
            actor=Actor.UI,
        )
        deleted_project = await ProjectService(session).delete_project(project.id, actor=Actor.UI)

    assert deleted_query.id == query_id
    assert deleted_query.text == "запрос"
    assert deleted_competitor.id == competitor_id
    assert deleted_competitor.url == "https://site1.ru"
    assert deleted_project.id == project.id
    assert deleted_project.name == "Проект"
