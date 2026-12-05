"""Competitor registry domain logic."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.exceptions import LimitExceeded, NotFound, ValidationFailed
from research_panel.models.competitor import Competitor
from research_panel.models.enums import Actor, CompetitorSource
from research_panel.models.project import Project
from research_panel.repositories.competitor import CompetitorRepository
from research_panel.repositories.project import ProjectRepository
from research_panel.schemas.competitor import (
    CompetitorBulkResult,
    CompetitorInvalid,
    CompetitorRead,
)
from research_panel.services.audit import AuditService
from research_panel.services.rules import MAX_COMPETITORS, split_terms
from research_panel.services.urls import InvalidUrlError, normalize_url


class CompetitorService:
    """Manage the competitor registry of a project."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._competitors = CompetitorRepository(session)
        self._projects = ProjectRepository(session)
        self._audit = AuditService(session)

    async def list_competitors(self, project_id: int) -> list[CompetitorRead]:
        """Return competitors of a project."""
        await self._require_project(project_id)
        competitors = await self._competitors.list_by_project(project_id)
        return [CompetitorRead.model_validate(competitor) for competitor in competitors]

    async def add_competitors(
        self,
        project_id: int,
        values: str | Iterable[str],
        *,
        actor: Actor,
    ) -> CompetitorBulkResult:
        """Add competitors in bulk, keeping invalid URLs flagged."""
        await self._require_project(project_id)
        terms = split_terms(values)
        if not terms:
            message = "Добавьте хотя бы одну ссылку конкурента"
            raise ValidationFailed(message)

        existing_rows = await self._competitors.list_by_project(project_id)
        existing_urls = {row.url for row in existing_rows}
        valid_existing = sum(1 for row in existing_rows if row.is_valid)

        pending: list[Competitor] = []
        invalid: list[CompetitorInvalid] = []
        duplicates: list[str] = []
        new_valid = 0
        for term in terms:
            try:
                normalized = normalize_url(term)
            except InvalidUrlError as error:
                if term in existing_urls:
                    duplicates.append(term)
                    continue
                existing_urls.add(term)
                pending.append(
                    Competitor(
                        project_id=project_id,
                        url=term,
                        domain="",
                        is_valid=False,
                        error=str(error),
                        source=CompetitorSource.MANUAL,
                    )
                )
                invalid.append(CompetitorInvalid(url=term, error=str(error)))
                continue
            if normalized.url in existing_urls:
                duplicates.append(term)
                continue
            existing_urls.add(normalized.url)
            new_valid += 1
            pending.append(
                Competitor(
                    project_id=project_id,
                    url=normalized.url,
                    domain=normalized.domain,
                    is_valid=True,
                    source=CompetitorSource.MANUAL,
                )
            )

        if valid_existing + new_valid > MAX_COMPETITORS:
            message = (
                f"Не более {MAX_COMPETITORS} валидных конкурентов: "
                f"после добавления будет {valid_existing + new_valid}"
            )
            raise LimitExceeded(message)

        if not pending:
            return CompetitorBulkResult(
                added=[],
                invalid=invalid,
                duplicates=duplicates,
                total=len(existing_rows),
            )

        created = await self._competitors.create_many(pending)
        await self._audit.record(
            actor=actor,
            action="competitor.add",
            entity="project",
            entity_id=project_id,
            payload={"added": len(created), "invalid": len(invalid), "duplicates": len(duplicates)},
        )
        await self._session.commit()
        return CompetitorBulkResult(
            added=[CompetitorRead.model_validate(competitor) for competitor in created],
            invalid=invalid,
            duplicates=duplicates,
            total=len(existing_rows) + len(created),
        )

    async def delete_competitor(
        self,
        project_id: int,
        competitor_id: int,
        *,
        actor: Actor,
    ) -> CompetitorRead:
        """Remove a competitor and return its state captured before deletion."""
        await self._require_project(project_id)
        competitor = await self._competitors.get(project_id, competitor_id)
        if competitor is None:
            message = "Конкурент не найден"
            raise NotFound(message)
        deleted = CompetitorRead.model_validate(competitor)
        await self._competitors.delete(competitor)
        await self._audit.record(
            actor=actor,
            action="competitor.delete",
            entity="competitor",
            entity_id=competitor_id,
            payload={"url": competitor.url},
        )
        await self._session.commit()
        return deleted

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project
