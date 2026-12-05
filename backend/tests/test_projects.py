"""Project workspace scenarios from the specification."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from research_panel.services.rules import COMPETITORS_WARNING
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, create_project


async def test_create_project_with_full_parameters(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    assert project["name"] == "Мой проект"
    assert project["region"] == "Москва"
    assert project["serp_type"] == "organic"
    assert project["search_engine"] == "google"
    assert project["device"] == "desktop"
    assert project["extra_features"] == {"has_blog": True}
    assert [query["text"] for query in project["queries"]] == ["seo продвижение", "seo аудит"]
    assert project["queries"][0]["is_main"] is True
    assert project["main_query_id"] == project["queries"][0]["id"]
    assert project["competitors_ready"] is False
    assert COMPETITORS_WARNING in project["warnings"]


async def test_duplicates_and_empty_queries_are_dropped(auth_client: AsyncClient) -> None:
    project = await create_project(
        auth_client,
        queries="seo, , SEO ,продвижение\nseo",
    )

    assert [query["text"] for query in project["queries"]] == ["seo", "продвижение"]


async def test_explicit_main_query_is_selected(auth_client: AsyncClient) -> None:
    project = await create_project(
        auth_client,
        queries=["seo продвижение", "seo аудит"],
        main_query="SEO АУДИТ",
    )

    main_queries = [query for query in project["queries"] if query["is_main"]]
    assert len(main_queries) == 1
    assert main_queries[0]["text"] == "seo аудит"
    assert project["main_query_id"] == main_queries[0]["id"]


async def test_main_query_must_belong_to_query_list(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/api/projects",
        json={"name": "Проект", "queries": ["seo"], "main_query": "другой запрос"},
    )

    assert response.status_code == 422
    assert "главный запрос" in response.json()["error"]["message"].lower()


@pytest.mark.parametrize(
    "payload",
    [
        {"queries": ["seo"]},
        {"name": "   ", "queries": ["seo"]},
        {"name": "Проект", "queries": ""},
        {"name": "Проект", "queries": ["  ", ","]},
    ],
)
async def test_project_requires_name_and_query(auth_client: AsyncClient, payload: dict[str, object]) -> None:
    response = await auth_client.post("/api/projects", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_project_name_is_unique_case_insensitive(auth_client: AsyncClient) -> None:
    await create_project(auth_client, name="Мой проект")

    response = await auth_client.post(
        "/api/projects",
        json={"name": "мой ПРОЕКТ", "queries": ["seo"]},
    )

    assert response.status_code == 422
    assert "уже существует" in response.json()["error"]["message"]


async def test_query_count_limit_is_200(auth_client: AsyncClient) -> None:
    queries = [f"запрос {index}" for index in range(200)]
    project = await create_project(auth_client, queries=queries)
    assert len(project["queries"]) == 200

    response = await auth_client.post(
        "/api/projects",
        json={"name": "Перебор", "queries": [f"другой {index}" for index in range(201)]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "limit_exceeded"


async def test_query_length_limit_is_300(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/api/projects",
        json={"name": "Длинный запрос", "queries": ["я" * 301]},
    )

    assert response.status_code == 422
    assert "300" in response.json()["error"]["message"]


async def test_list_projects(auth_client: AsyncClient) -> None:
    await create_project(auth_client, name="Первый")
    await create_project(auth_client, name="Второй")

    response = await auth_client.get("/api/projects")

    assert response.status_code == 200
    assert [project["name"] for project in response.json()] == ["Первый", "Второй"]


async def test_get_unknown_project_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/projects/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_update_project_fields(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={
            "name": "Обновлённый",
            "region": "Санкт-Петербург",
            "device": "mobile",
            "monitoring_enabled": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Обновлённый"
    assert body["region"] == "Санкт-Петербург"
    assert body["device"] == "mobile"
    assert body["monitoring_enabled"] is True


async def test_update_without_fields_returns_422(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.patch(f"/api/projects/{project['id']}", json={})

    assert response.status_code == 422


async def test_delete_project_removes_it(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    delete_response = await auth_client.delete(f"/api/projects/{project['id']}")
    get_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


async def test_project_with_ten_competitors_is_ready(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)
    urls = [f"https://site{index}.ru" for index in range(10)]

    add_response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": urls},
    )
    project_response = await auth_client.get(f"/api/projects/{project['id']}")

    assert add_response.status_code == 201
    body = project_response.json()
    assert body["competitors_ready"] is True
    assert body["competitors_count"] == 10
    assert COMPETITORS_WARNING not in body["warnings"]


async def test_login_email_is_case_insensitive(auth_client: AsyncClient, client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL.upper(), "password": ADMIN_PASSWORD},
    )

    assert response.status_code == 200


async def test_site_url_is_normalised(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client, site_url="Example.COM/Page/")

    assert project["site_url"] == "https://example.com/Page"
    assert project["site_domain"] == "example.com"


async def test_invalid_site_url_returns_422(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/api/projects",
        json={"name": "Проект", "queries": ["seo"], "site_url": "not a url"},
    )

    assert response.status_code == 422
    assert "адрес сайта" in response.json()["error"]["message"]


async def test_site_url_can_be_cleared(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client, site_url="https://example.com")

    response = await auth_client.patch(
        f"/api/projects/{project['id']}",
        json={"site_url": None},
    )

    assert response.status_code == 200
    assert response.json()["site_url"] is None
    assert response.json()["site_domain"] is None


async def test_last_run_is_absent_for_new_project(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    assert project["last_run"] is None
