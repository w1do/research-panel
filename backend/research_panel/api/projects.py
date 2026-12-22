"""Project workspace, key query and competitor endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Path, Response, status

from research_panel.api.deps import DispatcherDep, SessionDep, SettingsDep
from research_panel.api.errors import NOT_FOUND_RESPONSE, UNAUTHORIZED_RESPONSE, VALIDATION_RESPONSE
from research_panel.models.enums import Actor
from research_panel.schemas.competitor import CompetitorBulkCreate, CompetitorBulkResult, CompetitorRead
from research_panel.schemas.competitor_discovery import (
    CandidateIdsRequest,
    CandidateRejectResult,
    CompetitorDiscoveryDetail,
    CompetitorDiscoveryRead,
    CompetitorDiscoveryStart,
)
from research_panel.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from research_panel.schemas.query import (
    QueryBulkCreate,
    QueryBulkResult,
    QueryPruneRequest,
    QueryPruneResult,
    QueryRead,
    QueryUpdate,
)
from research_panel.services.competitor import CompetitorService
from research_panel.services.factory import build_services
from research_panel.services.project import ProjectService
from research_panel.services.query import QueryService

router = APIRouter(prefix="/projects", tags=["projects"])

_ACTOR = Actor.UI

ProjectId = Annotated[
    int,
    Path(description="Идентификатор проекта.", examples=[1]),
]
QueryId = Annotated[
    int,
    Path(description="Идентификатор ключевого запроса внутри проекта.", examples=[7]),
]
CompetitorId = Annotated[
    int,
    Path(description="Идентификатор конкурента внутри проекта.", examples=[3]),
]
DiscoveryId = Annotated[
    int,
    Path(description="Идентификатор запуска автоматического поиска конкурентов.", examples=[4]),
]


@router.get(
    "",
    response_model=list[ProjectRead],
    summary="Список проектов",
    response_description="Проекты рабочего пространства.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def list_projects(session: SessionDep) -> list[ProjectRead]:
    """Возвращает все проекты рабочего пространства.

    В карточку входят ключевые запросы, последний запуск, число конкурентов и предупреждения
    о неполной настройке. Требует авторизации администратора; данные только читаются.
    """
    return await ProjectService(session).list_projects()


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Создание проекта",
    response_description="Проект создан вместе с ключевыми запросами.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def create_project(payload: ProjectCreate, session: SessionDep) -> ProjectRead:
    """Создаёт проект вместе с ключевыми запросами.

    Минимум один запрос обязателен, название проекта должно быть уникальным. Изменение пишется
    в журнал аудита с актором `ui`. Требует авторизации администратора; при нарушении правил
    вернётся `422`.
    """
    return await ProjectService(session).create_project(payload, actor=_ACTOR)


@router.get(
    "/{project_id}",
    response_model=ProjectRead,
    summary="Карточка проекта",
    response_description="Карточка запрошенного проекта.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_project(project_id: ProjectId, session: SessionDep) -> ProjectRead:
    """Возвращает один проект по идентификатору.

    Ответ совпадает с элементом списка проектов. Требует авторизации администратора; для
    несуществующего проекта вернётся `404` с кодом `not_found`.
    """
    return await ProjectService(session).get_project(project_id)


@router.patch(
    "/{project_id}",
    response_model=ProjectRead,
    summary="Обновление проекта",
    response_description="Обновлённая карточка проекта.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def update_project(project_id: ProjectId, payload: ProjectUpdate, session: SessionDep) -> ProjectRead:
    """Частично обновляет параметры поиска проекта.

    Меняются только переданные поля; смена поисковика, региона или устройства влияет на следующие
    запуски, но не пересчитывает уже сохранённые снимки. Изменение пишется в журнал аудита.
    Требует авторизации администратора.
    """
    return await ProjectService(session).update_project(project_id, payload, actor=_ACTOR)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удаление проекта",
    response_description="Проект удалён, тело ответа пустое.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def delete_project(project_id: ProjectId, session: SessionDep) -> Response:
    """Удаляет проект вместе с запросами, конкурентами, запусками и снимками.

    Операция необратима и каскадно чистит связанные данные; факт удаления попадает в журнал аудита.
    Требует авторизации администратора; при отсутствии проекта вернётся `404`.
    """
    await ProjectService(session).delete_project(project_id, actor=_ACTOR)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{project_id}/queries",
    response_model=list[QueryRead],
    summary="Список ключевых запросов",
    response_description="Ключевые запросы проекта в порядке position.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def list_queries(project_id: ProjectId, session: SessionDep) -> list[QueryRead]:
    """Возвращает ключевые запросы проекта в порядке position.

    Требует авторизации администратора; для несуществующего проекта вернётся `404`
    с кодом `not_found`.
    """
    return await QueryService(session).list_queries(project_id)


@router.post(
    "/{project_id}/queries",
    response_model=QueryBulkResult,
    status_code=status.HTTP_201_CREATED,
    summary="Добавление ключевых запросов",
    response_description="Добавленные запросы, пропущенные дубли и новое общее количество.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def add_queries(
    project_id: ProjectId, payload: QueryBulkCreate, session: SessionDep
) -> QueryBulkResult:
    """Добавляет ключевые запросы пакетом.

    Дубли (включая уже существующие) не создаются и возвращаются в поле `duplicates`; превышение
    лимита запросов на проект отклоняется кодом `limit_exceeded` со статусом `422`. Изменение
    пишется в журнал аудита. Требует авторизации администратора.
    """
    return await QueryService(session).add_queries(project_id, payload.queries, actor=_ACTOR)


@router.post(
    "/{project_id}/queries/prune-irrelevant",
    response_model=QueryPruneResult,
    summary="Очистка нерелевантных ключевых запросов",
    response_description="Кандидаты на удаление или удалённые запросы.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def prune_irrelevant_queries(
    project_id: ProjectId,
    session: SessionDep,
    payload: Annotated[QueryPruneRequest | None, Body()] = None,
) -> QueryPruneResult:
    """Находит запросы, нерелевантные главному или указанному запросу.

    По умолчанию работает в режиме dry_run и только возвращает список кандидатов.
    Для удаления нужно передать dry_run=false и confirm=true; иначе вернётся
    confirmation_required. Главный запрос не удаляется, операция пишется в аудит.
    Требует авторизации администратора.
    """
    return await QueryService(session).prune_irrelevant(
        project_id,
        payload or QueryPruneRequest(),
        actor=_ACTOR,
    )


@router.patch(
    "/{project_id}/queries/{query_id}",
    response_model=QueryRead,
    summary="Обновление ключевого запроса",
    response_description="Обновлённый ключевой запрос.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def update_query(
    project_id: ProjectId,
    query_id: QueryId,
    payload: QueryUpdate,
    session: SessionDep,
) -> QueryRead:
    """Переименовывает запрос или делает его основным.

    Переданные поля применяются, остальные не меняются; назначение основного запроса снимает
    признак с прежнего. Изменение пишется в журнал аудита. Требует авторизации администратора.
    """
    return await QueryService(session).update_query(project_id, query_id, payload, actor=_ACTOR)


@router.delete(
    "/{project_id}/queries/{query_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удаление ключевого запроса",
    response_description="Запрос удалён, тело ответа пустое.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def delete_query(project_id: ProjectId, query_id: QueryId, session: SessionDep) -> Response:
    """Удаляет ключевой запрос проекта.

    Если запрос был основным, проект остаётся без основного запроса. Факт удаления попадает
    в журнал аудита. Требует авторизации администратора.
    """
    await QueryService(session).delete_query(project_id, query_id, actor=_ACTOR)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{project_id}/competitors",
    response_model=list[CompetitorRead],
    summary="Список конкурентов",
    response_description="Конкуренты проекта, включая ссылки с ошибкой валидации.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def list_competitors(project_id: ProjectId, session: SessionDep) -> list[CompetitorRead]:
    """Возвращает конкурентов проекта, включая ссылки с ошибкой валидации.

    Требует авторизации администратора; для несуществующего проекта вернётся `404`.
    """
    return await CompetitorService(session).list_competitors(project_id)


@router.post(
    "/{project_id}/competitors",
    response_model=CompetitorBulkResult,
    status_code=status.HTTP_201_CREATED,
    summary="Добавление конкурентов",
    response_description="Сохранённые, отклонённые и дублирующиеся ссылки.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def add_competitors(
    project_id: ProjectId,
    payload: CompetitorBulkCreate,
    session: SessionDep,
) -> CompetitorBulkResult:
    """Добавляет конкурентов пакетом.

    Ссылки с ошибкой сохраняются с `is_valid=false` и попадают в `invalid`, повторы — в
    `duplicates`; превышение лимита отклоняется кодом `limit_exceeded` со статусом `422`.
    Изменение пишется в журнал аудита. Требует авторизации администратора.
    """
    return await CompetitorService(session).add_competitors(project_id, payload.urls, actor=_ACTOR)


@router.delete(
    "/{project_id}/competitors/{competitor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удаление конкурента",
    response_description="Конкурент удалён, тело ответа пустое.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def delete_competitor(
    project_id: ProjectId, competitor_id: CompetitorId, session: SessionDep
) -> Response:
    """Убирает конкурента из проекта.

    Уже собранные снимки не пересчитываются. Факт удаления попадает в журнал аудита.
    Требует авторизации администратора.
    """
    await CompetitorService(session).delete_competitor(project_id, competitor_id, actor=_ACTOR)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/competitors/discover",
    response_model=CompetitorDiscoveryRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Запустить поиск конкурентов",
    response_description="Запуск создан и поставлен в очередь.",
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        409: {"description": "Поиск уже выполняется; в details есть discovery_id."},
        422: VALIDATION_RESPONSE,
    },
)
async def discover_competitors(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    dispatcher: DispatcherDep,
    payload: Annotated[CompetitorDiscoveryStart | None, Body()] = None,
) -> CompetitorDiscoveryRead:
    """Находит конкурентов по SERP, Keys.so и SemRush и собирает их ключи.

    Режим `combined` использует все включённые источники и запросный сигнал
    SemRush, режим `semrush` — только SemRush по переданному ВЧ-запросу или
    главному запросу проекта. Сильные кандидаты добавляются автоматически,
    остальные остаются предложениями; ключи конкурентов добавляются в запросы
    проекта до лимита 200, если `include_keywords=true`.
    Если поиск уже выполняется, вернётся `409` с кодом `discovery_in_progress` и
    `details.discovery_id`. Требует авторизации администратора.
    """
    services = build_services(session, settings, dispatcher=dispatcher)
    return await services.discoveries.start(
        project_id,
        actor=Actor.UI,
        payload=payload or CompetitorDiscoveryStart(),
    )


@router.get(
    "/{project_id}/competitors/discoveries/latest",
    response_model=CompetitorDiscoveryDetail,
    summary="Последний поиск конкурентов",
    response_description="Последний запуск вместе с кандидатами.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def latest_competitor_discovery(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
) -> CompetitorDiscoveryDetail:
    """Возвращает последний запуск поиска конкурентов и его кандидатов.

    Требует авторизации администратора; если поиск ещё не запускался — `404`.
    """
    return await build_services(session, settings).discoveries.latest(project_id)


@router.get(
    "/{project_id}/competitors/discoveries/{discovery_id}",
    response_model=CompetitorDiscoveryDetail,
    summary="Поиск конкурентов по id",
    response_description="Запуск вместе с кандидатами.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_competitor_discovery(
    project_id: ProjectId,
    discovery_id: DiscoveryId,
    session: SessionDep,
    settings: SettingsDep,
) -> CompetitorDiscoveryDetail:
    """Возвращает конкретный запуск поиска конкурентов.

    Требует авторизации администратора; для чужого или несуществующего запуска — `404`.
    """
    return await build_services(session, settings).discoveries.get(project_id, discovery_id)


@router.post(
    "/{project_id}/competitors/candidates/accept",
    response_model=CompetitorBulkResult,
    summary="Принять кандидатов",
    response_description="Добавленные конкуренты, дубли и итоговое количество.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def accept_competitor_candidates(
    project_id: ProjectId,
    payload: CandidateIdsRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> CompetitorBulkResult:
    """Добавляет выбранных кандидатов в реестр конкурентов.

    Уже существующие домены возвращаются в `duplicates`, превышение лимита — `limit_exceeded`.
    Изменение пишется в журнал аудита. Требует авторизации администратора.
    """
    return await build_services(session, settings).discoveries.accept(
        project_id,
        payload.candidate_ids,
        actor=Actor.UI,
    )


@router.post(
    "/{project_id}/competitors/candidates/reject",
    response_model=CandidateRejectResult,
    summary="Отклонить кандидатов",
    response_description="Сколько кандидатов отклонено.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def reject_competitor_candidates(
    project_id: ProjectId,
    payload: CandidateIdsRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> CandidateRejectResult:
    """Отклоняет кандидатов, чтобы они не предлагались повторно.

    Изменение пишется в журнал аудита. Требует авторизации администратора.
    """
    return await build_services(session, settings).discoveries.reject(
        project_id,
        payload.candidate_ids,
        actor=Actor.UI,
    )


@router.post(
    "/{project_id}/competitor-discovery/recalibrate",
    response_model=CompetitorDiscoveryDetail,
    summary="Пересчитать кандидатов автопоиска",
    response_description="Последний запуск с пересчитанными pending-кандидатами.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def recalibrate_competitor_discovery(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
) -> CompetitorDiscoveryDetail:
    """Пересчитывает pending-кандидатов последнего запуска по истории проекта.

    Провайдеры не вызываются, авто-добавление не выполняется. Калибровка
    сохраняется в запуске и попадает в аудит. Требует авторизации администратора.
    """
    return await build_services(session, settings).discoveries.recalibrate(
        project_id,
        actor=Actor.UI,
    )
