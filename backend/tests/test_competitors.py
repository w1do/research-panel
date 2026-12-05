"""Competitor registry scenarios from the specification."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from research_panel.services.rules import COMPETITORS_WARNING
from tests.conftest import competitor_urls, create_project


async def _project_with_competitors(auth_client: AsyncClient, count: int) -> dict[str, Any]:
    project = await create_project(auth_client)
    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": competitor_urls(count)},
    )
    assert response.status_code == 201, response.text
    return project


async def test_fifteen_valid_competitors_are_saved(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": competitor_urls(15)},
    )

    assert response.status_code == 201
    body = response.json()
    assert len(body["added"]) == 15
    assert all(competitor["is_valid"] for competitor in body["added"])
    assert body["invalid"] == []
    assert body["duplicates"] == []
    assert body["total"] == 15


async def test_thirty_one_competitors_are_rejected(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": competitor_urls(31)},
    )
    listed = await auth_client.get(f"/api/projects/{project['id']}/competitors")

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "limit_exceeded"
    message = body["error"]["message"]
    assert "не более 30 валидных конкурентов" in message.casefold()
    assert "31" in message
    assert listed.json() == []


async def test_invalid_url_is_saved_with_error(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": ["https://site1.ru", "not a url", "ftp://site2.ru"]},
    )

    assert response.status_code == 201
    body = response.json()
    assert len(body["added"]) == 3
    valid = [competitor for competitor in body["added"] if competitor["is_valid"]]
    invalid = [competitor for competitor in body["added"] if not competitor["is_valid"]]
    assert [competitor["url"] for competitor in valid] == ["https://site1.ru"]
    assert len(invalid) == 2
    assert all(competitor["error"] for competitor in invalid)
    assert len(body["invalid"]) == 2


async def test_competitors_below_minimum_are_saved_with_warning(auth_client: AsyncClient) -> None:
    project = await _project_with_competitors(auth_client, 5)

    response = await auth_client.get(f"/api/projects/{project['id']}")

    body = response.json()
    assert body["competitors_count"] == 5
    assert body["competitors_ready"] is False
    assert COMPETITORS_WARNING in body["warnings"]


async def test_adding_beyond_limit_with_existing_competitors_is_rejected(auth_client: AsyncClient) -> None:
    project = await _project_with_competitors(auth_client, 20)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": [f"https://extra{index}.ru" for index in range(15)]},
    )
    listed = await auth_client.get(f"/api/projects/{project['id']}/competitors")

    assert response.status_code == 422
    assert len(listed.json()) == 20


async def test_urls_are_normalised(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": ["Example.COM/Page/#anchor", "http://Site.ru/", "sub.domain.ru:8080/path/"]},
    )

    assert response.status_code == 201
    added = {competitor["url"]: competitor["domain"] for competitor in response.json()["added"]}
    assert added == {
        "https://example.com/Page": "example.com",
        "http://site.ru": "site.ru",
        "https://sub.domain.ru:8080/path": "sub.domain.ru",
    }


async def test_duplicates_are_skipped(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)
    payload = {"urls": ["site.ru", "https://SITE.ru/", "https://other.ru"]}

    first = await auth_client.post(f"/api/projects/{project['id']}/competitors", json=payload)
    second = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": ["https://site.ru", "https://third.ru"]},
    )

    assert first.status_code == 201
    assert [competitor["url"] for competitor in first.json()["added"]] == [
        "https://site.ru",
        "https://other.ru",
    ]
    assert first.json()["duplicates"] == ["https://SITE.ru/"]
    assert second.json()["duplicates"] == ["https://site.ru"]
    assert second.json()["total"] == 3


async def test_text_input_by_lines(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": "site1.ru\nsite2.ru\nsite3.ru"},
    )

    assert response.status_code == 201
    assert len(response.json()["added"]) == 3


async def test_delete_competitor(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)
    added = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": ["site1.ru", "site2.ru"]},
    )
    competitor_id = added.json()["added"][0]["id"]

    delete_response = await auth_client.delete(
        f"/api/projects/{project['id']}/competitors/{competitor_id}",
    )
    listed = await auth_client.get(f"/api/projects/{project['id']}/competitors")

    assert delete_response.status_code == 204
    assert [competitor["url"] for competitor in listed.json()] == ["https://site2.ru"]


async def test_delete_unknown_competitor_returns_404(auth_client: AsyncClient) -> None:
    project = await create_project(auth_client)

    response = await auth_client.delete(f"/api/projects/{project['id']}/competitors/9999")

    assert response.status_code == 404
