"""Provider module endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path

from research_panel.api.deps import SessionDep, SettingsDep
from research_panel.api.errors import (
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.models.enums import Actor
from research_panel.modules.service import ModuleService
from research_panel.schemas.modules import (
    ModuleListRead,
    ModuleRead,
    ModuleTestRead,
    ModuleUpdate,
)

router = APIRouter(prefix="/modules", tags=["modules"])

ModuleId = Annotated[
    str,
    Path(
        description="Код модуля: `serpapi`, `keysso`, `semrush` или `llm`.",
        examples=["serpapi"],
    ),
]


@router.get(
    "",
    response_model=ModuleListRead,
    summary="Список модулей провайдеров",
    response_description="Манифесты модулей, их состояние и настройки; секреты маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def list_modules(session: SessionDep, settings: SettingsDep) -> ModuleListRead:
    """Возвращает все модули провайдеров в стабильном порядке.

    Список строится из манифестов модулей: роли, приоритет фолбэка, схема настроек,
    состояние и последняя проверка. Секреты приходят только в маскированном виде.
    Требует авторизации администратора; данные только читаются.
    """
    items = await ModuleService(session, settings).list_modules()
    return ModuleListRead(items=items)


@router.get(
    "/{module_id}",
    response_model=ModuleRead,
    summary="Модуль провайдера",
    response_description="Манифест модуля, его состояние и настройки; секреты маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_module(
    module_id: ModuleId,
    session: SessionDep,
    settings: SettingsDep,
) -> ModuleRead:
    """Возвращает один модуль провайдера по коду.

    Неизвестный код модуля даёт `404` с кодом `not_found`. Ключи и прокси
    возвращаются только масками. Требует авторизации администратора.
    """
    return await ModuleService(session, settings).get_module(module_id)


@router.patch(
    "/{module_id}",
    response_model=ModuleRead,
    summary="Обновление модуля",
    response_description="Сохранённый модуль; секреты маскированы.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def update_module(
    module_id: ModuleId,
    payload: ModuleUpdate,
    session: SessionDep,
    settings: SettingsDep,
) -> ModuleRead:
    """Частично обновляет модуль: включение и настройки по схеме манифеста.

    Поле `settings` принимает ключи настроек модуля: `api_key`, `base_url`, `model`
    и `proxy_url`. Секреты шифруются при сохранении и в ответе маскируются; `null`
    сбрасывает сохранённое значение. Неизвестные ключи и значения неверного типа
    отклоняются с `422`. Изменение пишется в журнал аудита. Требует авторизации
    администратора.
    """
    return await ModuleService(session, settings).update_module(module_id, payload, actor=Actor.UI)


@router.post(
    "/{module_id}/test",
    response_model=ModuleTestRead,
    summary="Проверка подключения модуля",
    response_description="Итог проверки подключения модуля.",
    responses={401: UNAUTHORIZED_RESPONSE, 404: NOT_FOUND_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def test_module(
    module_id: ModuleId,
    session: SessionDep,
    settings: SettingsDep,
) -> ModuleTestRead:
    """Проверяет подключение модуля к внешнему сервису.

    Проверка идёт существующим методом `check_connection` и работает даже для
    выключенного модуля. Ответ всегда `200`, а причина неуспеха приходит в поле
    `status` и `message`. Результат сохраняется как последняя проверка модуля и
    пишется в журнал аудита. Требует авторизации администратора.
    """
    return await ModuleService(session, settings).test_module(module_id, actor=Actor.UI)
