"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from research_panel import __version__
from research_panel.api.errors import register_exception_handlers
from research_panel.api.router import api_router
from research_panel.core.config import Settings, get_settings
from research_panel.core.db import Database
from research_panel.core.logging import configure_logging
from research_panel.services.dispatch import build_dispatcher

API_DESCRIPTION = """\
REST API панели SEO-исследований: проекты, ключевые запросы, конкуренты, запуски анализа
и мониторинг позиций.

**Авторизация.** Все эндпоинты, кроме `GET /api/health` и `POST /api/auth/login`, требуют заголовок
`Authorization: Bearer <access_token>`. Токен живёт 7 дней, выдаётся методом `POST /api/auth/login`
и принадлежит единственному администратору инсталляции; без токена или с чужим токеном возвращается
`401` с кодом `unauthorized`.

**Формат ошибок.** Любой неуспешный ответ имеет вид
`{"error": {"code": "not_found", "message": "Проект не найден", "details": null}}`.
При `422` в `details` приходит список отклонённых полей: `{"field": "body.queries", "message": "..."}`.

**Секреты.** Ключи внешних сервисов и прокси хранятся в зашифрованном виде и не возвращаются
в открытом виде. В ответах вместо них приходит маскированное значение (`api_key_masked`,
`proxy_url_masked`), а в запросах на обновление ключ передаётся только при замене.

**Длительные операции.** Запуск исследования, повторный запуск, пересборка рекомендации и ручной
мониторинг возвращают `202 Accepted` с карточкой поставленного в очередь запуска; результат
забирается опросом `GET /api/runs/{run_id}`.
"""

OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "health",
        "description": "Проверка доступности сервиса без авторизации.",
    },
    {
        "name": "auth",
        "description": "Вход администратора и сведения о текущей сессии.",
    },
    {
        "name": "projects",
        "description": "Проекты рабочего пространства, их ключевые запросы и конкуренты.",
    },
    {
        "name": "research",
        "description": "Запуск исследования и история запусков проекта.",
    },
    {
        "name": "runs",
        "description": "Детали запуска, повторный запуск и пересборка рекомендации.",
    },
    {
        "name": "monitoring",
        "description": "Состояние мониторинга, ручные запуски, ряды позиций и диффы снимков.",
    },
    {
        "name": "briefs",
        "description": "Детальные контент-брифы по кластерам анализа запуска.",
    },
    {
        "name": "settings",
        "description": "Настройки внешних сервисов и приложения; секреты маскируются.",
    },
    {
        "name": "modules",
        "description": "Подключаемые модули провайдеров: манифесты, состояние, настройки и проверка.",
    },
    {
        "name": "spend",
        "description": "Расходы внешних провайдеров и лимиты.",
    },
    {
        "name": "meta",
        "description": "Справочники регионов и параметров поиска.",
    },
    {
        "name": "semrush",
        "description": "SemRush v4 инсайты: метрики ключей, обзор домена, бэклинки и SERP.",
    },
]


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    """Build the FastAPI application with its routers and infrastructure."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    database = database or Database.create(resolved_settings.database_url)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        yield
        await database.dispose()

    application = FastAPI(
        title="research-panel API",
        version=__version__,
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.db = database
    application.state.dispatcher = build_dispatcher(resolved_settings)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(application)
    application.include_router(api_router, prefix="/api")
    return application
