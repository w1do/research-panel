"""Service and application settings endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Path

from research_panel.api.deps import SessionDep, SettingsDep
from research_panel.api.errors import (
    UNAUTHORIZED_RESPONSE,
    UPSTREAM_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.models.enums import Actor, ServiceName
from research_panel.schemas.settings import (
    AppSettingsRead,
    AppSettingsUpdate,
    LlmModelRead,
    ServiceCheckRead,
    ServiceCheckRequest,
    ServiceSettingRead,
    ServiceSettingUpdate,
)
from research_panel.services.settings import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"])

ServiceCode = Annotated[
    ServiceName,
    Path(
        description="Код сервиса: `serpapi`, `keysso`, `semrush` или `llm`.",
        examples=["serpapi"],
    ),
]


@router.get(
    "/services",
    response_model=list[ServiceSettingRead],
    summary="Список сервисов",
    response_description="Настройки всех сервисов; ключи и прокси маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def list_services(session: SessionDep, settings: SettingsDep) -> list[ServiceSettingRead]:
    """Возвращает настройки всех внешних сервисов в стабильном порядке.

    Ключи и прокси приходят только в маскированном виде; открытые значения не возвращаются.
    Требует авторизации администратора; данные только читаются.
    """
    return await SettingsService(session, settings).list_services()


@router.get(
    "/services/llm/models",
    response_model=list[LlmModelRead],
    summary="Модели LLM-сервиса",
    response_description="Модели, доступные настроенному LLM-сервису.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE, 502: UPSTREAM_RESPONSE},
)
async def list_llm_models(session: SessionDep, settings: SettingsDep) -> list[LlmModelRead]:
    """Возвращает модели, которые предлагает настроенный LLM-сервис.

    Запрос уходит во внешний шлюз синхронно с таймаутом 20 секунд, поэтому ответ зависит от его
    доступности. Если ключ LLM не задан, вернётся `422` с кодом `llm_not_configured`. Любая ошибка
    провайдера — таймаут, недоступность, отказ авторизации или неразбираемый ответ — возвращается
    как `502` с кодом `provider_error` и понятным `message` от провайдера, например «LLM не ответил
    за отведённое время». Требует авторизации администратора.
    """
    return await SettingsService(session, settings).list_llm_models()


@router.get(
    "/services/{service}",
    response_model=ServiceSettingRead,
    summary="Настройки сервиса",
    response_description="Настройки сервиса; ключ и прокси маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_service(
    service: ServiceCode,
    session: SessionDep,
    settings: SettingsDep,
) -> ServiceSettingRead:
    """Возвращает настройки одного сервиса.

    Если сервис ни разу не сохраняли, приходят значения по умолчанию с `has_key=false`.
    Ключ и прокси маскируются. Требует авторизации администратора; неизвестный код сервиса
    даёт `422`.
    """
    return await SettingsService(session, settings).get_service(service)


@router.patch(
    "/services/{service}",
    response_model=ServiceSettingRead,
    summary="Обновление сервиса",
    response_description="Сохранённые настройки сервиса; ключ и прокси маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def update_service(
    service: ServiceCode,
    payload: ServiceSettingUpdate,
    session: SessionDep,
    settings: SettingsDep,
) -> ServiceSettingRead:
    """Частично обновляет настройки сервиса.

    Меняются только переданные поля. Ключ и прокси шифруются при сохранении и возвращаются
    исключительно маскированными; `clear_api_key` удаляет ключ, а сочетать его с `api_key`
    нельзя. Поле `model` допустимо только для сервиса `llm`. Изменение пишется в журнал аудита.
    Требует авторизации администратора.
    """
    return await SettingsService(session, settings).update_service(service, payload, actor=Actor.UI)


@router.post(
    "/services/{service}/test",
    response_model=ServiceCheckRead,
    summary="Проверка подключения к сервису",
    response_description="Итог проверки подключения к сервису.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def test_service(
    service: ServiceCode,
    session: SessionDep,
    settings: SettingsDep,
    payload: Annotated[ServiceCheckRequest | None, Body()] = None,
) -> ServiceCheckRead:
    """Проверяет подключение к сервису и возвращает итог проверки.

    Без тела используются сохранённые настройки, с телом — переданные переопределения, которые
    на диск не попадают. Проверка синхронная: один запрос во внешний сервис с таймаутом 20 секунд.
    Неуспех подключения не меняет HTTP-код — ответ всегда `200`, а причина приходит в полях
    `status` и `code`:

    * `ok` — ключ принят, подключение работает;
    * `warning` — ключ не задан (`code=not_configured`) или выбранная модель отсутствует
      у LLM-сервиса (`code=model_not_found`);
    * `error` и `code` с причиной: `auth_failed` — неверный ключ (у SemRush это HTTP 400
      с «ERROR 120/122» либо JSON «invalid api key»); `quota_exceeded` — исчерпаны лимиты;
      `unavailable` — таймаут 20 секунд, HTTP 429 или блокировка Cloudflare «error code: 1010»;
      `geo_blocked` — SemRush HTTP 448, нужен `proxy_url`; `forbidden` — у ключа OpenCode Go
      нет подписки; `invalid_response` — ответ сервиса не удалось разобрать.

    Результат пишется в журнал аудита. Требует авторизации администратора.
    """
    return await SettingsService(session, settings).test_service(
        service,
        payload or ServiceCheckRequest(),
        actor=Actor.UI,
    )


@router.get(
    "/app",
    response_model=AppSettingsRead,
    summary="Настройки приложения",
    response_description="Настройки уровня приложения.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def get_app_settings(session: SessionDep, settings: SettingsDep) -> AppSettingsRead:
    """Возвращает настройки уровня приложения.

    Это срок хранения данных, часовой пояс, расписание мониторинга и маскированный прокси
    загрузки страниц. Требует авторизации администратора; данные только читаются.
    """
    return await SettingsService(session, settings).get_app()


@router.patch(
    "/app",
    response_model=AppSettingsRead,
    summary="Обновление настроек приложения",
    response_description="Сохранённые настройки приложения.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def update_app_settings(
    payload: AppSettingsUpdate,
    session: SessionDep,
    settings: SettingsDep,
) -> AppSettingsRead:
    """Частично обновляет настройки приложения.

    Меняются только переданные поля; прокси загрузки страниц шифруется и возвращается
    маскированным. Изменение пишется в журнал аудита. Требует авторизации администратора.
    """
    return await SettingsService(session, settings).update_app(payload, actor=Actor.UI)
