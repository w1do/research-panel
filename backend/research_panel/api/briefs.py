"""Content brief endpoints."""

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
from research_panel.schemas.brief import ContentBriefCreate, ContentBriefRead
from research_panel.services.factory import build_services

router = APIRouter(tags=["briefs"])

RunId = Annotated[int, Path(description="Идентификатор запуска.", examples=[42])]
BriefId = Annotated[int, Path(description="Идентификатор контент-брифа.", examples=[3])]


@router.post(
    "/runs/{run_id}/briefs",
    response_model=ContentBriefRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Создание контент-брифа",
    response_description="Бриф создан и поставлен в очередь.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: VALIDATION_RESPONSE,
    },
)
async def create_brief(
    run_id: RunId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    payload: Annotated[ContentBriefCreate | None, Body()] = None,
) -> ContentBriefRead:
    """Ставит в очередь детальный контент-бриф по кластеру анализа запуска.

    Без тела выбирается первый кластер анализа. `cluster_id` задаёт кластер, `keyword` — целевой
    ключ (если он входит в кластер, кластер подставляется сам), `page_type` переопределяет тип
    страницы. Генерация идёт в фоне через Celery; результат забирается через
    `GET /api/briefs/{brief_id}`. Неизвестный `cluster_id` даёт `404`, отсутствие снимка — `409`
    `snapshot_not_found`, ненастроенная LLM — `422` `llm_not_configured`. Требует авторизации.
    """
    services = build_services(session, settings, dispatcher=dispatcher)
    return await services.briefs.start(run_id, payload or ContentBriefCreate(), actor=Actor.UI)


@router.get(
    "/runs/{run_id}/briefs",
    response_model=list[ContentBriefRead],
    summary="Список контент-брифов запуска",
    response_description="Брифы запуска от новых к старым.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def list_briefs(
    run_id: RunId,
    session: SessionDep,
    settings: SettingsDep,
) -> list[ContentBriefRead]:
    """Возвращает все контент-брифы запуска, включая ошибочные.

    Требует авторизации администратора; для несуществующего запуска вернётся `404`.
    """
    return await build_services(session, settings).briefs.list_by_run(run_id)


@router.get(
    "/briefs/{brief_id}",
    response_model=ContentBriefRead,
    summary="Контент-бриф",
    response_description="Сохранённый бриф со статусом и payload.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_brief(
    brief_id: BriefId,
    session: SessionDep,
    settings: SettingsDep,
) -> ContentBriefRead:
    """Возвращает один контент-бриф по идентификатору.

    Пока бриф в очереди, `status` равен `pending`, а `payload` — null. При ошибке заполнены
    `error` и `error_code`. Требует авторизации администратора.
    """
    return await build_services(session, settings).briefs.get(brief_id)
