"""Research start and run list endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Path, Query, status

from research_panel.api.deps import DispatcherDep, SessionDep, SettingsDep
from research_panel.api.errors import (
    CONFLICT_RESPONSE,
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.models.enums import Actor, RunKind
from research_panel.schemas.research import ResearchRequest
from research_panel.schemas.run import RunSummary
from research_panel.services.factory import build_services
from research_panel.services.run import RunService

router = APIRouter(prefix="/projects", tags=["research"])

ProjectId = Annotated[
    int,
    Path(description="Идентификатор проекта.", examples=[1]),
]


@router.post(
    "/{project_id}/research",
    response_model=RunSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Запуск исследования",
    response_description="Запуск создан и поставлен в очередь.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: VALIDATION_RESPONSE,
    },
)
async def start_research(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    payload: Annotated[ResearchRequest | None, Body()] = None,
) -> RunSummary:
    """Ставит в очередь разовый анализ по запросу проекта.

    Запрос берётся из тела (`query_id` или `query`), иначе используется основной запрос проекта.
    Ответ приходит сразу с карточкой запуска в статусе `pending` — данные источников собираются
    в фоне, результат забирается через `GET /api/runs/{run_id}`. Если по запросу уже идёт запуск,
    вернётся `409` с кодом `run_in_progress`; нехватка настроенных источников или LLM даёт `422`.
    Требует авторизации администратора.
    """
    request = payload or ResearchRequest()
    services = build_services(session, settings, dispatcher=dispatcher)
    return await services.research.start_research(project_id, request, actor=Actor.UI)


@router.get(
    "/{project_id}/runs",
    response_model=list[RunSummary],
    summary="Список запусков проекта",
    response_description="Запуски проекта от новых к старым.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def list_runs(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    kind: Annotated[
        RunKind | None,
        Query(description="Фильтр по виду запуска: `research` или `monitoring`; null — все виды."),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=200, description="Сколько запусков вернуть, от 1 до 200."),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, description="Сколько запусков пропустить перед выдачей."),
    ] = 0,
) -> list[RunSummary]:
    """Возвращает запуски проекта от новых к старым.

    Поддерживает фильтр по виду запуска и постраничную выдачу через `limit`/`offset`.
    Требует авторизации администратора; для несуществующего проекта вернётся `404`.
    """
    return await RunService(session, settings).list_runs(
        project_id,
        kind=kind,
        limit=limit,
        offset=offset,
    )
