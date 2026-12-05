"""Bearer authentication and the public health probe over real HTTP."""

from __future__ import annotations

from typing import Any

import httpx
from research_panel.core.db import Database

from tests.conftest import (
    MCP_TOKEN,
    WRONG_TOKEN,
    audit_actions,
    count_projects,
)


def _initialize_request() -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "0"},
        },
    }


def _create_project_request() -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "create_project",
            "arguments": {"name": "Взлом", "queries": ["seo"]},
        },
    }


async def test_health_is_available_without_token(http_client: httpx.AsyncClient) -> None:
    response = await http_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_request_without_token_is_rejected(http_client: httpx.AsyncClient) -> None:
    response = await http_client.post("/mcp", json=_initialize_request())

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {
        "error": {"code": "unauthorized", "message": "Неверный или отсутствующий токен MCP"}
    }


async def test_wrong_token_does_not_run_tools(
    http_client: httpx.AsyncClient,
    database: Database,
) -> None:
    response = await http_client.post(
        "/mcp",
        json=_create_project_request(),
        headers={"Authorization": f"Bearer {WRONG_TOKEN}"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert await count_projects(database) == 0
    assert await audit_actions(database) == []


async def test_bearer_scheme_is_case_insensitive(server_url: str) -> None:
    async with httpx.AsyncClient(base_url=server_url) as client:
        response = await client.post(
            "/mcp",
            json=_initialize_request(),
            headers={
                "Authorization": f"bearer {MCP_TOKEN}",
                "Accept": "application/json, text/event-stream",
            },
        )

    assert response.status_code == 200
