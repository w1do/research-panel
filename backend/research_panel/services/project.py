"""Project workspace domain logic."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.exceptions import LimitExceeded, NotFound, ValidationFailed
from research_panel.models.enums import Actor, ServiceName
from research_panel.models.project import Project
from research_panel.models.query import KeyQuery
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.run import RunRepository, RunWithQuery
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from research_panel.schemas.query import QueryRead
from research_panel.schemas.run import RunSummary
from research_panel.services.audit import AuditService
from research_panel.services.rules import (
    COMPETITORS_WARNING,
    MAX_COMPETITORS,
    MAX_QUERIES_PER_PROJECT,
    MAX_QUERY_LENGTH,
    MIN_COMPETITORS,
    MONITORING_SOURCES_WARNING,
    dedupe_casefold,
    split_terms,
)
from research_panel.services.run_views import to_run_summary
from research_panel.services.urls import InvalidUrlError, normalize_url


class ProjectService:
    """Create, read, update and delete projects."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._projects = ProjectRepository(session)
        self._runs = RunRepository(session)
        self._service_settings = ServiceSettingRepository(session)
        self._audit = AuditService(session)

    async def list_projects(self) -> list[ProjectRead]:
        """Return every project with its queries and readiness flags."""
        projects = await self._projects.list()
        latest = await self._runs.latest_by_projects([project.id for project in projects])
        configured = await self._configured_sources()
        return [
            self._to_read(project, self._summary(latest.get(project.id)), configured) for project in projects
        ]

    async def get_project(self, project_id: int) -> ProjectRead:
        """Return one project or raise :class:`NotFound`."""
        project = await self._require_project(project_id)
        return self._to_read(project, await self._last_run(project.id), await self._configured_sources())

    async def create_project(self, payload: ProjectCreate, *, actor: Actor) -> ProjectRead:
        """Create a project together with its key queries."""
        if await self._projects.get_by_name(payload.name) is not None:
            message = "Проект с таким названием уже существует"
            raise ValidationFailed(message)
        terms = self._prepare_queries(payload.queries)
        main_text = payload.main_query.strip() if payload.main_query else terms[0]
        main_term = next((term for term in terms if term.casefold() == main_text.casefold()), None)
        if main_term is None:
            message = "Главный запрос отсутствует в списке ключевых запросов"
            raise ValidationFailed(message)

        site_url, site_domain = self._site_fields(payload.site_url)
        project = Project(
            name=payload.name,
            description=payload.description,
            region=payload.region,
            city=payload.city,
            language=payload.language,
            serp_type=payload.serp_type,
            search_engine=payload.search_engine,
            device=payload.device,
            competitor_criteria=payload.competitor_criteria,
            site_url=site_url,
            site_domain=site_domain,
            extra_features=payload.extra_features,
            monitoring_enabled=payload.monitoring_enabled,
        )
        project.queries = [
            KeyQuery(text=text, position=position, is_main=text == main_term)
            for position, text in enumerate(terms)
        ]
        await self._projects.create(project)
        main_query = next(query for query in project.queries if query.is_main)
        project.main_query_id = main_query.id
        await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="project.create",
            entity="project",
            entity_id=project.id,
            payload={"name": project.name, "queries": len(terms), "main_query_id": project.main_query_id},
        )
        await self._session.commit()
        loaded = await self._projects.reload(project.id)
        if loaded is None:  # pragma: no cover - the project was just committed
            message = "Проект не найден"
            raise NotFound(message)
        return self._to_read(loaded, None, await self._configured_sources())

    async def update_project(self, project_id: int, payload: ProjectUpdate, *, actor: Actor) -> ProjectRead:
        """Apply a partial update to a project."""
        project = await self._require_project(project_id)
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            message = "Не передано ни одного поля для обновления"
            raise ValidationFailed(message)
        for field, value in changes.items():
            if value is None and field in _NON_NULLABLE_PROJECT_FIELDS:
                message = f"Поле {field} не может быть null"
                raise ValidationFailed(message)
        if changes.get("description") is None:
            changes["description"] = ""
        if "site_url" in changes:
            site_url, site_domain = self._site_fields(changes["site_url"])
            changes["site_url"] = site_url
            changes["site_domain"] = site_domain
        new_name = changes.get("name")
        if isinstance(new_name, str) and new_name.casefold() != project.name.casefold():
            existing = await self._projects.get_by_name(new_name)
            if existing is not None and existing.id != project.id:
                message = "Проект с таким названием уже существует"
                raise ValidationFailed(message)
        for field, value in changes.items():
            setattr(project, field, value)
        await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="project.update",
            entity="project",
            entity_id=project.id,
            payload={"fields": sorted(changes)},
        )
        await self._session.commit()
        loaded = await self._projects.reload(project.id)
        if loaded is None:  # pragma: no cover - the project was just committed
            message = "Проект не найден"
            raise NotFound(message)
        return self._to_read(
            loaded,
            await self._last_run(loaded.id),
            await self._configured_sources(),
        )

    async def delete_project(self, project_id: int, *, actor: Actor) -> ProjectRead:
        """Delete a project and return its state captured before deletion."""
        project = await self._require_project(project_id)
        deleted = self._to_read(
            project,
            await self._last_run(project.id),
            await self._configured_sources(),
        )
        await self._projects.delete(project)
        await self._audit.record(
            actor=actor,
            action="project.delete",
            entity="project",
            entity_id=project_id,
            payload={"name": project.name},
        )
        await self._session.commit()
        return deleted

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project

    @staticmethod
    def _prepare_queries(values: str | list[str]) -> list[str]:
        terms = split_terms(values)
        if not terms:
            message = "Добавьте хотя бы один ключевой запрос"
            raise ValidationFailed(message)
        for term in terms:
            if len(term) > MAX_QUERY_LENGTH:
                message = f"Ключевой запрос длиннее {MAX_QUERY_LENGTH} символов: {term[:50]}…"
                raise ValidationFailed(message)
        unique = dedupe_casefold(terms)
        if len(unique) > MAX_QUERIES_PER_PROJECT:
            message = f"На проект допускается не более {MAX_QUERIES_PER_PROJECT} ключевых запросов"
            raise LimitExceeded(message)
        return unique

    async def _last_run(self, project_id: int) -> RunSummary | None:
        latest = await self._runs.latest_by_project(project_id)
        return self._summary(latest)

    @staticmethod
    def _summary(latest: RunWithQuery | None) -> RunSummary | None:
        if latest is None:
            return None
        run, query_text = latest
        return to_run_summary(run, query_text)

    @staticmethod
    def _site_fields(raw: str | None) -> tuple[str | None, str | None]:
        if raw is None or not raw.strip():
            return None, None
        try:
            normalized = normalize_url(raw)
        except InvalidUrlError as error:
            message = f"Некорректный адрес сайта: {error}"
            raise ValidationFailed(message) from error
        return normalized.url, normalized.domain

    async def _configured_sources(self) -> set[ServiceName]:
        return await self._service_settings.configured_services(
            (ServiceName.SERPAPI, ServiceName.KEYSSO, ServiceName.SEMRUSH)
        )

    def _to_read(
        self,
        project: Project,
        last_run: RunSummary | None,
        configured_sources: set[ServiceName],
    ) -> ProjectRead:
        valid_competitors = sum(1 for competitor in project.competitors if competitor.is_valid)
        warnings: list[str] = []
        if valid_competitors < MIN_COMPETITORS:
            warnings.append(COMPETITORS_WARNING)
        if project.monitoring_enabled and not configured_sources:
            warnings.append(MONITORING_SOURCES_WARNING)
        competitors_ready = MIN_COMPETITORS <= valid_competitors <= MAX_COMPETITORS
        queries = sorted(project.queries, key=lambda query: (query.position, query.id))
        return ProjectRead(
            id=project.id,
            name=project.name,
            description=project.description,
            region=project.region,
            city=project.city,
            language=project.language,
            serp_type=project.serp_type,
            search_engine=project.search_engine,
            device=project.device,
            competitor_criteria=project.competitor_criteria,
            site_url=project.site_url,
            site_domain=project.site_domain,
            extra_features=dict(project.extra_features),
            main_query_id=project.main_query_id,
            monitoring_enabled=project.monitoring_enabled,
            created_at=project.created_at,
            updated_at=project.updated_at,
            queries=[QueryRead.model_validate(query) for query in queries],
            last_run=last_run,
            competitors_count=len(project.competitors),
            competitors_ready=competitors_ready,
            warnings=warnings,
        )


_NON_NULLABLE_PROJECT_FIELDS = frozenset(
    {
        "name",
        "language",
        "serp_type",
        "search_engine",
        "device",
        "extra_features",
        "monitoring_enabled",
    }
)
