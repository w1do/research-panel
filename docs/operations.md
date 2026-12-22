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
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` в config.py; `http://localhost:5180` в compose | config.py `cors_origins` | Разрешённые origin фронтенда, через запятую. |
| `TZ` | `Europe/Moscow` | config.py `tz`, compose | Часовой пояс расписания; должен быть валидным ZoneInfo. |
| `LOG_LEVEL` | `INFO` | compose | Уровень логов. |
| `RESEARCH_MAX_DOMAINS` | `30` | config.py `research_max_domains` (≥ 1) | Лимит доменов на прогон. |
| `KEYWORDS_PER_DOMAIN` | `100` | config.py `keywords_per_domain` (1..1000) | Лимит ключей на домен. |
| `RESEARCH_DEMAND_FULLSEARCH_LIMIT` | `300` | config.py `research_demand_fullsearch_limit` (1..500) | Строк `phrase_fullsearch` на сид. |
| `RESEARCH_DEMAND_RELATED_LIMIT` | `150` | config.py `research_demand_related_limit` (1..500) | Строк `phrase_related` на сид. |
| `RESEARCH_DEMAND_QUESTIONS_LIMIT` | `50` | config.py `research_demand_questions_limit` (1..500) | Строк `phrase_questions` на сид. |
| `RESEARCH_DEMAND_HEAD_COUNT` | `2` | config.py `research_demand_head_count` (0..5) | Сколько «голов» запроса добавляется к сидам. |
| `RESEARCH_SERP_EXTRA_QUERIES` | `3` | config.py `research_serp_extra_queries` (0..10) | Дополнительные запросы SerpAPI сверх основного. |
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

Ключи SerpAPI, Keys.so, SemRush и LLM в переменные окружения не выносятся: они задаются через модули/настройки и хранятся в БД зашифрованными. Устройство модулей — [docs/modules.md](modules.md).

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

Эндпоинт проверки всегда отвечает HTTP 200; статус передаётся в теле. Результат сохраняется как последняя проверка и доступен через `list_service_settings`, `test_service_connection`, `get_module` и `list_modules` в MCP. Подробности по каждому провайдеру — в `docs/providers.md`.

Модули провайдеров проверяются через `POST /api/modules/{id}/test` и MCP `test_module`: проверка использует сохранённые настройки и работает даже для выключенного модуля, ответ содержит `status`, `message`, `latency_ms`, результат пишется в `last_check`. Включение и настройки меняются через `PATCH /api/modules/{id}` и MCP `update_module` (или в разделе «Модули» `/modules`); запись и проверка попадают в аудит как `settings.service.update` и `settings.service.test` с `actor=ui` или `actor=mcp`. Старые `/api/settings/services/*` и MCP-инструменты настроек сервисов сохранены. Страница «Настройки» (`/settings`) теперь содержит только прикладные параметры — хранение истории, автопоиск конкурентов, расходы — и ссылку на `/modules`; адреса `/settings?tab=serpapi|keysso|semrush|llm` перенаправляются на `/modules?tab=...`. Подробно: [docs/modules.md](modules.md).

## Коды ошибок

Доменные ошибки (`backend/research_panel/core/exceptions.py`) и HTTP-статусы:

| Класс | HTTP | Типичные коды |
|---|---|---|
| `DomainError` | 400 | — |
| `NotFound` | 404 | `not_found` |
| `ValidationFailed` | 422 | `validation_failed` |
| `LimitExceeded` (наследует `ValidationFailed`) | 422 | `limit_exceeded` |
| `Unauthorized` | 401 | — |
| `Conflict` | 409 | `run_in_progress`, `discovery_in_progress`, `snapshot_not_found` |
| `UpstreamError` | 502 | `provider_error` |
| `SpendLimitExceeded` | 429 | `spend_limit_exceeded` |

Дополнительно: `sources_not_configured` (422) — нет ни одного включённого и настроенного источника; `llm_not_configured` (422) — не задан ключ LLM; `module_not_available` (422, `details.module`) — режим `semrush` автопоиска при выключенном или ненастроенном SemRush. Лимит расходов — см. «Расходы провайдеров и лимиты».

MCP-ошибки возвращаются через `domain_errors()` (`mcp-server/research_panel_mcp/tools/common.py`). Подтверждение удаления: `delete_project` без `confirm=true` возвращает `confirmation_required`.

Статусы прогона и источников — см. `ResearchService` (`backend/research_panel/services/`). Частичный успех: если один источник упал, прогон сохраняется со статусом по каждому источнику.

## Конкуренты

- Лимит: не более 30 валидных конкурентов на проект (`MAX_COMPETITORS`, `services/rules.py`); при превышении `limit_exceeded`. Невалидные ссылки сохраняются с `is_valid=false` и в лимит не входят (`services/competitor.py`).
- Готовность: при менее 10 валидных `competitors_ready=false` и предупреждение `COMPETITORS_WARNING` в `warnings` (`services/project.py`, `services/rules.py`, `MIN_COMPETITORS`). Блокировки нет.

### Автопоиск конкурентов: скоринг и автодобавление

Реализация: `backend/research_panel/services/competitor_discovery.py` (сбор кандидатов и `score_candidate`), `services/competitor_discovery_service.py` (запуск, `_collect`, автодобавление). Настройки строки: `models/app_settings.py`.

Балл кандидата — взвешенное среднее доступных сигналов (`score_candidate`). Веса: `serp` 0.45, `theme` 0.25, `common` 0.15, `position` 0.15. Если сигнал отсутствует, его вес исключается и остальные веса нормируются на сумму доступных. Исходная формула из `openspec/changes/auto-competitor-discovery-13/` описывает те же веса; перераспределение при отсутствии сигнала — то, что делает код.

Автодобавление: кандидат добавляется в реестр с `source=auto` и статусом `auto_added`, только если выполнены все условия:

- балл `>= competitor_autoadd_threshold` (по умолчанию `0.5`, `DEFAULT_COMPETITOR_AUTOADD_THRESHOLD`);
- число подтверждающих источников `>=` эффективного минимума, не выше `competitor_min_sources` (по умолчанию `2`, `DEFAULT_COMPETITOR_MIN_SOURCES`; как считается — см. ниже);
- число валидных конкурентов меньше `MAX_COMPETITORS` (30, `services/rules.py`).

Эффективный минимум подтверждающих источников: `max(1, min(competitor_min_sources, число живых источников))` (`_persist_candidates`, строка 499). Живой источник — статус `success` или `empty`: `empty` — честный пустой ответ, а не отказ. `disabled` не считается ни живым, ни упавшим, а `error` попадает в `failed_sources` (`_source_health`, строка 746). Если источник отказал и минимум опустился до 1, порог авто-добавления поднимается на `SINGLE_SOURCE_THRESHOLD_BONUS` (0.1), но не выше `MAX_AUTOADD_THRESHOLD` (0.95) — в том числе когда порог пришёл из калибровки. Ручной `competitor_min_sources = 1` при живых источниках порог не меняет.

В `stats` запуска (`get_competitor_discovery`, `/api/projects/<id>/competitors/discoveries/latest`) видны `configured_min_sources`, `effective_min_sources`, `autoadd_threshold`, `alive_sources`, `failed_sources`, `degraded` и `degraded_reason`. `degraded = true`, если минимум снижен или отказал хоть один источник; `degraded_reason` перечисляет упавшие источники, снижение минимума и поднятый порог (`_degraded_reason`, строка 759). Общие правила отказа источников — раздел «Отказ источника и деградация» в `providers.md`.

Остальные кандидаты сохраняются как предложения со статусом `pending`. Ключи для выдачи ограничены `competitor_serp_keywords` (по умолчанию `20`, `DEFAULT_COMPETITOR_SERP_KEYWORDS`).

Исключения доменов объединяют два источника: `competitor_exclude_domains` из строки настроек (по умолчанию `DEFAULT_COMPETITOR_EXCLUDE_DOMAINS`, например `vk.com`, `youtube.com`) и `project.extra_features["competitor_exclude_domains"]` (`_excluded_domains`, `competitor_discovery_service.py`). Собственный домен проекта исключается при сборке кандидатов.

Повторы: отклонённые кандидаты (`rejected`) при следующих запусках не предлагаются, в статистике запуска считаются в `rejected_skipped`. Конкуренты с `source=manual` поиском не изменяются.

Кандидат, принятый пользователем из предложений, получает `source=serp` — это значит «из подбора», независимо от того, каким источником он был найден. `source=auto` — кандидат, добавленный автоматически по порогу.

Порталы исключаются до скоринга. `is_portal()` (`services/competitor_discovery.py`, строка 61) возвращает `True`, если по сигналу Keys.so или SemRush `pages_in_index > competitor_portal_pagesinindex` (по умолчанию `100000`, `DEFAULT_COMPETITOR_PORTAL_PAGESININDEX`) или `visibility > competitor_portal_vis` (по умолчанию `50000`, `DEFAULT_COMPETITOR_PORTAL_VIS`). `build_candidates` (строка 107) пропускает такой домен целиком: он не попадает ни в кандидаты, ни в автодобавление. Пороги задаются в `/api/settings/app`.

### Автоподбор из UI

- Страница «Конкуренты» (`frontend/src/components/competitors/competitor-discovery.tsx`, хук `frontend/src/api/hooks/use-competitors.ts`): кнопка «Найти конкурентов» запускает подбор; «Найти заново» — повтор, пока идёт поиск, кнопка показывает «Поиск идёт».
- В блоке запуска выбирается режим «SemRush по запросу» (`semrush`) или «Все источники» (`combined`), задаётся ВЧ-запрос (по умолчанию подставляется главный запрос проекта, есть подсказки из запросов проекта) и переключатель `include_keywords` («Автоматически добавить ключи конкурентов в запросы проекта», включён по умолчанию); рядом показаны включённые модули. Если SemRush выключен или не настроен, выводится предупреждение с переходом на «Все источники» или в «Модули» (вкладка `semrush`).
- В результатах видны режим, запрос, статусы источников (`serpapi`, `keysso`, `semrush`, `semrush_query`, `keywords`), блок «Добавленные ключевые слова» (`stats.keywords`: добавлено, дубли, остаток до лимита 200, пропущено по лимиту, некорректные, список добавленных), список кандидатов с оценкой и причиной, счётчик авто-добавленных и калибровка.
- Кандидаты принимаются или отклоняются кнопками; список авто-добавленных выводится отдельно.
- Страница «Настройки» (`frontend/src/components/settings/competitor-discovery-settings.tsx`): исключаемые домены (по одному на строку, поддомены исключаются вместе с доменом) и порог авто-добавления от 0 до 1; настройки провайдеров вынесены на страницу «Модули» (`/modules`).

### Калибровка по истории проекта

Реализация: `backend/research_panel/services/competitor_calibration.py`, `competitor_discovery_service.py` (`_history`, `_calibration`, `recalibrate`). Результат хранится в `competitor_discoveries.calibration` (JSONB, миграция `0007`, обратима; старые запуски возвращают `calibration: null`, backfill не делается).

Что калибруется: веса сигналов и порог автодобавления подстраиваются под решения пользователя в этом проекте.

- Положительные примеры: кандидаты `accepted`, `auto_added`, а также кандидаты с доменом, который уже есть в реестре как `manual`.
- Отрицательные примеры: кандидаты `rejected`.

Калибровка активна, когда есть не менее `MIN_POSITIVES = 3` положительных и не менее `MIN_NEGATIVES = 3` отрицательных примеров. Иначе используются значения по умолчанию, а в UI выводится «Калибровка: мало данных».

Веса: для каждого сигнала вычисляется `mean(pos) − mean(neg)` с нижней границей `MIN_WEIGHT = 0.01`, затем результат смешивается с весами по умолчанию (`0.45 / 0.25 / 0.15 / 0.15`) коэффициентом `n / (n + BLEND_SAMPLES)`, `BLEND_SAMPLES = 10`. `EPSILON = 1e-9` защищает деление.

Порог: середина между медианами баллов принятых и отклонённых кандидатов, зажатая в диапазон `THRESHOLD_MIN = 0.3` … `THRESHOLD_MAX = 0.8`. Если одной из медиан нет, используется глобальный порог `competitor_autoadd_threshold`.

Штраф за сходство с отклонёнными: по одному центроиду на каждый класс (принятые и отклонённые) считается по компонентам оценки, присутствующим в строках класса (`signal_components`: `serp_frequency` с ограничением, `theme / 50`, `common_keywords / 20`, `1 − (avg_position − 1) / 9`). Расстояния (евклидовы) вычисляются только по компонентам, общим для кандидата и обоих центроидов. Штраф применяется только при `d_neg < d_pos`: `closeness = (d_pos − d_neg)/(d_pos + d_neg + EPSILON)`, `factor = 1 − MAX_PENALTY·closeness`, `MAX_PENALTY = 0.3`, то есть множитель не ниже `0.7`. В `reason` добавляется строка «Похож на отклонённых: штраф N%.». При каждом пересчёте прежняя строка штрафа удаляется по регулярному выражению, поэтому штрафы не накапливаются.

Опт-аут: `project.extra_features["competitor_calibration"] = false` отключает калибровку для проекта (покрыто тестом). Значение по умолчанию — включено.

Пересчёт без поиска:

- API: `POST /api/projects/{project_id}/competitor-discovery/recalibrate`, ответ `CompetitorDiscoveryDetail`; 404, если запусков поиска нет. Провайдеры не вызываются, конкуренты не добавляются и не отклоняются. Действие пишется в `audit_log` с действием `competitor.recalibrate`.
- MCP: `recalibrate_competitor_discovery(project_id)`, см. [mcp.md](mcp.md).
- UI: кнопка «Пересчитать» на странице «Конкуренты».

Ограничения:

- При 3 принятых и 3 отклонённых примерах веса нестабильны: один кандидат заметно сдвигает порог и штрафы. Качество калибровки растёт с числом решений.
- Отклонённые кандидаты могли быть отклонены по причинам, не связанным с релевантностью (например, пользователь не хотел конкурента в этой выдаче или домен не подходит по бизнес-модели). Калибровка их не различает.
- Эффект на реальных данных (w1do.ru: nvidia.com, sostav.ru, t-j.ru) пока не измерен.

## Расходы провайдеров и лимиты

Учёт расхода: `backend/research_panel/services/spend.py`, модель `models/provider_spend.py`, миграция `0008_provider_spend.py`.

Учёт выполняет `HttpTransport.request` (`providers/http.py`). Он проверяет лимит до запроса и списывает кредиты после ответа, кроме статусов 401 и 403. Ответы из кэша (`providers/cache.py`) не учитываются. Страницы, загружаемые `PageMetaProvider` (`providers/page_meta.py`), не тарифицируются и в учёт не входят.

Период — календарный месяц в UTC. Одна строка на `(provider, period_start)` хранит число запросов, кредиты, разбивку по операциям и по проектам.

Стоимость: кредиты за вызов по операции задаёт настройка `provider_spend_rates`. Если ставки нет, используется 1.0. Для v4-операций SemRush дефолты соответствуют единицам API из документации (`v4_keyword_metrics` 20/запрос, `v4_domain_summaries` 10/запрос, `v4_domain_trend` 10/строка, `v4_backlinks_overview` 45/запрос, `v4_keyword_gap` 20/строка, `v4_domain_pages` 10/строка, `v4_domain_keywords` 10/строка, `v4_keyword_changes` 20/строка, `v4_page_changes` 20/строка, `v4_serp_results` 10/строка, `v4_keyword_ideas_broad` 40/строка, `v4_keyword_ideas_related` 40/строка, `v4_domain_competitors` 40/строка, `v4_check` 0). Ставки v3-операций SemRush и остальных провайдеров остаются условными единицами; переопределение в `provider_spend_rates` применяется и к предварительной проверке, и к списанию.

Биллинг v4: перед запросом проверяется лимит с учётом прогноза (`projected` — ставка за запрос или `ставка × limit` для построчных отчётов); после успешного ответа списывается фактическое значение (ставка за запрос либо `ставка × число строк data`). Ответы 200 с ошибкой в теле, пустой `data`, 401/403/402/429 и 5xx units не списывают. Предварительная проверка возвращает `spend_limit_exceeded` до сетевого вызова.

Лимиты:

- месячный на провайдера: `provider_spend_limits`, по умолчанию 5000 кредитов;
- месячный на проект (опционально): `project.extra_features["spend_limits"]`, `{provider: limit}`; проверяется независимо от глобального;
- порог предупреждения: `provider_spend_warn_percent`, по умолчанию 80, допустимо 1..99.

Поведение:

- при достижении порога — однократная запись аудита `spend.warning` за период;
- при 100% — вызов не выполняется, возвращается `spend_limit_exceeded` (HTTP 429), пишется `spend.blocked` (`actor=system`). Запись делается один раз за период для провайдера и один раз за период для каждого проекта, который упёрся в свой лимит (отмечается полем `blocked_at`). В payload — `scope` (`provider` или `project`), `provider`, `period`, `limit`, `credits`, для проекта — `project_id`. `spend.warning` аналогично пишется один раз за период на провайдера и на проект.

Просмотр расхода:

- REST: `GET /api/spend?period=YYYY-MM` (период необязателен, по умолчанию текущий UTC-месяц; неверный формат — `validation_failed`);
- MCP: `get_spend_summary(period?)`, см. [mcp.md](mcp.md);
- UI: карточка «Расходы провайдеров» на странице настроек.

Ограничения: ставки и лимиты не сверены с тарифами провайдеров; эндпоинта закрытия периода и фильтров по провайдеру и проекту нет.

## Хранение снимков и очистка

- Дефолт глубины хранения: `DEFAULT_RETENTION_DAYS = 365` (`backend/research_panel/models/app_settings.py`).
- Текущее значение меняется настройкой `retention_days` (диапазон 1..3650) через `update_app_settings` (MCP) или UI-настройки приложения.
- Очистка: задача `research_panel.purge_expired` (Celery beat, ежедневно в 03:30) удаляет завершённые прогоны старше `retention_days`, а также устаревшие строки `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks` и `semrush_insights` по `fetched_at` (`backend/research_panel/services/maintenance.py`). Строки этих таблиц также удаляются каскадом при удалении проекта (`ON DELETE CASCADE`).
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

## Миграции

- Схема БД ведётся Alembic в `backend/alembic/versions/`, ревизии `0001`–`0010`; применяются командой `alembic upgrade head` (в Compose сервис `migrations`).
- `0009_provider_modules` добавляет колонку `competitor_discoveries.mode` (`String(32)`, по умолчанию `combined`) и обратима downgrade. Таблица `service_settings` не менялась: существующие строки, ключи, `enabled` и `extra` читаются без изменений. Модули и capability-маршруты описаны в [docs/modules.md](modules.md).
- `0010_semrush_v4` создаёт таблицы `keyword_metrics` (метрики ключей по месяцам), `domain_metrics_monthly` (месячные метрики домена), `domain_backlinks` (обзор ссылок) и `semrush_insights` (сохранённые ответы v4: gap, pages, url_keywords, changes и др.) с уникальными ключами по проекту и FK на `projects` с `ON DELETE CASCADE`; downgrade удаляет только эти четыре таблицы. Существующие таблицы, снимки, настройки и ключи не меняются; применяется и на пустую БД.
- Остальные миграции: `0001` начальная схема, `0002` `site_url` и время создания прогона, `0003` diff мониторинга и системный актор, `0004` прокси сервисов и прокси страниц, `0005` контент-брифы, `0006` автопоиск конкурентов, `0007` калибровка автопоиска, `0008` расходы провайдеров.

## Секреты

- `.env` содержит администратора, пароль, `MCP_TOKEN`, `SECRET_KEY` и параметры БД; файл исключён из git.
- `SECRET_KEY` после первого запуска менять нельзя (см. «Ротация секретов»).
- Ключи сервисов и LLM хранятся в БД зашифрованными и отдаются только масками.
- Маска ключа (`mask_secret`, `core/security.py`): ключи короче 8 символов показываются как `…`; более длинные — первые 3 символа, `…`, последние 4 (например, `sk-…abcd`). Пароль прокси маскируется как `:***@` (`mask_proxy_url`).

### Маскирование в логах и ошибках

- `redact_text` (`providers/redaction.py`) заменяет значения после `api_key`, `token`, `key`, `password`, `secret`, `authorization` и подобных на `***`, пароль в URL прокси — на `***`, а также `Authorization: Apikey <key>` и голый `Apikey <key>` — на `Apikey ***`.
- `redact_params` заменяет на `***` значения параметров с именами из `SENSITIVE_KEYS` (`api_key`, `token`, `authorization`, `x-keyso-token`, `x-opencode-session`, `secret`, `password` и др.).
- Фильтр `attach_redaction` (`core/logging.py`) применяется к обработчикам корневого логгера, HTTP-клиентов и Celery-воркеров (`tasks/celery_app.py`). Заголовок `Authorization` в сообщениях дополнительно маскируется.
- Сообщения об ошибках провайдеров (`serpapi.py`, `keysso.py`, `llm.py`, `http.py`, `page_meta.py`) проходят через `redact_text` до сохранения в записи прогона.

## Логи и аудит

- MCP-вызовы журналируются (`calls.py`, `log_tool_call`): `tool`, `call_id`, `duration_ms`, `outcome`, `error_code` и безопасные аргументы из белого списка `SAFE_VALUE_ARGUMENTS`.
- Действия пользователей пишутся в журнал аудита (`backend/research_panel/services/audit.py`, модель `models/audit_log.py`). Настройки модулей и сервисов: `settings.service.update` (payload: `fields`, маркеры `api_key`/`api_key_v4`/`proxy_url` и иных секретов — `set` или `cleared`, `api_version` — `set` или `cleared`) и `settings.service.test` (`status`, `code`); изменения через MCP — с `actor=mcp`. Автопоиск и авто-ключи: `competitor.discover`, `competitor.recalibrate`, `query.add`.
- Логи сервисов: `docker compose logs <сервис>` (`docker-compose.yml`).
