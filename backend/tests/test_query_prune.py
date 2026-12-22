from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select

from research_panel.core.db import Database
from research_panel.models.audit_log import AuditLog
from tests.conftest import create_project


async def test_prune_irrelevant_queries_dry_run_and_confirm(
    auth_client: AsyncClient,
    database: Database,
) -> None:
    project = await create_project(
        auth_client,
        queries=[
            "установка гбо",
            "гбо 4 поколение",
            "дом ростов",
            "машина",
            "мерседес",
            "установка гбо цена",
            "дром",
        ],
    )
    url = f"/api/projects/{project['id']}/queries/prune-irrelevant"

    dry = await auth_client.post(url)
    assert dry.status_code == 200, dry.text
    dry_body = dry.json()
    assert dry_body["dry_run"] is True
    assert dry_body["query"] == "установка гбо"
    assert dry_body["total_before"] == 7
    assert dry_body["total_after"] == 7
    assert dry_body["checked"] == 6
    assert dry_body["irrelevant"] == 4
    assert dry_body["removed"] == 0
    assert [item["text"] for item in dry_body["queries"]] == [
        "дом ростов",
        "машина",
        "мерседес",
        "дром",
    ]
    unchanged = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert len(unchanged) == 7

    blocked = await auth_client.post(url, json={"dry_run": False})
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "confirmation_required"
    still = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert len(still) == 7

    confirmed = await auth_client.post(url, json={"dry_run": False, "confirm": True})
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["dry_run"] is False
    assert body["removed"] == 4
    assert body["irrelevant"] == 4
    assert body["total_before"] == 7
    assert body["total_after"] == 3
    assert [item["text"] for item in body["queries"]] == [
        "дом ростов",
        "машина",
        "мерседес",
        "дром",
    ]
    queries = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert [item["text"] for item in queries] == [
        "установка гбо",
        "гбо 4 поколение",
        "установка гбо цена",
    ]
    assert queries[0]["is_main"] is True
    async with database.session() as session:
        audit = (await session.execute(select(AuditLog).where(AuditLog.action == "query.prune"))).scalar_one()
    assert audit.actor.value == "ui"
    assert audit.payload["removed"] == 4
    assert len(audit.payload["ids"]) == 4


async def test_prune_irrelevant_queries_uses_explicit_query(
    auth_client: AsyncClient,
) -> None:
    project = await create_project(
        auth_client,
        queries=["установка гбо", "разработка ии агентов", "уборка квартир", "гбо 4 поколение"],
    )
    response = await auth_client.post(
        f"/api/projects/{project['id']}/queries/prune-irrelevant",
        json={"query": "разработка ии агентов"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["query"] == "разработка ии агентов"
    assert [item["text"] for item in body["queries"]] == ["уборка квартир", "гбо 4 поколение"]
