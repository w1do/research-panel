# Архитектура research-panel

SEO-панель: REST API (FastAPI), фоновые задачи (Celery), MCP-сервер на streamable HTTP и SPA (React/Vite). Данные — PostgreSQL, кэш ответов провайдеров, cooldown и брокер задач — Redis.

## Сервисы

| Сервис | Код / образ | Назначение |
|---|---|---|
| `postgres` | `postgres:17-alpine`, порт 5433 на хосте | Основная БД: проекты, запросы, конкуренты, прогоны, снимки, настройки, аудит. |
| `redis` | `redis:7-alpine`, порт 6380 на хосте | Брокер Celery, кэш ответов провайдеров, cooldown провайдеров. |
| `migrations` | backend-образ, `alembic upgrade head` | Применяет миграции и завершается; от него зависят `backend`, `worker`, `beat`, `mcp-server`. |
| `backend` | `backend/Dockerfile`, `research_panel.main:app`, порт 8090 | FastAPI `/api`, авторизация администратора, запуск задач через диспетчер. |
| `worker` | backend-образ, Celery worker | Прогоны, рекомендации, брифы, автопоиск конкурентов (при `TASK_MODE=celery`). |
| `beat` | backend-образ, Celery beat | Расписание: мониторинг, очистка зависших прогонов, удаление старых снимков. |
| `mcp-server` | `mcp-server/Dockerfile`, `research-panel-mcp`, порт 8091 | MCP-транспорт `/mcp`, `GET /health`, доступ к тем же сервисам и БД. |
| `frontend` | `frontend/Dockerfile`, nginx, порт 8080 | SPA; `/api` проксируется на `BACKEND_UPSTREAM`. |

Локальный запуск — `docker-compose.yml`, деплой — `infra/dokploy/docker-compose.yml` (подробно: [docs/deploy-dokploy.md](docs/deploy-dokploy.md)). Схема сборки и проверок — `.github/workflows/ci.yml`: backend (`ruff`, `mypy`, `pytest`), mcp-server, frontend (`lint`, `typecheck`, `test`, `build`), сборка образов и валидация compose.

## Слои бэкенда

Пакет `backend/research_panel/`:

- `api/` — FastAPI-роутеры и HTTP-контракты; исключения переводятся в JSON-ошибки (`api/errors.py`); SemRush-инсайты — `api/semrush.py`.
- `schemas/` — Pydantic-схемы запросов и ответов, включая `schemas/modules.py` и `schemas/semrush.py`.
- `modules/` — реестр модулей провайдеров: `manifest.py` (манифесты, capabilities, схемы настроек), `service.py` (`ModuleService`: чтение, обновление, проверка).
- `services/` — бизнес-логика: ресерч, рекомендации, брифы, настройки, автопоиск, анализ, расходы, мониторинг; `semrush_insights.py` — возможности SemRush v4 (метрики ключей, обзор домена, бэклинки, SERP-фичи, gap, страницы, ключи URL, изменения позиций); `factory.py` собирает `Services` для API и MCP.
- `providers/` — адаптеры SerpAPI, Keys.so, SemRush (`semrush.py` — фасад v3/v4, `semrush_v4.py` — JSON-клиент API v4), LLM и страниц, HTTP-транспорт, кэш, cooldown, `registry.py` (сборка `ProviderSet` по манифестам и capability-маршруты).
- `repositories/` и `models/` — SQLAlchemy-модели и доступ к данным; данные SemRush v4 — `models/semrush.py`, `repositories/semrush.py`.
- `tasks/` — Celery-приложение и задачи (`research.py`, `maintenance.py`).
- `core/` — настройки окружения (`config.py`), БД, шифрование, логирование, исключения.

MCP-сервер (`mcp-server/research_panel_mcp/`) — отдельный пакет, который использует `research_panel.services` и модели напрямую; инструменты лежат в `tools/`, транспорт и авторизация — в `server.py`, `auth.py`, `runtime.py`, `db.py`.

Фронтенд (`frontend/src/`) — `pages/` (маршруты), `components/` (layout, research, competitors, modules, settings, monitoring, projects, common, ui), `api/` (клиент и хуки React Query, включая `use-semrush.ts`), `lib/` (маршруты, константы, форматирование, `semrush.ts`). SemRush v4 в UI: панель обзора домена и бэклинков у конкурентов, метрики/разрывы/кластеры/SERP-фичи/быстрые победы/ключи URL в анализе, контекст и `target_url` в брифе, блок изменений позиций в мониторинге, ставки v4 в карточке расходов.

## Потоки данных

### Прогон ресерча

1. `POST /api/projects/{project_id}/research` или MCP `start_research` / `research_keyword` → `ResearchService.start_research` проверяет проект, наличие хотя бы одного включённого и настроенного источника (`serpapi`, `keysso`, `semrush`), создаёт прогон `pending` и отправляет задачу `research_panel.execute_run`.
2. Диспетчер (`services/dispatch.py`): при `TASK_MODE=celery` — Celery-задача, при `inline` — asyncio-задача в процессе.
3. `ResearchService.execute_run` собирает `ProviderSet` через `ConfiguredProviderFactory` (`providers/registry.py`): адаптеры создаются только для включённых и настроенных модулей из `service_settings`; значения по умолчанию берутся из манифестов (`services/service_config.py`).
4. Стадии идут последовательно (`services/research.py`): `_stage_demand` (capabilities `demand`), `_stage_serp` (`serp`), сборка доменов, `_stage_competitors` (`competitors`), затем финальная стадия — сохранение снимка, анализ (`keyword_analysis`), рекомендация (`llm`). Внутри стадии запросы к провайдеру идут параллельно.
5. Провайдеры выбираются по capability из манифестов в порядке `priority`. Выключенные модули не создают адаптеров, не вызываются и получают статус `disabled`; отказ включённого источника не валит прогон: статус прогона становится `partial`, потерянные метрики собираются в `degradation` (`services/degradation.py`).
6. Снимок (`snapshots`) хранит `source_statuses`, данные и `degradation`; анализ строится детерминированно по снимку, рекомендация и брифы — через LLM-модуль capability `llm`.

### Автопоиск конкурентов и авто-ключи

1. `POST /api/projects/{project_id}/competitors/discover` или MCP `discover_competitors` → `CompetitorDiscoveryService.start`: проверка режима, защита от параллельного запуска (`409 discovery_in_progress`), запись `competitor_discoveries` в статусе `pending`, задача `research_panel.discover_competitors`.
2. `CompetitorDiscoveryService._execute` (`services/competitor_discovery_service.py`):
   - `mode=combined` — сигналы `serpapi`, `keysso`, `semrush` (`domain_organic_organic`) и запросный сигнал `semrush_query` (`phrase_organic`); выключенные модули получают статус `disabled`.
   - `mode=semrush` — только SemRush: `phrase_organic` по запросу (`query`, иначе главный запрос проекта) и `domain_organic_organic`, если задан `site_url`; при выключенном или ненастроенном SemRush — `422 module_not_available`.
3. Кандидаты собираются и скорируются `services/competitor_discovery.py` (`build_candidates`, `score_candidate`), исключаются свой домен, чёрный список, порталы и отклонённые ранее. Сильные кандидаты автоматически добавляются в реестр (не более 30 валидных, `source=auto`), остальные сохраняются предложениями.
4. После первого скоринга стадия backlinks (`_collect_candidate_authority`): до 10 кандидатов с лучшим `score` получают `backlinks/v1/overview` (45 units за домен, свежая строка БД бесплатна), `authority` входит в `score_candidate` с весом 0.10 и перераспределяется между доступными сигналами; статус — `source_statuses["semrush_backlinks"]`, ошибка не отменяет поиск.
5. При `include_keywords=true` после конкурентов выполняется стадия `keywords`: маршрут capability `keywords` (SemRush `domain_organic`, фолбэк — Keys.so `organic_keywords`), нормализация и дедупликация ключей без учёта регистра, лимит 200 запросов на проект; запись идёт через `QueryService.add_queries`. Ошибка стадии ключей не откатывает конкурентов и даёт `partial`.
6. Результат: `mode`, `source_statuses` (`serpapi`, `keysso`, `semrush`, `semrush_query`, `semrush_backlinks`, `keywords`), `stats` (включая `stats.keywords`), кандидаты, `calibration`.

### Модули и настройки

`ServiceConfigService` читает `service_settings` и применяет дефолты из манифестов. `ModuleService` отдаёт модули с состоянием (`ok`, `paused`, `unconfigured`, `error`), маскированными секретами, `last_check` и `cooldown_until`; `PATCH /api/modules/{id}` и MCP `update_module` пишут настройки через `SettingsService` (шифрование `SecretCipher`, аудит `settings.service.update`), `POST /api/modules/{id}/test` и `test_module` — через `SettingsService.test_service` (`settings.service.test`). Для SemRush в манифесте `api_key` (v3), `api_key_v4` (v4) и `api_version` (`auto`/`v4`/`v3`); `configured` считается по выбранной версии, capability `insights` доступна только с ключом v4. Старые `/api/settings/services/*` и MCP-инструменты настроек сервисов работают через те же `SettingsService` и `ServiceConfigService`. Подробно: [docs/modules.md](docs/modules.md).

### SemRush v4-инсайты

1. `POST /api/projects/{project_id}/semrush/keyword-metrics`, `GET /api/projects/{project_id}/semrush/domains/{domain}/overview`, `.../backlinks`, `.../pages`, `GET .../semrush/serp`, `.../gap`, `.../url-keywords`, `.../changes` или MCP-инструменты `tools/semrush.py` → `SemRushInsightsService` (`services/semrush_insights.py`).
2. Сервис проверяет проект, активность модуля `semrush` с capability `insights` и наличием ключа v4 (`422 module_not_available` без сетевых вызовов), активный cooldown (`502 provider_error`, `code=cooldown`), затем читает свежие сохранённые строки (`semrush_insights`, `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`) по `fetched_at` и TTL `provider_cache_ttl_seconds`. Свежий ответ отдаётся без вызова провайдера (`source="stored"`).
3. При промахе создаётся провайдер через `ConfiguredProviderFactory` (capability `insights`, `SemRushV4Client`), параметры региона/устройства — `resolve_region(...).semrush_database` и `project.device.value`. Транспорт `providers/http.py` считает операции `v4_*` и списывает units по ставкам `DEFAULT_PROVIDER_SPEND_RATES`/`provider_spend_rates`, проверяет лимит по `projected`, кэширует успешные JSON-ответы по пути и публичным параметрам. Ошибки `auth`/`quota`/`spend_limit` ставят общий cooldown `semrush`; `rate_limit`/`unavailable` паузу не включают.
4. Успешный ответ сохраняется в соответствующую таблицу (upsert по уникальному ключу) и возвращается с `fetched_at`, `source`, `warnings`, `total`; `dry_run` в метриках ключей и gap не вызывает провайдера, `refresh=true` обходит строки БД (Redis-кэш транспорта с TTL при этом остаётся).
5. Сохранённые данные читает анализ: `RunService.get_analysis` передаёт `keyword_metrics` и `semrush`-инсайты в `build_analysis` (`services/keyword_analysis/semrush.py`) — обогащение/слияние gap, `target_pages` и каннибализация кластеров, `quick_wins` 8–20, агрегат SERP-фич. Бриф и рекомендация получают контекст конкурентов (`attach_competitor_context`), SERP-фичи/метрики/страницы/ключи URL (`target_url`) из БД; сетевых вызовов SemRush при этом нет. Автопоиск конкурентов использует `get_domain_backlinks` для стадии `semrush_backlinks`.

## База данных и миграции

Alembic-миграции: `backend/alembic/versions/0001`–`0010`. Таблицы: проекты, запросы, конкуренты, прогоны, снимки, метрики, рекомендации, контент-брифы, настройки сервисов и приложения, журнал аудита, запуски и кандидаты автопоиска, расходы провайдеров, данные SemRush v4 (`keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights`).

- `0008_provider_spend` — учёт расходов провайдеров.
- `0009_provider_modules` — колонка `competitor_discoveries.mode` (по умолчанию `combined`); таблица `service_settings` не менялась, существующие настройки читаются без изменений.
- `0010_semrush_v4` — таблицы `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights` с уникальными ключами, индексами и каскадным удалением по проекту; downgrade удаляет только эти таблицы.
- `backend/alembic/versions/` — единственный источник схемы; в compose миграции применяет сервис `migrations`.

## Переменные окружения

Читаются `backend/research_panel/core/config.py` (`Settings`) и `mcp-server/research_panel_mcp/config.py`; шаблон — `.env.example`, полный разбор — [docs/operations.md](docs/operations.md#переменные-окружения).

| Переменная | Где и по умолчанию | Назначение |
|---|---|---|
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SECRET_KEY`, `MCP_TOKEN` | `core/config.py`, обязательны | Администратор, ключ шифрования секретов, Bearer-токен MCP (пароль ≥ 8, токен ≥ 16, ключ ≥ 32 символов). |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | compose, обязательны | PostgreSQL; из них собирается `DATABASE_URL` (пароль URL-safe). |
| `DATABASE_URL` | `core/config.py`, `postgresql+asyncpg://postgres:postgres@postgres:5432/research_panel`; compose собирает из `POSTGRES_*` | Подключение к БД. |
| `REDIS_URL` | `core/config.py`, `redis://redis:6379/0` | Кэш, cooldown, брокер Celery. |
| `CORS_ORIGINS` | `core/config.py`, `http://localhost:5173,http://localhost:3000`; compose `http://localhost:5180` | Origin фронтенда через запятую. |
| `TZ` | `core/config.py`, `Europe/Moscow` | Часовой пояс расписания (валидный ZoneInfo). |
| `LOG_LEVEL` | `core/config.py`, `INFO` | Уровень логов. |
| `RESEARCH_MAX_DOMAINS` | `core/config.py`, `30` | Лимит доменов на прогон. |
| `KEYWORDS_PER_DOMAIN` | `core/config.py`, `100` | Лимит ключей на домен. |
| `RESEARCH_DEMAND_FULLSEARCH_LIMIT`, `RESEARCH_DEMAND_RELATED_LIMIT`, `RESEARCH_DEMAND_QUESTIONS_LIMIT`, `RESEARCH_DEMAND_HEAD_COUNT` | `core/config.py`, `300` / `150` / `50` / `2` | Лимиты спроса SemRush и число «голов» запроса. |
| `RESEARCH_DEMAND_SYNONYM_SEED_COUNT`, `RESEARCH_DEMAND_EXPANSION_FULLSEARCH_LIMIT`, `RESEARCH_TOPIC_SYNONYMS_EXTRA`, `RESEARCH_SERP_EXTRA_QUERIES` | `core/config.py`, `2` / `100` / `{}` / `3` | Синонимы-сиды, лимит расширения fullsearch, словарь синонимов темы, дополнительные запросы SerpAPI. |
| `PROVIDER_CACHE_TTL_SECONDS` | `core/config.py`, `21600` | TTL кэша ответов провайдеров. |
| `TASK_MODE` | `core/config.py`, `celery`; compose фиксирует `celery` | Режим выполнения задач: `celery` или `inline`. |
| `STALE_RUNNING_MINUTES`, `STALE_PENDING_MINUTES` | `core/config.py`, `30` / `60` | Пороги очистки зависших прогонов. |
| `CELERY_CONCURRENCY`, `CELERY_BEAT_LOG_LEVEL` | compose, `2` / `INFO` | Параметры worker и beat. |
| `MCP_HOST`, `MCP_PORT`, `MCP_ALLOWED_HOSTS` | `mcp-server/config.py`, `0.0.0.0` / `8091` / `localhost,127.0.0.1,mcp-server` | Транспорт MCP; в Dokploy `MCP_ALLOWED_HOSTS` обязателен. |

Полное описание с диапазонами значений — в [docs/operations.md](docs/operations.md#переменные-окружения).

Ключи SerpAPI, Keys.so, SemRush и LLM в окружении не хранятся: они задаются через API/UI/MCP и лежат в БД в зашифрованном виде.

## Деплой

Подробности — [docs/deploy-dokploy.md](docs/deploy-dokploy.md): Compose в `infra/dokploy/docker-compose.yml`, внутренняя сеть `internal`, наружу через Traefik публикуются только `frontend` (8080) и `mcp-server` (8091); переменные задаются в Environment Dokploy, проверка после выката — `/api/health`, `/health` MCP и смоук-запросы к API.
