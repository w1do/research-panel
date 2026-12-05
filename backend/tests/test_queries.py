"""Key query management scenarios."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.conftest import create_project


async def _create(auth_client: AsyncClient, **overrides: Any) -> dict[str, Any]:
    return await create_project(auth_client, **overrides)


async def test_add_queries_dedupes_and_trims(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo"])

    response = await auth_client.post(
        f"/api/projects/{project['id']}/queries",
        json={"queries": "seo аудит, новые запросы\nSEO АУДИТ, ,"},
    )

    assert response.status_code == 201
    body = response.json()
    assert [query["text"] for query in body["added"]] == ["seo аудит", "новые запросы"]
    assert "SEO АУДИТ" in body["duplicates"]
    assert body["total"] == 3


async def test_add_duplicate_of_existing_query_is_skipped(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo"])

    response = await auth_client.post(
        f"/api/projects/{project['id']}/queries",
        json={"queries": ["Seo"]},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["added"] == []
    assert body["duplicates"] == ["Seo"]
    assert body["total"] == 1


async def test_add_queries_beyond_limit_returns_422(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=[f"запрос {index}" for index in range(199)])

    response = await auth_client.post(
        f"/api/projects/{project['id']}/queries",
        json={"queries": ["первый новый", "второй новый"]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "limit_exceeded"
    listed = await auth_client.get(f"/api/projects/{project['id']}/queries")
    assert len(listed.json()) == 199


async def test_make_query_main(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo", "seo аудит"])
    target = project["queries"][1]

    response = await auth_client.patch(
        f"/api/projects/{project['id']}/queries/{target['id']}",
        json={"is_main": True},
    )
    project_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert response.status_code == 200
    assert response.json()["is_main"] is True
    flags = {query["text"]: query["is_main"] for query in project_response.json()["queries"]}
    assert flags == {"seo": False, "seo аудит": True}
    assert project_response.json()["main_query_id"] == target["id"]


async def test_rename_query(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo"])
    target = project["queries"][0]

    response = await auth_client.patch(
        f"/api/projects/{project['id']}/queries/{target['id']}",
        json={"text": "  seo продвижение  "},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "seo продвижение"


async def test_rename_to_existing_query_returns_422(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo", "seo аудит"])
    target = project["queries"][0]

    response = await auth_client.patch(
        f"/api/projects/{project['id']}/queries/{target['id']}",
        json={"text": "SEO АУДИТ"},
    )

    assert response.status_code == 422
    assert "уже существует" in response.json()["error"]["message"]


async def test_delete_main_query_promotes_next(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo", "seo аудит"])
    main_query = project["queries"][0]

    response = await auth_client.delete(f"/api/projects/{project['id']}/queries/{main_query['id']}")
    project_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert response.status_code == 204
    body = project_response.json()
    assert body["main_query_id"] == project["queries"][1]["id"]
    assert body["queries"][0]["is_main"] is True


async def test_delete_last_query_clears_main_query(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo"])
    query_id = project["queries"][0]["id"]

    await auth_client.delete(f"/api/projects/{project['id']}/queries/{query_id}")
    project_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert project_response.json()["main_query_id"] is None
    assert project_response.json()["queries"] == []


async def test_update_query_without_fields_returns_422(auth_client: AsyncClient) -> None:
    project = await _create(auth_client, queries=["seo"])
    query_id = project["queries"][0]["id"]

    response = await auth_client.patch(f"/api/projects/{project['id']}/queries/{query_id}", json={})

    assert response.status_code == 422


async def test_unknown_query_returns_404(auth_client: AsyncClient) -> None:
    project = await _create(auth_client)

    response = await auth_client.patch(f"/api/projects/{project['id']}/queries/9999", json={"is_main": True})

    assert response.status_code == 404


async def test_queries_of_unknown_project_return_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/projects/999/queries")

    assert response.status_code == 404
