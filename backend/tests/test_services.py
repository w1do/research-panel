"""Service layer behaviour used by the API and, later, by the MCP server."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.db import Database
from research_panel.core.exceptions import LimitExceeded, NotFound
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor
from research_panel.schemas.competitor import CompetitorBulkResult
from research_panel.schemas.project import ProjectCreate
from research_panel.schemas.query import QueryBulkResult
from research_panel.services.competitor import CompetitorService
from research_panel.services.project import ProjectService
from research_panel.services.query import QueryService
from tests.conftest import competitor_urls


async def _audit_actions(session: AsyncSession) -> list[str]:
    result = await session.execute(select(AuditLog.action).order_by(AuditLog.id))
    return list(result.scalars().all())


async def test_project_service_persists_project_and_audit_entry(database: Database) -> None:
    async with database.session() as session:
        created = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["seo"]),
            actor=Actor.UI,
        )
        assert created.id > 0
        assert created.queries[0].is_main is True

    async with database.session() as session:
        loaded = await ProjectService(session).get_project(created.id)
        assert loaded.name == "Проект"
        assert await _audit_actions(session) == ["project.create"]


async def test_project_service_raises_not_found(database: Database) -> None:
    async with database.session() as session:
        with pytest.raises(NotFound):
            await ProjectService(session).get_project(9999)


async def test_query_service_enforces_project_limit(database: Database) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=[f"запрос {index}" for index in range(200)]),
            actor=Actor.UI,
        )

    async with database.session() as session:
        with pytest.raises(LimitExceeded):
            await QueryService(session).add_queries(project.id, ["новый"], actor=Actor.UI)


async def test_query_service_adds_queries_and_audits(database: Database) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["seo"]),
            actor=Actor.UI,
        )
        result: QueryBulkResult = await QueryService(session).add_queries(
            project.id,
            "seo аудит, seo",
            actor=Actor.UI,
        )
        assert [query.text for query in result.added] == ["seo аудит"]
        assert result.duplicates == ["seo"]
        assert result.total == 2

    async with database.session() as session:
        assert await _audit_actions(session) == ["project.create", "query.add"]


async def test_competitor_service_flags_invalid_urls(database: Database) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["seo"]),
            actor=Actor.UI,
        )
        result: CompetitorBulkResult = await CompetitorService(session).add_competitors(
            project.id,
            ["site1.ru", "wrong url"],
            actor=Actor.MCP,
        )
        assert [competitor.is_valid for competitor in result.added] == [True, False]
        assert result.invalid[0].error
        assert result.total == 2

    async with database.session() as session:
        audit = (await session.execute(select(AuditLog).order_by(AuditLog.id))).scalars().all()
        assert [entry.action for entry in audit] == ["project.create", "competitor.add"]
        assert audit[-1].actor is Actor.MCP


async def test_competitor_service_enforces_upper_limit(database: Database) -> None:
    async with database.session() as session:
        project = await ProjectService(session).create_project(
            ProjectCreate(name="Проект", queries=["seo"]),
            actor=Actor.UI,
        )
        await CompetitorService(session).add_competitors(project.id, competitor_urls(30), actor=Actor.UI)

    async with database.session() as session:
        with pytest.raises(LimitExceeded):
            await CompetitorService(session).add_competitors(project.id, ["https://extra.ru"], actor=Actor.UI)
