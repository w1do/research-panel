# Эксплуатация

Документ описывает текущее поведение бэкенда и MCP-сервера по коду репозитория.

## Переменные окружения

Источники: `backend/research_panel/core/config.py` (Pydantic Settings), `mcp-server/research_panel_mcp/config.py`, шаблон `.env.example`, подстановки в `docker-compose.yml` и `infra/dokploy/docker-compose.yml`. Значения секретов здесь не приводятся.

| Переменная | Дефолт | Где читается | Назначение |
|---|---|---|---|
| `ADMIN_EMAIL` | — (обязательна) | config.py `admin_email`, compose | Email администратора. |
| `ADMIN_PASSWORD` | — (обязательна, ≥ 8 символов) | config.py `admin_password`, compose | Пароль администратора. |
| `MCP_TOKEN` | — (обязательна, ≥ 16 символов) | config.py `mcp_token`, MCP `config.py` | Bearer-токен MCP. |
| `SECRET_KEY` | — (обязательна, ≥ 32 символов) | config.py `secret_key` | Шифрование ключей сервисов в БД и подпись JWT. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | — (обязательны) | compose; из них собирается `DATABASE_URL` | Доступ к PostgreSQL. |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@postgres:5432/research_panel` | config.py `database_url` | Строка подключения (в compose собирается из POSTGRES_*). |
| `REDIS_URL` | `redis://redis:6379/0` | config.py `redis_url` | Брокер Celery. |
| `CORS_ORIGINS` | `http://localhost:5180` | config.py `cors_origins` | Разрешённые origin фронтенда, через запятую. |
| `TZ` | `Europe/Moscow` | config.py `tz`, compose | Часовой пояс расписания; должен быть валидным ZoneInfo. |
| `LOG_LEVEL` | `INFO` | compose | Уровень логов. |
| `RESEARCH_MAX_DOMAINS` | `30` | config.py `research_max_domains` (≥ 1) | Лимит доменов на прогон. |
| `KEYWORDS_PER_DOMAIN` | `100` | config.py `keywords_per_domain` (1..1000) | Лимит ключей на домен. |
| `RESEARCH_TOPIC_SYNONYMS_EXTRA` | `{}` | config.py `research_topic_synonyms_extra` | JSON-словарь добавок к лексикону темы: `{"токен":["эквивалент"]}`. |
| `RESEARCH_DEMAND_SYNONYM_SEED_COUNT` | `2` | config.py `research_demand_synonym_seed_count` (0..3) | Сколько синонимов добавляется к головным запросам для расширения спроса. |
| `RESEARCH_DEMAND_EXPANSION_FULLSEARCH_LIMIT` | `100` | config.py `research_demand_expansion_fullsearch_limit` (1..500) | Лимит запросов расширения спроса, которые идут в SemRush как полный поиск (`broad match`). |
| `PROVIDER_CACHE_TTL_SECONDS` | `21600` | config.py `provider_cache_ttl_seconds` (≥ 0) | TTL кэша ответов провайдеров. |
| `TASK_MODE` | `celery` | config.py `task_mode` (`celery` \| `inline`) | Режим выполнения задач. |
| `STALE_RUNNING_MINUTES` | `30` | config.py, compose | Порог, после которого зависший running-прогон помечается устаревшим (`cleanup_stale_runs`). |
| `STALE_PENDING_MINUTES` | `60` | config.py, compose | Порог для зависших pending-прогонов. |
| `CELERY_CONCURRENCY` | `2` | compose (`--concurrency`) | Число процессов worker. |
| `CELERY_BEAT_LOG_LEVEL` | `INFO` | compose (`--loglevel`) | Уровень логов beat. |
| `MCP_HOST` | `0.0.0.0` | MCP `config.py` | Адрес прослушивания MCP. |
| `MCP_PORT` | `8091` | MCP `config.py` (1..65535) | Порт MCP. |
| `MCP_ALLOWED_HOSTS` | `localhost,127.0.0.1,mcp-server` | MCP `config.py`, compose | Разрешённые заголовки Host. `*` отключает проверку. В Dokploy обязательна (домен MCP). |

Ключи SerpAPI, Keys.so, SemRush и LLM в переменные окружения не выносятся: они задаются через настройки и хранятся в БД зашифрованными.

## Ротация секретов

- `SECRET_KEY` менять нельзя без миграции данных: ключи сервисов в БД зашифрованы им. После смены они не расшифровываются, в проверке соединения и в настройках выводится предупреждение «Ключ не расшифровывается — введите заново» (`services/settings.py`). Ротации с перешифровкой в коде нет; при необходимости её нужно реализовать отдельно.
- `MCP_TOKEN` меняется в `.env`; после смены перезапустить `backend` и `mcp-server` (оба читают токен из настроек, `backend/research_panel/core/config.py`). Клиенты MCP обновляют заголовок `Authorization`.
- `ADMIN_PASSWORD` задаёт пароль администратора; смена требует перезапуска backend.

## Ретраи и rate limiting внешних API

Общая логика HTTP-запросов — `backend/research_panel/providers/http.py`.

- Статусы, по которым выполняется повтор: `RETRY_STATUSES` адаптера. Для Keys.so это `429, 500, 502, 503, 504` (`backend/research_panel/providers/keysso.py`). SerpAPI не повторяет 429.
- Пауза перед повтором: при наличии заголовка `Retry-After` берётся его значение, ограниченное `MAX_RETRY_AFTER` = 30 с. Для 429 без заголовка у Keys.so пауза `RATE_LIMIT_PERIOD` = 10 с (`providers/keysso.py`, `rate_limit_retry_delay`); для остальных случаев — backoff (`_backoff`, `providers/http.py`).
- Keys.so ограничен 10 запросами за 10 секунд (`RATE_LIMIT_CALLS`, `RATE_LIMIT_PERIOD`). Запросы сверх лимита троттлятся адаптером.
- Ответы 200 кэшируются по ключу с TTL `_cache_ttl` (по умолчанию `PROVIDER_CACHE_TTL_SECONDS`), если прошли `cache_validator`.

## Проверка соединения сервисов

`backend/research_panel/services/settings.py`: таймаут проверки `CHECK_TIMEOUT = 20.0` секунд. Ошибки провайдера переводятся в код через `code_for_provider_error` (`backend/research_panel/providers/base.py`).

Статусы (`schemas/settings.py`):

| status | code | Значение |
|---|---|---|
| `ok` | `null` | Ключ принят. |
| `warning` | `not_configured` | Ключ не задан; запрос не выполнялся. |
| `warning` | `model_not_found` | Выбранная модель отсутствует у LLM-сервиса. |
| `error` | `auth_failed`, `quota_exceeded`, `unavailable`, `geo_blocked`, `forbidden`, `invalid_response` | Неуспех; причина в `code`. |

Эндпоинт проверки всегда отвечает HTTP 200; статус передаётся в теле. Результат сохраняется как последняя проверка и доступен через `list_service_settings` и `test_service_connection` в MCP. Подробности по каждому провайдеру — в `docs/providers.md`.

## Коды ошибок

Доменные ошибки (`backend/research_panel/core/exceptions.py`) и HTTP-статусы:

| Класс | HTTP | Типичные коды |
|---|---|---|
| `DomainError` | 400 | — |
| `NotFound` | 404 | `not_found` |
| `ValidationFailed` | 422 | `validation_failed` |
| `LimitExceeded` (наследует `ValidationFailed`) | 422 | `limit_exceeded` |
| `Unauthorized` | 401 | — |
| `Conflict` | 409 | `run_in_progress`, `snapshot_not_found` |
| `UpstreamError` | 502 | `provider_error` |

Дополнительно: `sources_not_configured` (422) — не настроен источник; `llm_not_configured` (422) — не задан ключ LLM.

MCP-ошибки возвращаются через `domain_errors()` (`mcp-server/research_panel_mcp/tools/common.py`). Подтверждение удаления: `delete_project` без `confirm=true` возвращает `confirmation_required`.

Статусы прогона и источников — см. `ResearchService` (`backend/research_panel/services/`). Частичный успех: если один источник упал, прогон сохраняется со статусом по каждому источнику.

## Конкуренты

- Лимит: не более 30 валидных конкурентов на проект (`MAX_COMPETITORS`, `services/rules.py`); при превышении `limit_exceeded`. Невалидные ссылки сохраняются с `is_valid=false` и в лимит не входят (`services/competitor.py`).
- Готовность: при менее 10 валидных `competitors_ready=false` и предупреждение `COMPETITORS_WARNING` в `warnings` (`services/project.py`, `services/rules.py`, `MIN_COMPETITORS`). Блокировки нет.

## Хранение снимков и очистка

- Дефолт глубины хранения: `DEFAULT_RETENTION_DAYS = 365` (`backend/research_panel/models/app_settings.py`).
- Текущее значение меняется настройкой `retention_days` (диапазон 1..3650) через `update_app_settings` (MCP) или UI-настройки приложения.
- Очистка: задача `research_panel.purge_expired` (Celery beat, ежедневно в 03:30) удаляет завершённые прогоны старше `retention_days` (`backend/research_panel/services/maintenance.py`).
- Партиционирование таблиц снимков не реализовано; таблица обычная с индексами (см. `design.md`).

## Расписание Celery beat

Файл: `backend/research_panel/tasks/celery_app.py`.

| Задача | Расписание |
|---|---|
| `research_panel.schedule_monitoring` | ежедневно в 00:00 |
| `research_panel.cleanup_stale_runs` | каждые 15 минут |
| `research_panel.purge_expired` | ежедневно в 03:30 |

- Часовой пояс расписания — `TZ` (по умолчанию `Europe/Moscow`), а не часовой пояс системы или UTC.
- Включение мониторинга на проекте: `set_monitoring(project_id, enabled)` в MCP.
- Ручной запуск: `run_monitoring(...)`.

## Секреты

- `.env` содержит администратора, пароль, `MCP_TOKEN`, `SECRET_KEY` и параметры БД; файл исключён из git.
- `SECRET_KEY` после первого запуска менять нельзя (см. «Ротация секретов»).
- Ключи сервисов и LLM хранятся в БД зашифрованными и отдаются только масками.
- Маска ключа (`mask_secret`, `core/security.py`): ключи короче 8 символов показываются как `…`; более длинные — первые 3 символа, `…`, последние 4 (например, `sk-…abcd`). Пароль прокси маскируется как `:***@` (`mask_proxy_url`).

### Маскирование в логах и ошибках

- `redact_text` (`providers/redaction.py`) заменяет значения после `api_key`, `token`, `key`, `password`, `secret`, `authorization` и подобных на `***`, а пароль в URL прокси — на `***`.
- `redact_params` заменяет на `***` значения параметров с именами из `SENSITIVE_KEYS` (`api_key`, `token`, `authorization`, `x-keyso-token`, `x-opencode-session`, `secret`, `password` и др.).
- Фильтр `attach_redaction` (`core/logging.py`) применяется к обработчикам корневого логгера, HTTP-клиентов и Celery-воркеров (`tasks/celery_app.py`). Заголовок `Authorization` в сообщениях дополнительно маскируется.
- Сообщения об ошибках провайдеров (`serpapi.py`, `keysso.py`, `llm.py`, `http.py`, `page_meta.py`) проходят через `redact_text` до сохранения в записи прогона.

## Логи и аудит

- MCP-вызовы журналируются (`calls.py`, `log_tool_call`): `tool`, `call_id`, `duration_ms`, `outcome`, `error_code` и безопасные аргументы из белого списка `SAFE_VALUE_ARGUMENTS`.
- Действия пользователей пишутся в журнал аудита (`backend/research_panel/services/audit.py`, модель `models/audit_log.py`).
- Логи сервисов: `docker compose logs <сервис>` (`docker-compose.yml`).
