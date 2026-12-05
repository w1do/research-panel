"""Project tools: list, read, create, update and delete workspaces."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from research_panel.models.enums import Actor, Device, SearchEngine, SerpType
from research_panel.schemas.project import ProjectCreate, ProjectUpdate
from research_panel.services.project import ProjectService

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error

CONFIRMATION_REQUIRED = (
    "confirmation_required: удаление не выполнено. Передайте confirm=true, "
    "чтобы безвозвратно удалить проект вместе с ключевыми запросами и конкурентами."
)
PROJECT_UPDATE_FIELDS = frozenset(ProjectUpdate.model_fields)


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach project tools to the MCP server."""

    @mcp.tool()
    async def list_projects() -> list[dict[str, Any]]:
        """Вернуть все проекты панели с их ключевыми запросами и готовностью к анализу.

        Вызывай первым, чтобы найти нужный проект по имени или id. Поля
        competitors_count, competitors_ready и warnings показывают, хватает ли
        проекту конкурентов для полного анализа.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                projects = await ProjectService(session).list_projects()
        return [project.model_dump(mode="json") for project in projects]

    @mcp.tool()
    async def get_project(project_id: int) -> dict[str, Any]:
        """Вернуть карточку одного проекта по id.

        Вызывай, когда нужны параметры конкретного проекта: регион, поисковик,
        устройство, ключевые запросы, количество конкурентов и предупреждения.
        """
        with domain_errors():
            async with runtime.database.session() as session:
                project = await ProjectService(session).get_project(project_id)
        return project.model_dump(mode="json")

    @mcp.tool()
    async def create_project(
        name: str,
        queries: list[str],
        description: str = "",
        region: str | None = None,
        city: str | None = None,
        language: str = "ru",
        serp_type: SerpType = SerpType.ORGANIC,
        search_engine: SearchEngine = SearchEngine.GOOGLE,
        device: Device = Device.DESKTOP,
        competitor_criteria: str | None = None,
        site_url: str | None = None,
        extra_features: dict[str, Any] | None = None,
        main_query: str | None = None,
        monitoring_enabled: bool = False,
    ) -> dict[str, Any]:
        """Создать проект ресерча вместе с ключевыми запросами.

        Вызывай, когда нужного проекта ещё нет. queries — список ключевых
        фраз; первая из них становится главным запросом, если main_query не
        задан. site_url — адрес своего сайта: по нему считаются позиции в
        выдаче и мониторинге. После создания вызови add_competitors: рекомендуется
        10–30 ссылок конкурентов, меньше 10 даёт неполный анализ.
        """
        payload = ProjectCreate(
            name=name,
            description=description,
            queries=queries,
            region=region,
            city=city,
            language=language,
            serp_type=serp_type,
            search_engine=search_engine,
            device=device,
            competitor_criteria=competitor_criteria,
            site_url=site_url,
            extra_features=extra_features or {},
            main_query=main_query,
            monitoring_enabled=monitoring_enabled,
        )
        with domain_errors():
            async with runtime.database.session() as session:
                project = await ProjectService(session).create_project(payload, actor=Actor.MCP)
        return project.model_dump(mode="json")

    @mcp.tool()
    async def update_project(
        project_id: int,
        name: str | None = None,
        description: str | None = None,
        region: str | None = None,
        city: str | None = None,
        language: str | None = None,
        serp_type: SerpType | None = None,
        search_engine: SearchEngine | None = None,
        device: Device | None = None,
        competitor_criteria: str | None = None,
        site_url: str | None = None,
        extra_features: dict[str, Any] | None = None,
        monitoring_enabled: bool | None = None,
        clear_fields: list[str] | None = None,
    ) -> dict[str, Any]:
        """Изменить поисковые параметры проекта.

        Передавай только те поля, которые нужно поменять: регион, город,
        поисковик, устройство, описание, site_url, критерии конкурентов, флаг
        мониторинга. clear_fields — имена необязательных полей (region, city,
        competitor_criteria, site_url, description), которые нужно очистить:
        они передаются как null, и бэкенд отклоняет очистку обязательных полей.
        Ключевые запросы и конкуренты меняются отдельными инструментами.
        """
        changes: dict[str, Any] = {
            "name": name,
            "description": description,
            "region": region,
            "city": city,
            "language": language,
            "serp_type": serp_type,
            "search_engine": search_engine,
            "device": device,
            "competitor_criteria": competitor_criteria,
            "site_url": site_url,
            "extra_features": extra_features,
            "monitoring_enabled": monitoring_enabled,
        }
        payload = _update_payload(changes, clear_fields)
        with domain_errors():
            async with runtime.database.session() as session:
                project = await ProjectService(session).update_project(project_id, payload, actor=Actor.MCP)
        return project.model_dump(mode="json")

    @mcp.tool()
    async def delete_project(project_id: int, confirm: bool = False) -> dict[str, Any]:
        """Удалить проект со всеми запросами, конкурентами и прогонами.

        Необратимая операция: без confirm=true инструмент не выполняется и
        возвращает ошибку. Вызывай только по явной просьбе пользователя.
        """
        if not confirm:
            raise ToolError(CONFIRMATION_REQUIRED)
        with domain_errors():
            async with runtime.database.session() as session:
                project = await ProjectService(session).delete_project(project_id, actor=Actor.MCP)
        return project.model_dump(mode="json")


def _update_payload(changes: dict[str, Any], clear_fields: list[str] | None) -> ProjectUpdate:
    clearing = list(dict.fromkeys(clear_fields or []))
    unknown = sorted(set(clearing) - PROJECT_UPDATE_FIELDS)
    if unknown:
        raise validation_error(f"неизвестные поля для очистки: {', '.join(unknown)}")
    conflicts = sorted(name for name in clearing if changes.get(name) is not None)
    if conflicts:
        raise validation_error(f"поле передано и значением, и в clear_fields: {', '.join(conflicts)}")
    values = {name: value for name, value in changes.items() if value is not None}
    for name in clearing:
        values[name] = None
    return ProjectUpdate(**values)
