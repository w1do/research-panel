"""FastMCP server on streamable HTTP with a public health probe.

The ASGI application is assembled from three parts: the MCP transport, the
bearer-token middleware in front of it and an unauthenticated ``/health`` route.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.transport_security import TransportSecuritySettings
from research_panel.services.dispatch import build_dispatcher
from research_panel.services.dispatch_protocol import RunDispatcher
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from research_panel_mcp.auth import BearerAuthMiddleware
from research_panel_mcp.calls import LoggedFastMCP
from research_panel_mcp.config import McpConfig
from research_panel_mcp.db import DatabaseProvider
from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools import register_modules

SERVER_NAME = "research-panel"
MCP_PATH = "/mcp"
HEALTH_PATH = "/health"

INSTRUCTIONS = """\
MCP-сервер SEO-панели research-panel: проекты, ресерч, прогоны и рекомендации.

Сценарий работы:
0. Перед поиском проверь настройки сервисов: list_service_settings и
   test_service_connection показывают, готовы ли SerpAPI, Keys.so, SemRush и LLM;
   list_llm_models — доступные модели LLM. Ключи, прокси и base_url write-only:
   в ответах и логах только маски.
   list_modules, get_module, update_module и test_module управляют модулями
   провайдеров: enabled, настройки по схеме, проверка подключения.
1. list_projects — найди нужный проект; если его нет, вызови create_project(name, queries).
   queries — ключевые фразы проекта, первая из них становится главной; site_url —
   адрес своего сайта для позиций и мониторинга.
2. add_queries — дополни семантику, prune_irrelevant_queries — найди нерелевантные
   главному/указанному запросу ключи (по умолчанию dry_run=true, удаление только
   с dry_run=false и confirm=true), add_competitors — добавь до 30 ссылок
   конкурентов. Ресерч не блокируется числом конкурентов: домены берутся из топ-10
   выдачи и реестра, а меньше 10 валидных даёт competitors_ready=false и
   предупреждение в warnings. Больше 30 — add_competitors вернёт limit_exceeded.
3. start_research(project_id) — запусти прогон по главному или указанному запросу.
   Быстрый путь «запрос → отчёт»: research_keyword(project_id, query).
4. wait_run(run_id) — дождись статуса success, partial или error (timeout до 900 секунд).
5. get_research_report(run_id) — компактный отчёт для сборки страницы: выдача,
   конкуренты с ключами и мета-тегами, объединение ключей, упущенные ключи, related,
   наш сайт и рекомендация LLM. Полные данные — get_run с нужными sections.
6. get_recommendation(run_id) — последняя готовая LLM-рекомендация;
   regenerate_recommendation(run_id) — поставить повторную генерацию в очередь.
7. retry_run(run_id) — повторить прогон, list_regions — каталог регионов проекта.
8. Мониторинг: get_monitoring — состояние по запросам, set_monitoring — включить или
   выключить ежедневные прогоны, run_monitoring — запустить вручную сейчас,
   get_monitoring_series — динамика позиций и видимости по дням,
   get_monitoring_diff — что изменилось с прошлого прогона.
9. Конкуренты: discover_competitors запускает автопоиск по выдаче, Keys.so и
   SemRush (mode=combined) или только по SemRush по ВЧ-запросу (mode=semrush,
   query); include_keywords=true собирает ключи конкурентов в запросы проекта
   до лимита 200. При ошибке discovery_in_progress поиск уже идёт — возьми
   discovery_id из details. get_competitor_discovery отдаёт запуск с
   кандидатами, source_statuses и stats.keywords; accept_competitor_candidates
   добавляет выбранных в реестр, reject_competitor_candidates отклоняет.
   У добавленных конкурентов есть source, score, best_url и discovered_at.

Правила:
- Все изменения выполняются от имени actor=mcp и triggered_by=mcp, попадают в audit_log.
- delete_project необратим: без confirm=true инструмент вернёт ошибку и ничего не удалит.
- Если по запросу уже идёт прогон, start_research вернёт run_in_progress с run_id;
  research_keyword в этом случае просто ждёт текущий прогон.
- Ошибки домена приходят как isError; текст начинается с кода, затем идёт сообщение
  и details, если они есть: not_found, validation_failed, limit_exceeded,
  run_in_progress, discovery_in_progress, snapshot_not_found, sources_not_configured,
  module_not_available, llm_not_configured, provider_error, confirmation_required.
  internal — непредвиденная ошибка сервера
  с call_id для поддержки. Неверный или отсутствующий токен отсекается до вызова
  инструментов: HTTP 401 с кодом unauthorized.\
"""


def _transport_security(config: McpConfig) -> TransportSecuritySettings:
    """Build Host header validation settings for the streamable HTTP transport."""
    if not config.dns_rebinding_protection:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    allowed_hosts = [pattern for host in config.allowed_hosts for pattern in (host, f"{host}:*")]
    return TransportSecuritySettings(allowed_hosts=allowed_hosts)


def create_app(config: McpConfig, *, dispatcher: RunDispatcher | None = None) -> Starlette:
    """Build the ASGI application with lifespan, health probe and auth."""
    database = DatabaseProvider(config.database_url)
    runtime = ToolRuntime(
        database=database,
        settings=config.settings,
        dispatcher=dispatcher or build_dispatcher(config.settings),
    )
    mcp = LoggedFastMCP(
        name=SERVER_NAME,
        instructions=INSTRUCTIONS,
        stateless_http=True,
        streamable_http_path=MCP_PATH,
        transport_security=_transport_security(config),
    )
    register_modules(mcp, runtime)
    transport_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(application: Starlette) -> AsyncIterator[None]:
        await database.start()
        try:
            async with transport_app.router.lifespan_context(transport_app):
                yield
        finally:
            await database.stop()

    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return Starlette(
        routes=[Route(HEALTH_PATH, health, methods=["GET"]), Mount("/", app=transport_app)],
        middleware=[Middleware(BearerAuthMiddleware, token=config.token, public_paths={HEALTH_PATH})],
        lifespan=lifespan,
    )
