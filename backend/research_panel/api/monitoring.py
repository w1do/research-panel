"""Monitoring overview, manual runs, series and diff endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Body, Path, Query, status

from research_panel.api.deps import DispatcherDep, SessionDep, SettingsDep
from research_panel.api.errors import (
    CONFLICT_RESPONSE,
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.models.enums import Actor, TriggeredBy
from research_panel.schemas.monitoring import (
    MonitoringDiffRead,
    MonitoringOverview,
    MonitoringRunRequest,
    MonitoringRunResult,
    MonitoringSeries,
)
from research_panel.services.factory import build_services

router = APIRouter(prefix="/projects", tags=["monitoring"])

ProjectId = Annotated[
    int,
    Path(description="Идентификатор проекта.", examples=[1]),
]
RunId = Annotated[
    int,
    Path(description="Идентификатор запуска мониторинга.", examples=[42]),
]


@router.get(
    "/{project_id}/monitoring",
    response_model=MonitoringOverview,
    summary="Состояние мониторинга",
    response_description="Состояние мониторинга проекта и сводка по запросам.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def monitoring_overview(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
) -> MonitoringOverview:
    """Возвращает состояние мониторинга проекта и сводку по каждому запросу.

    В ответе расписание, ближайший и последний запуски, текущая позиция своего сайта и счётчики
    последнего диффа по запросу. Требует авторизации администратора; данные только читаются.
    """
    return await build_services(session, settings).monitoring.overview(project_id)


@router.post(
    "/{project_id}/monitoring/run",
    response_model=MonitoringRunResult,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ручной запуск мониторинга",
    response_description="Созданные запуски и запросы, пропущенные из-за активного запуска.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: VALIDATION_RESPONSE,
    },
)
async def start_monitoring(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    payload: Annotated[MonitoringRunRequest | None, Body()] = None,
) -> MonitoringRunResult:
    """Ставит в очередь съём позиций по запросам проекта.

    Без тела снимаются все запросы проекта, с `query_ids` — только перечисленные. Запуски
    создаются со статусом `pending` и триггером `ui`; по запросам, где уже идёт запуск, они
    не создаются и попадают в `skipped`. Изменение пишется в журнал аудита. Требует авторизации
    администратора.
    """
    request = payload or MonitoringRunRequest()
    return await build_services(session, settings, dispatcher=dispatcher).monitoring.start_monitoring(
        project_id,
        query_ids=request.query_ids,
        force_refresh=request.force_refresh,
        actor=Actor.UI,
        triggered_by=TriggeredBy.UI,
    )


@router.get(
    "/{project_id}/monitoring/series",
    response_model=MonitoringSeries,
    summary="Ряды мониторинга",
    response_description="Дневные ряды позиций, видимости и трафика.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def monitoring_series(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    days: Annotated[
        int,
        Query(ge=1, le=365, description="Глубина рядов в днях, от 1 до 365."),
    ] = 30,
    query_id: Annotated[
        int | None,
        Query(description="Идентификатор ключевого запроса для фильтра; null — все запросы."),
    ] = None,
    limit_domains: Annotated[
        int,
        Query(ge=1, le=30, description="Сколько доменов включить в ряды, от 1 до 30."),
    ] = 10,
    kind: Annotated[
        Literal["all", "monitoring"],
        Query(description="Какие запуски учитывать: `all` — все, `monitoring` — только плановые и ручные."),
    ] = "all",
) -> MonitoringSeries:
    """Возвращает дневные ряды позиций, видимости и трафика по доменам проекта.

    Каждая точка — один домен за один день; домены упорядочены по видимости, свой сайт всегда
    попадает в выдачу. Требует авторизации администратора; данные только читаются.
    """
    return await build_services(session, settings).monitoring.series(
        project_id,
        days=days,
        query_id=query_id,
        limit_domains=limit_domains,
        kind=kind,
    )


@router.get(
    "/{project_id}/monitoring/diff/{run_id}",
    response_model=MonitoringDiffRead,
    summary="Дифф снимков",
    response_description="Изменения снимка относительно предыдущего.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def monitoring_diff(
    project_id: ProjectId,
    run_id: RunId,
    session: SessionDep,
    settings: SettingsDep,
) -> MonitoringDiffRead:
    """Возвращает изменения снимка запуска относительно предыдущего снимка.

    В ответе счётчики, сдвиги позиций, вошедшие и выпавшие строки выдачи, изменения метатегов
    и изменения покрытия ключевых фраз. Для первого снимка выставляется `baseline`. Требует
    авторизации администратора; запуск должен принадлежать указанному проекту, иначе `404`.
    """
    return await build_services(session, settings).monitoring.diff(project_id, run_id)
