"""Administrator authentication and the public health check."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def test_health_is_available_without_token(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_login_returns_bearer_token(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "admin-password"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "admin@example.com", "password": "wrong-password"},
        {"email": "other@example.com", "password": "admin-password"},
    ],
)
async def test_login_rejects_wrong_credentials(client: AsyncClient, payload: dict[str, str]) -> None:
    response = await client.post("/api/auth/login", json=payload)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_me_returns_administrator(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == {"email": "admin@example.com"}


@pytest.mark.parametrize("path", ["/api/projects", "/api/auth/me"])
async def test_protected_routes_require_token(client: AsyncClient, path: str) -> None:
    response = await client.get(path)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_garbage_token_is_rejected(client: AsyncClient) -> None:
    response = await client.get("/api/projects", headers={"Authorization": "Bearer garbage"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
