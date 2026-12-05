"""Run detail, retry and recommendation endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Path, status

from research_panel.api.deps import DispatcherDep, SessionDep, SettingsDep
from research_panel.api.errors import (
    CONFLICT_RESPONSE,
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.models.enums import Actor
from research_panel.schemas.analysis import RunAnalysis
from research_panel.schemas.run import RetryRunRequest, RunDetail, RunSummary
from research_panel.services.factory import build_services
from research_panel.services.run import RunService

router = APIRouter(prefix="/runs", tags=["runs"])

RunId = Annotated[
    int,
    Path(description="Идентификатор запуска.", examples=[42]),
]


@router.get(
    "/{run_id}",
    response_model=RunDetail,
    summary="Детали запуска",
    response_description="Запуск со снимком выдачи и последней рекомендацией.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_run(run_id: RunId, session: SessionDep, settings: SettingsDep) -> RunDetail:
    """Возвращает запуск вместе со снимком выдачи и последней рекомендацией.

    Пока запуск в очереди или выполняется, блоки снимка пусты — их нужно перечитать после
    завершения. Требует авторизации администратора; для несуществующего запуска вернётся `404`
    с кодом `not_found`.
    """
    return await RunService(session, settings).get_detail(run_id)


@router.get(
    "/{run_id}/analysis",
    response_model=RunAnalysis,
    summary="Ключи и конкуренты",
    response_description="Ключи, разрывы, кластеры, матрица покрытия и закономерности выдачи.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_run_analysis(run_id: RunId, session: SessionDep, settings: SettingsDep) -> RunAnalysis:
    """Возвращает детерминированный анализ ключей и конкурентов по снимку запуска.

    Расчёт не использует LLM: интенты, приоритеты, разрывы, кластеры и матрица покрытия считаются
    правилами по данным снимка. Анализ сохраняется вместе со снимком; для старых снимков он
    пересчитывается на лету из имеющихся данных. Для запуска без снимка (в очереди или выполняется)
    возвращается пустой анализ с подсказкой в выводах, а не ошибка. Требует авторизации
    администратора; для несуществующего запуска вернётся `404` с кодом `not_found`.
    """
    return await RunService(session, settings).get_analysis(run_id)


@router.post(
    "/{run_id}/retry",
    response_model=RunSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Повторный запуск",
    response_description="Новый запуск создан и поставлен в очередь.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: VALIDATION_RESPONSE,
    },
)
async def retry_run(
    run_id: RunId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    payload: Annotated[RetryRunRequest | None, Body()] = None,
) -> RunSummary:
    """Создаёт новый запуск на основе исходного.

    Новый запуск ссылается на исходный через `parent_run_id` и повторяет его запрос и параметры
    съёма; `force_refresh` заставляет заново запросить источники вместо кеша. Ответ приходит
    сразу с карточкой запуска в очереди. Требует авторизации администратора.
    """
    request = payload or RetryRunRequest()
    services = build_services(session, settings, dispatcher=dispatcher)
    return await services.research.retry(
        run_id,
        actor=Actor.UI,
        force_refresh=request.force_refresh,
    )


@router.post(
    "/{run_id}/recommendation",
    response_model=RunSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Пересборка рекомендации",
    response_description="Запуск пересборки рекомендации поставлен в очередь.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: VALIDATION_RESPONSE,
    },
)
async def regenerate_recommendation(
    run_id: RunId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
) -> RunSummary:
    """Ставит в очередь новую рекомендацию по снимку запуска.

    Запуск создаётся в виде `research` с признаком пересборки рекомендации: источники повторно
    не опрашиваются, используется сохранённый снимок. Если снимка ещё нет, вернётся `409`
    с кодом `snapshot_not_found`; ненастроенная LLM даёт `422`. Требует авторизации администратора.
    """
    services = build_services(session, settings, dispatcher=dispatcher)
    return await services.research.regenerate_recommendation(run_id, actor=Actor.UI)
