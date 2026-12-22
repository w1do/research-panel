# Карта проекта

Где что лежит: фича → модуль → файлы, точки входа, REST и MCP. Подробности поведения — в `docs/`.

## Бэкенд

Префикс REST — `/api`; все эндпоинты, кроме `GET /api/health` и `POST /api/auth/login`, требуют Bearer-токен администратора. MCP-инструменты регистрируются в `mcp-server/research_panel_mcp/tools/__init__.py`.

| Фича | Код | REST | MCP | Документ |
|---|---|---|---|---|
| Авторизация, здоровье | `backend/research_panel/api/auth.py`, `backend/research_panel/api/health.py`, `backend/research_panel/core/security.py` | `POST /api/auth/login`, `GET /api/auth/me`, `GET /api/health` | — | [mcp.md](docs/mcp.md) |
| Проекты | `backend/research_panel/api/projects.py`, `backend/research_panel/services/project.py`, `backend/research_panel/schemas/project.py` | `GET/POST /api/projects`, `GET/PATCH/DELETE /api/projects/{project_id}` | `list_projects`, `get_project`, `create_project`, `update_project`, `delete_project` | [mcp.md](docs/mcp.md) |
| Ключевые запросы | `backend/research_panel/api/projects.py`, `backend/research_panel/services/query.py` | `GET/POST /api/projects/{project_id}/queries`, `PATCH/DELETE /api/projects/{project_id}/queries/{query_id}` | `list_queries`, `add_queries`, `update_query`, `delete_query` | [mcp.md](docs/mcp.md) |
| Конкуренты | `backend/research_panel/api/projects.py`, `backend/research_panel/services/competitor.py` | `GET/POST /api/projects/{project_id}/competitors`, `DELETE /api/projects/{project_id}/competitors/{competitor_id}` | `list_competitors`, `add_competitors`, `delete_competitor` | [mcp.md](docs/mcp.md) |
| Автопоиск конкурентов и авто-ключи | `backend/research_panel/api/projects.py`, `backend/research_panel/services/competitor_discovery_service.py`, `backend/research_panel/services/competitor_discovery.py`, `backend/research_panel/services/competitor_calibration.py`, `backend/research_panel/schemas/competitor_discovery.py`, `backend/research_panel/models/competitor_discovery.py` | `POST /api/projects/{project_id}/competitors/discover`, `GET /api/projects/{project_id}/competitors/discoveries/latest`, `GET /api/projects/{project_id}/competitors/discoveries/{discovery_id}`, `POST .../competitors/candidates/accept`, `POST .../competitors/candidates/reject`, `POST /api/projects/{project_id}/competitor-discovery/recalibrate` | `discover_competitors`, `get_competitor_discovery`, `accept_competitor_candidates`, `reject_competitor_candidates`, `recalibrate_competitor_discovery` | [providers.md](docs/providers.md), [operations.md](docs/operations.md), [mcp.md](docs/mcp.md) |
| Ресерч и прогоны | `backend/research_panel/api/research.py`, `backend/research_panel/api/runs.py`, `backend/research_panel/services/research.py`, `backend/research_panel/services/run.py`, `backend/research_panel/services/run_views.py`, `backend/research_panel/services/dispatch.py`, `backend/research_panel/tasks/research.py` | `POST /api/projects/{project_id}/research`, `GET /api/projects/{project_id}/runs`, `GET /api/runs/{run_id}`, `POST /api/runs/{run_id}/retry` | `start_research`, `research_keyword`, `list_runs`, `get_run`, `wait_run`, `retry_run` | [providers.md](docs/providers.md), [mcp.md](docs/mcp.md) |
| Отчёт прогона | `backend/research_panel/services/run_views.py`, `backend/research_panel/schemas/run.py` | через `GET /api/runs/{run_id}` | `get_research_report` | [mcp.md](docs/mcp.md) |
| Анализ ключей | `backend/research_panel/api/runs.py`, `backend/research_panel/services/analysis.py`, `backend/research_panel/services/keyword_analysis/` (включая `semrush.py`), `backend/research_panel/schemas/analysis.py` | `GET /api/runs/{run_id}/analysis` | `get_run_analysis`, `get_run_opportunities`, `list_keyword_gaps`, `list_keyword_clusters` | [analysis.md](docs/analysis.md) |
| LLM-рекомендации | `backend/research_panel/api/runs.py`, `backend/research_panel/services/recommendation.py`, `backend/research_panel/schemas/recommendation.py` | `POST /api/runs/{run_id}/recommendation` | `get_recommendation`, `regenerate_recommendation` | [providers.md](docs/providers.md) |
| Контент-брифы | `backend/research_panel/api/briefs.py`, `backend/research_panel/services/brief.py`, `backend/research_panel/schemas/brief.py` | `POST /api/runs/{run_id}/briefs` (в том числе `target_url`), `GET /api/runs/{run_id}/briefs`, `GET /api/briefs/{brief_id}` | `generate_content_brief`, `list_content_briefs`, `get_content_brief` | [mcp.md](docs/mcp.md), [analysis.md](docs/analysis.md) |
| Мониторинг | `backend/research_panel/api/monitoring.py`, `backend/research_panel/services/monitoring.py`, `backend/research_panel/services/diff.py`, `backend/research_panel/tasks/maintenance.py` | `GET /api/projects/{project_id}/monitoring`, `POST .../monitoring/run`, `GET .../monitoring/series`, `GET .../monitoring/diff/{run_id}` | `get_monitoring`, `set_monitoring`, `run_monitoring`, `get_monitoring_series`, `get_monitoring_diff` | [mcp.md](docs/mcp.md), [operations.md](docs/operations.md) |
| Модули провайдеров | `backend/research_panel/api/modules.py`, `backend/research_panel/modules/manifest.py`, `backend/research_panel/modules/service.py`, `backend/research_panel/schemas/modules.py` | `GET /api/modules`, `GET /api/modules/{module_id}`, `PATCH /api/modules/{module_id}` (в том числе `api_key_v4`, `api_version`), `POST /api/modules/{module_id}/test` | `list_modules`, `get_module`, `update_module`, `test_module` | [modules.md](docs/modules.md) |
| Сервисы и настройки приложения (совместимость) | `backend/research_panel/api/settings.py`, `backend/research_panel/services/settings.py`, `backend/research_panel/services/service_config.py`, `backend/research_panel/schemas/settings.py` | `GET /api/settings/services`, `GET /api/settings/services/llm/models`, `GET/PATCH /api/settings/services/{service}`, `POST /api/settings/services/{service}/test`, `GET/PATCH /api/settings/app` | `list_service_settings`, `get_service_settings`, `update_service_settings` (в том числе `api_key_v4`, `api_version`), `test_service_connection`, `list_llm_models`, `get_app_settings`, `update_app_settings` | [modules.md](docs/modules.md), [operations.md](docs/operations.md) |
| Расходы провайдеров | `backend/research_panel/api/spend.py`, `backend/research_panel/services/spend.py`, `backend/research_panel/models/provider_spend.py`, `backend/research_panel/providers/http.py` | `GET /api/spend` | `get_spend_summary` | [operations.md](docs/operations.md) |
| Регионы | `backend/research_panel/api/meta.py`, `backend/research_panel/services/regions.py` | `GET /api/meta/regions` | `list_regions` | [mcp.md](docs/mcp.md) |
| Провайдеры и транспорт | `backend/research_panel/providers/registry.py`, `backend/research_panel/providers/serpapi.py`, `backend/research_panel/providers/keysso.py`, `backend/research_panel/providers/semrush.py`, `backend/research_panel/providers/semrush_v4.py`, `backend/research_panel/providers/llm.py`, `backend/research_panel/providers/http.py`, `backend/research_panel/providers/cache.py`, `backend/research_panel/providers/breaker.py`, `backend/research_panel/providers/page_meta.py` | — | — | [providers.md](docs/providers.md), [modules.md](docs/modules.md) |
| Данные SemRush v4 | `backend/research_panel/providers/semrush_v4.py`, `backend/research_panel/providers/semrush.py`, `backend/research_panel/services/semrush_insights.py`, `backend/research_panel/models/semrush.py`, `backend/research_panel/repositories/semrush.py`, `backend/research_panel/schemas/semrush.py`, `backend/research_panel/api/semrush.py`, `backend/research_panel/services/keyword_analysis/semrush.py`, `backend/alembic/versions/0010_semrush_v4.py` | `POST /api/projects/{project_id}/semrush/keyword-metrics`, `GET /api/projects/{project_id}/semrush/domains/{domain}/overview`, `GET .../domains/{domain}/backlinks`, `GET .../domains/{domain}/pages`, `GET /api/projects/{project_id}/semrush/serp`, `GET .../semrush/gap`, `GET .../semrush/url-keywords`, `GET .../semrush/changes` | `get_keyword_metrics`, `get_domain_overview`, `get_domain_backlinks`, `get_serp_features`, `get_keyword_gap`, `get_domain_pages`, `get_url_keywords`, `get_position_changes` (`mcp-server/research_panel_mcp/tools/semrush.py`) | [providers.md](docs/providers.md), [mcp.md](docs/mcp.md), [analysis.md](docs/analysis.md), [operations.md](docs/operations.md) |
| Деградация и ошибки | `backend/research_panel/services/degradation.py`, `backend/research_panel/core/exceptions.py`, `backend/research_panel/api/errors.py` | поля `degradation` в снимке/прогоне | коды ошибок | [providers.md](docs/providers.md), [mcp.md](docs/mcp.md) |

## Фронтенд

Маршруты — `frontend/src/lib/routes.ts` и `frontend/src/app.tsx`.

| Страница | Файл | Основные компоненты |
|---|---|---|
| Workspace `/` | `frontend/src/pages/workspace.tsx` | `frontend/src/components/projects/`, `frontend/src/components/common/` |
| Конкуренты `/competitors` | `frontend/src/pages/competitors.tsx` | `frontend/src/components/competitors/competitors-table.tsx`, `frontend/src/components/competitors/add-competitors-card.tsx`, `frontend/src/components/competitors/competitor-discovery.tsx`, `frontend/src/components/competitors/competitor-semrush-panel.tsx` |
| Ресерч `/research` | `frontend/src/pages/research.tsx` | `frontend/src/components/research/` (включая `semrush-insights.tsx`) |
| Мониторинг `/monitoring` | `frontend/src/pages/monitoring.tsx` | `frontend/src/components/monitoring/` (включая `semrush-changes.tsx`) |
| Модули `/modules` | `frontend/src/pages/modules.tsx` | `frontend/src/components/modules/module-card.tsx`, `frontend/src/components/modules/module-settings-form.tsx`, `frontend/src/components/modules/active-roles.tsx` |
| Настройки `/settings` | `frontend/src/pages/settings.tsx` | `frontend/src/components/settings/retention-card.tsx`, `frontend/src/components/settings/competitor-discovery-settings.tsx`, `frontend/src/components/settings/provider-spend-card.tsx` |
| Вход `/login`, 404 | `frontend/src/pages/login.tsx`, `frontend/src/pages/not-found.tsx` | `frontend/src/providers/auth-provider.tsx` |
| Каркас | `frontend/src/components/layout/app-shell.tsx` | `frontend/src/components/layout/sidebar.tsx` (рейл 57 px и нижняя панель), `frontend/src/components/layout/topbar.tsx`, `frontend/src/components/layout/project-switcher.tsx` |
| API-клиент | `frontend/src/api/client.ts`, `frontend/src/api/hooks/` | `frontend/src/api/hooks/use-projects.ts`, `frontend/src/api/hooks/use-research.ts`, `frontend/src/api/hooks/use-competitors.ts`, `frontend/src/api/hooks/use-modules.ts`, `frontend/src/api/hooks/use-settings.ts`, `frontend/src/api/hooks/use-monitoring.ts`, `frontend/src/api/hooks/use-briefs.ts`, `frontend/src/api/hooks/use-spend.ts`, `frontend/src/api/hooks/use-semrush.ts` |

Старые адреса `/settings?tab=serpapi|keysso|semrush|llm` перенаправляются на `/modules?tab=...` (`frontend/src/pages/settings.tsx`).

## Документация и спецификации

| Файл | Содержание |
|---|---|
| [README.md](README.md) | Стек, быстрый старт, MCP, тесты, ссылки на docs |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Сервисы, слои, потоки данных, БД, окружение, деплой |
| [STRUCTURE.md](STRUCTURE.md) | Дерево каталогов |
| [MAP.md](MAP.md) | Эта карта |
| [docs/modules.md](docs/modules.md) | Реестр модулей, manifest, capabilities, состояния, API/MCP, добавление модуля |
| [docs/providers.md](docs/providers.md) | Провайдеры, проверка соединения, стадии ресерча, SemRush, деградация, кэш, расходы |
| [docs/mcp.md](docs/mcp.md) | Транспорт, конфигурация, ошибки, MCP-инструменты |
| [docs/operations.md](docs/operations.md) | Эксплуатация: переменные, ретраи, ошибки, автопоиск, расходы, расписание, секреты, аудит |
| [docs/analysis.md](docs/analysis.md) | Детерминированный анализ ключей, разрывы, кластеры, свободный спрос |
| [docs/deploy-dokploy.md](docs/deploy-dokploy.md) | Деплой в Dokploy |
| [docs/roadmap.md](docs/roadmap.md) | Статус реализованного и запланированного |
| [docs/reference/keysso-openapi.json](docs/reference/keysso-openapi.json) | OpenAPI-справочник Keys.so |
| [openspec/changes/provider-modules-99/](openspec/changes/provider-modules-99/) | Спецификация и задачи изменения #99 |
| [openspec/changes/semrush-v4-capabilities-100/](openspec/changes/semrush-v4-capabilities-100/) | Спецификация и задачи изменения #100 (SemRush API v4 и девять возможностей) |
| [openspec/changes/](openspec/changes/) | Остальные спецификации изменений |
