# MCP-сервер research-panel

MCP-сервер даёт внешним агентам (Claude Code, Cursor и другим MCP-клиентам) полный доступ к SEO-панели: проекты, ключевые запросы, конкуренты, ресерч, отчёты, LLM-рекомендации, мониторинг и настройки сервисов.

Исходники: `mcp-server/research_panel_mcp/`.

## Транспорт и эндпоинты

| Что | Значение | Источник |
|---|---|---|
| Протокол | MCP, streamable HTTP, `stateless_http=True` | `server.py` |
| Имя сервера | `research-panel` | `server.py`, `SERVER_NAME` |
| MCP-путь | `/mcp` | `server.py`, `MCP_PATH` |
| Health | `GET /health` → `{"status": "ok"}`, без токена | `server.py`, `HEALTH_PATH` |
| Порт по умолчанию | `8091` | `config.py`, `DEFAULT_PORT` |
| Хост прослушивания | `0.0.0.0` | `config.py`, `DEFAULT_HOST` |

Все пути, кроме `/health`, закрыты `BearerAuthMiddleware` (`auth.py`).

## Конфигурация

Переменные окружения (читаются `McpConfig.from_env()` в `config.py`):

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `MCP_TOKEN` | — (обязательна, минимум 16 символов) | Bearer-токен клиента. Берётся из `settings.mcp_token`. |
| `MCP_HOST` | `0.0.0.0` | Адрес прослушивания. |
| `MCP_PORT` | `8091` | Порт, допустимо `1..65535`, иначе `ValueError` (`MCP_PORT вне диапазона`). |
| `MCP_ALLOWED_HOSTS` | `localhost,127.0.0.1,mcp-server` | Разрешённые значения заголовка `Host` через запятую. Значение `*` отключает проверку (DNS rebinding protection). При включённой проверке для каждого хоста добавляется шаблон `host:*`. |

В `.env` задаются только `MCP_TOKEN` и параметры транспорта. Ключи сервисов (SerpAPI, Keys.so, SemRush, LLM) в `.env` не хранятся: они вводятся через инструменты или интерфейс и сохраняются в БД в зашифрованном виде (см. `.env.example`).

## Аутентификация

Клиент передаёт заголовок:

```
Authorization: Bearer <MCP_TOKEN>
```

Сравнение выполняется через `hmac.compare_digest`. При неверном или отсутствующем токене сервер отвечает `401` с заголовком `WWW-Authenticate: Bearer` и телом:

```json
{"error": {"code": "unauthorized", "message": "Неверный или отсутствующий токен MCP"}}
```

Схема `bearer` в заголовке принимается без учёта регистра (проверено тестом `test_auth.py`).

## Подключение клиента

Пример конфигурации MCP-клиента с HTTP-транспортом (локально, порт из `docker-compose.yml`):

```json
{
  "mcpServers": {
    "research-panel": {
      "url": "http://localhost:8091/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_TOKEN>"
      }
    }
  }
}
```

Проверка доступности без токена:

```bash
curl -s http://localhost:8091/health
# {"status":"ok"}
```

Проверка аутентификации:

```bash
curl -i -X POST http://localhost:8091/mcp \
  -H "Authorization: Bearer <MCP_TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}'
```

Без заголовка `Authorization` тот же запрос вернёт `401`.

## Запуск

Через Docker Compose (сервис `mcp-server`, образ собирается из `mcp-server/Dockerfile`):

```bash
cp .env.example .env          # заполнить MCP_TOKEN и остальные секреты
docker compose up -d --build mcp-server
curl -s http://localhost:8091/health
```

В Dokploy (`infra/dokploy/docker-compose.yml`) порт `8091` публикуется только внутри сети, `MCP_ALLOWED_HOSTS` обязателен и должен содержать домен MCP.

Локальный запуск без контейнера выполняется консольной командой `research-panel-mcp` (точка входа `main.py`). Она настраивает логирование вызовов (`configure_call_logging`) и запускает uvicorn на `MCP_HOST`:`MCP_PORT`. Требуется доступная PostgreSQL и `DATABASE_URL`.

## Логирование вызовов

Каждый вызов инструмента пишет одну строку лога (`calls.py`, `log_tool_call`) с полями: `tool`, `call_id`, `duration_ms`, `outcome`, `error_code`, а также значениями аргументов из белого списка `SAFE_VALUE_ARGUMENTS` (например `project_id`, `run_id`, `query_id`, `competitor_id`, `kind`, `limit`, `days`, `force_refresh`, `service`, `retention_days`).

- Строковые и списочные аргументы, не входящие в белый список, логируются только длиной: `<name>_len`.
- Секреты логируются только фактом наличия: `<name>_set`.
- Тексты запросов, списки URL и секреты в логах не появляются.
- Внутренняя ошибка возвращается клиенту как `Внутренняя ошибка, call_id=<id>`; `call_id` позволяет найти причину в логах.

## Ошибки

Ошибки домена приходят как `isError` в ответе инструмента. Текст начинается с кода, затем сообщение и (при наличии) `details` в JSON:

```
run_in_progress: По запросу уже идёт прогон | details: {"run_id": 42}
```

Коды из `INSTRUCTIONS` и `tools/common.py`:

| Код | Когда |
|---|---|
| `not_found` | Сущность не найдена (проект, запрос, конкурент, прогон). |
| `run_in_progress` | По запросу уже есть активный прогон; `run_id` в `details`. |
| `sources_not_configured` | Не настроен источник данных (SerpAPI, Keys.so, SemRush). |
| `llm_not_configured` | Не задан ключ LLM. |
| `snapshot_not_found` | У прогона нет снимка данных (для анализа и брифов). |
| `validation_failed` | Ошибка входных данных (в том числе конфликтующие флаги). |
| `limit_exceeded` | Превышен лимит (например, конкурентов больше 30, запросов больше 200). |
| `confirmation_required` | `delete_project` вызван без `confirm=true`. |
| `provider_error` | Сбой внешнего сервиса (например, `list_llm_models`). |
| `spend_limit_exceeded` | Исчерпан месячный лимит расходов провайдера или проекта (HTTP 429). Внешний вызов не выполняется. Подробности — `docs/operations.md`, раздел «Расходы провайдеров и лимиты». |
| `not_configured` | `test_service_connection` без ключа (статус `warning`, сетевого вызова нет). |

## Инструменты

Все инструменты регистрируются через `REGISTRARS` в `tools/__init__.py`: projects, queries, competitors, monitoring, research, runs, recommendations, reports, regions, settings.

Все изменяющие инструменты выполняются от имени `actor=mcp` и `triggered_by=mcp` и пишутся в `audit_log`.

### Проекты (`tools/projects.py`)

- `list_projects()` — список проектов с `competitors_count`, `competitors_ready`, `warnings`.
- `get_project(project_id)` — карточка проекта.
- `create_project(name, queries, description="", region=None, city=None, language="ru", serp_type="organic", search_engine="google", device="desktop", competitor_criteria=None, site_url=None, extra_features=None, main_query=None, monitoring_enabled=False)` — первый запрос становится главным, если `main_query` не задан. После создания вызови `add_competitors`.
- `update_project(project_id, ..., clear_fields=None)` — частичное обновление; `clear_fields` очищает перечисленные поля. Конфликт значения и очистки того же поля даёт `validation_failed`; обязательные поля очистить нельзя.
- `delete_project(project_id, confirm=False)` — необратимое удаление; без `confirm=true` возвращает `confirmation_required`.

Пример:

```text
create_project(name="Кофе Москва", queries=["купить кофе", "кофе в зернах"], region="moscow", site_url="https://example.ru")
```

### Ключевые запросы (`tools/queries.py`)

- `list_queries(project_id)` — запросы по порядку.
- `add_queries(project_id, queries)` — пакетное добавление; дубли без учёта регистра возвращаются в `duplicates`. Лимит — 200 запросов на проект.
- `update_query(project_id, query_id, text=None, is_main=None)` — переименование или назначение главным. Без полей — `validation_failed`.
- `delete_query(project_id, query_id)` — если удалён главный, главным становится следующий по порядку.

### Конкуренты (`tools/competitors.py`)

- `list_competitors(project_id)` — реестр; `is_valid=false` означает, что ссылку не удалось нормализовать (такой конкурент в ресерче не участвует).
- `add_competitors(project_id, urls)` — пакетное добавление; дубли — в `duplicates`, некорректные ссылки — в `invalid`. Лимит жёсткий сверху: больше 30 валидных конкурентов на проект — отказ `limit_exceeded` (`services/competitor.py`, `MAX_COMPETITORS`). Снизу блокировки нет: при менее 10 валидных `competitors_ready=false` и предупреждение в `warnings` (`services/project.py`, `services/rules.py`, `MIN_COMPETITORS`). Проект с 1–9 конкурентами сохраняется, но ресерч по конкурентам полного охвата не даст.
- `delete_competitor(project_id, competitor_id)` — удаление из реестра.

### Автопоиск конкурентов (`tools/discovery.py`)

Поиск выполняет фоновая задача Celery (`research_panel.discover_competitors`, `tasks/research.py`). Конкуренты с `source=manual` поиском не удаляются и не перезаписываются.

- `discover_competitors(project_id, wait=False, timeout_seconds=120)` — запуск поиска. Если поиск уже идёт, подключается к нему по `discovery_id` из ошибки `discovery_in_progress`. `timeout_seconds` — 1..900. Сильные кандидаты добавляются в реестр автоматически, остальные остаются предложениями.
- `get_competitor_discovery(project_id, discovery_id=None)` — запуск с кандидатами, отсортированными по `score` (от лучшего). Без `discovery_id` — последний запуск проекта.
- `accept_competitor_candidates(project_id, candidate_ids)` — добавляет кандидатов в реестр. Уже существующие домены — в `duplicates`; превышение 30 валидных — `limit_exceeded`. Пишется в `audit_log`.
- `reject_competitor_candidates(project_id, candidate_ids)` — отклоняет кандидатов; отклонённые повторно не предлагаются. Возвращает число отклонённых.
- `recalibrate_competitor_discovery(project_id)` — пересчитывает баллы и порог последнего запуска по принятым и отклонённым кандидатам проекта. Поиск не запускается, провайдеры не вызываются, конкуренты не добавляются. Возвращает `CompetitorDiscoveryDetail`. Механизм описан в [operations.md](operations.md#калибровка-по-истории-проекта).

Типичный сценарий: `discover_competitors(project_id, wait=true)` → `get_competitor_discovery(project_id)` → `accept_competitor_candidates` / `reject_competitor_candidates`. После серии принятий и отклонений по желанию вызвать `recalibrate_competitor_discovery(project_id)`, чтобы пересчитать баллы оставшихся предложений.

Сигналы и пороги описаны в `openspec/changes/auto-competitor-discovery-13/`. Значения по умолчанию (`models/app_settings.py`): порог автодобавления `0.5`, не менее `2` независимых источников, топ-`20` ключей для выдачи.

### Ресерч и прогоны (`tools/research.py`, `runs.py`, `waiting.py`)

- `start_research(project_id, query_id=None, query=None, force_refresh=False)` — создаёт прогон по главному или указанному запросу; возвращает карточку прогона в статусе `pending`. Если прогон уже идёт, — `run_in_progress` с `run_id`.
- `research_keyword(project_id, query, wait=True, timeout_seconds=300, force_refresh=False)` — старт либо поиск уже идущего прогона по запросу; при `wait=true` ждёт (опрос раз в 2 секунды) и возвращает отчёт `get_research_report` с полем `timed_out`. `timeout_seconds` ограничен 900.
- `list_runs(project_id, kind=None, limit=20, offset=0)` — прогоны, новые первыми. `kind` — `research` или `monitoring`. `limit` 1..200.
- `get_run(run_id, sections=None, limit=50)` — полные данные прогона. `sections` — подмножество `params`, `source_statuses`, `degradation`, `serp`, `competitors_analysis`, `keywords`, `missed_keywords`, `related`, `own`, `recommendation`. Списки обрезаются до `limit` (1..500); поле `truncated` показывает, сколько записей скрыто. Неизвестная секция — `validation_failed`.
- `wait_run(run_id, timeout_seconds=120, poll_seconds=2)` — ожидание статуса `success`, `partial` или `error`. `timeout_seconds` ограничен 900, `poll_seconds` не меньше 1. При истечении времени возвращает `timed_out: true`.
- `retry_run(run_id, force_refresh=None)` — новый прогон с `parent_run_id`; `force_refresh` не задан — наследуется от исходного.

### Отчёт (`tools/reports.py`)

- `get_research_report(run_id, top=10)` — компактный отчёт для сборки страницы: `run`, `query`, `region`, `engine`, `device`, `status`, `error`, `serp`, `competitors` (мета-теги, длины, ключи, предложения `title_suggestion`/`description_suggestion`, `insight`), `keywords` (объединение ключей конкурентов по числу конкурентов и объёму), `missed_keywords` (группы `missed`, `tail`, `gap` с `totals`), `related`, `own`, `recommendation`. `top` — 1..50. Отчёт формируется `build_report` и доступен только для прогона, по которому есть данные.

### LLM-рекомендации (`tools/recommendations.py`)

- `get_recommendation(run_id)` — последняя рекомендация (`title`, `description`, `h1`, `summary`, `content_plan`, `competitor_insights`) или `null`, если её ещё нет.
- `regenerate_recommendation(run_id)` — ставит повторную генерацию в очередь и возвращает `{"run_id": ..., "status": "accepted"}`. Результат читается через `get_recommendation`.

### Анализ ключей (`tools/analysis.py`)

- `get_run_analysis(run_id, sections=None, limit=50)` — полный анализ прогона. `sections` — подмножество `keywords`, `gaps`, `clusters`, `coverage_matrix`, `serp_patterns`, `summary`; без значения вернутся все. `limit` — 1..500, ограничивает каждый список и матрицу. Логика и пороги описаны в `docs/analysis.md`.
- `get_run_opportunities(run_id, limit=30, min_volume=0, intent=None)` — свободный спрос: ключи без явной выдачи конкурентов и сайта. `limit` — 1..200; `intent` — `commercial`, `transactional`, `informational`, `navigational`. Подробнее — `docs/analysis.md`, раздел «Свободный спрос».
- `list_keyword_gaps(run_id, priority=None, gap_type=None, intent=None, limit=...)` — разрывы ключей с фильтрами: `priority` (`high`, `medium`, `low`), `gap_type` (`missing` — сайта нет в выдаче, `weak` — ниже топ-10, `strong` — в топ-10, но ниже лидера), `intent`.
- `list_keyword_clusters(run_id, min_priority=None, page_type=None, ...)` — кластеры с фильтрами: `min_priority` (0–100), `page_type` (`landing`, `service`, `category`, `article`, `faq`).

### Контент-брифы (`tools/briefs.py`)

- `generate_content_brief(run_id, cluster_id=None, keyword=None, page_type=None, model=None)` — ставит генерацию брифа в очередь. Без `cluster_id` берётся первый кластер анализа. Возвращает бриф в статусе `pending`.
- `list_content_briefs(run_id, limit=20)` — краткая сводка брифов прогона, от новых к старым; `limit` — 1..200.
- `get_content_brief(brief_id, format="json")` — один бриф. `format="json"` — полный payload, `format="markdown"` — текст для копирайтера. Пока бриф в `pending`, `payload` пуст.

Коды ошибок брифов: `snapshot_not_found` (у прогона нет снимка), `llm_not_configured` (не задан ключ LLM), `not_found` (неизвестный `cluster_id`, `brief_id` или запуск).

#### HTTP-эндпоинты брифов (`api/briefs.py`)

Префикс API — `/api`. Все эндпоинты требуют авторизации.

| Метод и путь | Статус ответа | Назначение |
|---|---|---|
| `POST /api/runs/{run_id}/briefs` | `202` | Ставит бриф в очередь Celery. Тело опционально: `cluster_id`, `keyword`, `page_type`, `model` (схема `ContentBriefCreate`, лишние поля запрещены). Ошибки: `404` (неизвестный `cluster_id`), `409` `snapshot_not_found`, `422` `llm_not_configured` |
| `GET /api/runs/{run_id}/briefs` | `200` | Список брифов запуска, от новых к старым, включая ошибочные. `404` — запуск не найден |
| `GET /api/briefs/{brief_id}` | `200` | Один бриф. Пока `status` = `pending`, `payload` = null |

Статусы брифа: `pending`, `success`, `error`. При `error` заполнены `error` (текст) и `error_code`.

Коды `error_code` в ответе брифа:

| `error_code` | Когда возникает |
|---|---|
| `not_configured` | Фоновая генерация не нашла ключ LLM (`services/brief.py`, ветка без `client`). Статус запроса остаётся `200`, ошибка в записи брифа |
| `invalid_response` | Ответ LLM не прошёл валидацию схемы |
| `auth`, `quota`, `rate_limit`, `timeout`, `unavailable`, `geo_blocked`, `bad_request` | Ошибка провайдера, значение `ProviderKind` (см. [docs/providers.md](providers.md#ошибки-llm-при-генерации)) |
| `model_not_found` | Модель отсутствует в OpenCode Go |

Важно: `llm_not_configured` (`422`) возвращается при постановке в очередь, а `not_configured` (`error_code` в записи) — при фоновой генерации, если ключ удалён между постановкой и выполнением. Клиент должен обрабатывать оба варианта.

### Мониторинг (`tools/monitoring.py`)

- `get_monitoring(project_id)` — состояние мониторинга по запросам.
- `set_monitoring(project_id, enabled)` — включает или выключает ежедневный прогон (`monitoring_enabled`); возвращает обзор.
- `run_monitoring(project_id, query_ids=None, force_refresh=False)` — запускает прогоны вручную; возвращает созданные прогоны и `skipped`.
- `get_monitoring_series(project_id, days=30, query_id=None, limit_domains=10, kind="all")` — динамика по дням. `days` 1..365, `limit_domains` 1..30, `kind` — `all` или `monitoring`.
- `get_monitoring_diff(project_id, run_id)` — изменения относительно предыдущего прогона: `improved`, `declined`, `entered`, `left`, `meta_changes`.

Ежедневный запуск мониторинга выполняется Celery beat в 00:00 по единой таймзоне сервера (сервис `beat` в Docker Compose). Учёт таймзоны отдельного проекта не реализован; см. `design.md`, раздел «Решения реализации».

### Регионы (`tools/regions.py`)

- `list_regions()` — каталог регионов: `code`, `label`, `country` и параметры Google, Yandex, Keys.so и SemRush. Значение `code` или `label` передаётся в поле `region` при `create_project`/`update_project`. Без региона проект считается московским.

### Настройки (`tools/settings.py`)

Секреты write-only: принимаются в аргументах, возвращаются только масками.

- `list_service_settings()` — все сервисы (`serpapi`, `keysso`, `semrush`, `llm`): статус, `has_key`, `configured`, маска ключа, `base_url`, модель LLM, маска прокси, последняя проверка.
- `get_service_settings(service)` — один сервис.
- `update_service_settings(service, api_key=None, clear_api_key=False, base_url=None, reset_base_url=False, model=None, reset_model=False, proxy_url=None, clear_proxy_url=False, enabled=None)` — частичное обновление. Значение и флаг сброса одного поля вместе — `validation_failed`. `model` доступна только для `llm`.
- `test_service_connection(service, api_key=None, base_url=None, model=None, proxy_url=None)` — проверка с сохранёнными или переданными (не сохраняемыми) параметрами. Без ключа — статус `warning` с кодом `not_configured` без сетевого вызова. Статусы: `ok`; `warning` (`not_configured`, `model_not_found`); `error` (`auth_failed`, `quota_exceeded`, `unavailable`, `geo_blocked`, `invalid_response`, `forbidden`).
- `list_llm_models()` — модели LLM-сервиса. Без ключа — `llm_not_configured`; при сбое апстрима — `provider_error`.
- `get_app_settings()` — `retention_days`, часовой пояс, расписание мониторинга, маска прокси страниц, а также поля расходов: `provider_spend_limits`, `provider_spend_rates`, `provider_spend_warn_percent`.
- `update_app_settings(retention_days=None, pages_proxy_url=None, clear_pages_proxy_url=False, competitor_exclude_domains=None, competitor_autoadd_threshold=None, competitor_serp_keywords=None, competitor_min_sources=None, competitor_portal_pagesinindex=None, competitor_portal_vis=None, provider_spend_limits=None, provider_spend_rates=None, provider_spend_warn_percent=None)` — `retention_days` 1..3650.
  - `provider_spend_limits` — `{"serpapi": 5000, ...}`: месячный лимит кредитов на провайдера.
  - `provider_spend_rates` — `{"serpapi": {"search": 1.0}, ...}`: переопределение ставок кредитов за операцию поверх значений по умолчанию.
  - `provider_spend_warn_percent` — порог предупреждения 1..99%, по умолчанию 80.

Пример: лимит SerpAPI и порог предупреждения.

```text
update_app_settings(provider_spend_limits={"serpapi": 3000}, provider_spend_warn_percent=75)
```

### Расходы (`tools/spend.py`)

- `get_spend_summary(period=None)` — расход за месяц. `period` в формате `YYYY-MM`; без значения — текущий календарный месяц UTC. Неверный формат — `validation_failed`.

Ответ:

- `period` — месяц в формате `YYYY-MM`;
- `warn_percent` — порог предупреждения;
- `providers` — список по провайдерам (`serpapi`, `keysso`, `semrush`, `llm`), каждый содержит `provider`, `requests`, `credits`, `limit`, `percent`, `state` (`ok`, `warning`, `blocked`, `unlimited`), `by_project` и `by_operation`. Элементы разбивок содержат `requests` и `credits`; в `by_project` — `project_id` и лимит проекта (`limit`, `percent`, `state`), в `by_operation` — `operation`. Поля лимита в разбивке могут быть `null`.

Пример: проверка перед тяжёлым ресерчем.

```text
get_spend_summary()
```

Пример: проверка LLM перед запуском.

```text
update_service_settings(service="llm", api_key="<ключ>")
test_service_connection(service="llm")
list_llm_models()
update_service_settings(service="llm", model="<модель из списка>")
```

## Рекомендуемый сценарий

1. `list_service_settings`, `test_service_connection` — готовность источников.
2. `list_projects` → `create_project` (если нет проекта).
3. `add_queries`, `add_competitors` (рекомендуется 10–30 ссылок, не более 30).
4. `research_keyword(project_id, query)` либо `start_research` + `wait_run`.
5. `get_research_report(run_id)` — отчёт для страницы.
6. `get_recommendation(run_id)` или `regenerate_recommendation`.
7. Мониторинг: `set_monitoring`, `run_monitoring`, `get_monitoring_series`, `get_monitoring_diff`.

## Связанные документы

- Архитектура и решения: `openspec/changes/seo-panel-resercha-workspace-konkurenty-poisk-monitoring-mcp-8/design.md`.
- Переменные окружения: `.env.example`.
- Compose: `docker-compose.yml`, `infra/dokploy/docker-compose.yml`.
