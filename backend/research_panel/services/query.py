"""Key query domain logic."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.exceptions import LimitExceeded, NotFound, ValidationFailed
from research_panel.models.enums import Actor
from research_panel.models.project import Project
from research_panel.models.query import KeyQuery
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.schemas.query import QueryBulkResult, QueryRead, QueryUpdate
from research_panel.services.audit import AuditService
from research_panel.services.rules import (
    MAX_QUERIES_PER_PROJECT,
    MAX_QUERY_LENGTH,
    dedupe_casefold,
    find_casefold_duplicates,
    split_terms,
)


class QueryService:
    """Manage key queries of a project."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._queries = QueryRepository(session)
        self._projects = ProjectRepository(session)
        self._audit = AuditService(session)

    async def list_queries(self, project_id: int) -> list[QueryRead]:
        """Return project queries ordered by position."""
        await self._require_project(project_id)
        queries = await self._queries.list_by_project(project_id)
        return [QueryRead.model_validate(query) for query in queries]

    async def add_queries(
        self,
        project_id: int,
        values: str | Iterable[str],
        *,
        actor: Actor,
        split: bool = True,
    ) -> QueryBulkResult:
        """Add queries in bulk, skipping case-insensitive duplicates."""
        project = await self._projects.get_for_update(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        terms = split_terms(values) if split else _raw_terms(values)
        if not terms:
            message = "Добавьте хотя бы один ключевой запрос"
            raise ValidationFailed(message)
        for term in terms:
            if len(term) > MAX_QUERY_LENGTH:
                message = f"Ключевой запрос длиннее {MAX_QUERY_LENGTH} символов: {term[:50]}…"
                raise ValidationFailed(message)
        existing = await self._queries.list_by_project(project_id)
        existing_keys = {query.text.casefold() for query in existing}
        duplicates = find_casefold_duplicates(terms)
        duplicates.extend(term for term in terms if term.casefold() in existing_keys)
        new_terms = [term for term in dedupe_casefold(terms) if term.casefold() not in existing_keys]
        if not new_terms:
            return QueryBulkResult(
                added=[],
                duplicates=duplicates,
                total=len(existing),
            )
        if len(existing) + len(new_terms) > MAX_QUERIES_PER_PROJECT:
            message = (
                f"На проект допускается не более {MAX_QUERIES_PER_PROJECT} ключевых запросов: "
                f"после добавления будет {len(existing) + len(new_terms)}"
            )
            raise LimitExceeded(message)

        next_position = await self._queries.max_position(project_id) + 1
        created: list[KeyQuery] = []
        for offset, text in enumerate(new_terms):
            query = KeyQuery(project_id=project_id, text=text, position=next_position + offset, is_main=False)
            await self._queries.create(query)
            created.append(query)
        if not existing:
            main_query = created[0]
            main_query.is_main = True
            project.main_query_id = main_query.id
            await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="query.add",
            entity="project",
            entity_id=project_id,
            payload={"added": len(created), "duplicates": len(duplicates)},
        )
        await self._session.commit()
        return QueryBulkResult(
            added=[QueryRead.model_validate(query) for query in created],
            duplicates=duplicates,
            total=len(existing) + len(created),
        )

    async def update_query(
        self,
        project_id: int,
        query_id: int,
        payload: QueryUpdate,
        *,
        actor: Actor,
    ) -> QueryRead:
        """Rename a query or make it the main one."""
        project = await self._require_project(project_id)
        query = await self._queries.get(project_id, query_id)
        if query is None:
            message = "Ключевой запрос не найден"
            raise NotFound(message)
        provided = payload.model_fields_set
        if not provided:
            message = "Не передано ни одного поля для обновления"
            raise ValidationFailed(message)
        for field in provided:
            if getattr(payload, field) is None:
                message = f"Поле {field} не может быть null"
                raise ValidationFailed(message)
        changed: list[str] = []
        if payload.text is not None and payload.text.casefold() != query.text.casefold():
            conflict = await self._queries.find_by_text(project_id, payload.text)
            if conflict is not None:
                message = "Ключевой запрос с таким текстом уже существует"
                raise ValidationFailed(message)
            query.text = payload.text
            changed.append("text")
        if payload.is_main is not None:
            if payload.is_main:
                await self._queries.clear_main(project_id, keep_id=query.id)
                query.is_main = True
                project.main_query_id = query.id
            else:
                query.is_main = False
                if project.main_query_id == query.id:
                    project.main_query_id = None
            changed.append("is_main")
        await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="query.update",
            entity="key_query",
            entity_id=query.id,
            payload={"fields": changed},
        )
        await self._session.commit()
        return QueryRead.model_validate(query)

    async def delete_query(self, project_id: int, query_id: int, *, actor: Actor) -> QueryRead:
        """Delete a query and return its state captured before deletion."""
        project = await self._require_project(project_id)
        query = await self._queries.get(project_id, query_id)
        if query is None:
            message = "Ключевой запрос не найден"
            raise NotFound(message)
        deleted = QueryRead.model_validate(query)
        was_main = query.is_main or project.main_query_id == query.id
        await self._queries.delete(query)
        if was_main:
            remaining = await self._queries.list_by_project(project_id)
            next_main = remaining[0] if remaining else None
            for candidate in remaining:
                candidate.is_main = candidate.id == (next_main.id if next_main else None)
            project.main_query_id = next_main.id if next_main else None
            await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="query.delete",
            entity="key_query",
            entity_id=query_id,
            payload={"text": query.text},
        )
        await self._session.commit()
        return deleted

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project


def _raw_terms(values: str | Iterable[str]) -> list[str]:
    chunks = [values] if isinstance(values, str) else list(values)
    return [chunk.strip() for chunk in chunks if chunk.strip()]
