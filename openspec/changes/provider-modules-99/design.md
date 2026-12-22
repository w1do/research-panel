# Design: модули провайдеров, автопоиск SemRush и редизайн дашборда (#99)

Статус: **предложено.** Решения ниже фиксируют целевую архитектуру; имена полей, маршрутов и эндпоинтов фиксируются в этом документе и в `specs/`. Часть решений уже отражена в коде: `backend/research_panel/modules/manifest.py`, `backend/research_panel/modules/service.py`, `backend/research_panel/schemas/modules.py`, `backend/research_panel/api/modules.py`, токены `frontend/src/index.css` и рейл `frontend/src/components/layout/sidebar.tsx`.

## 1. Реестр модулей

Модуль — самостоятельная единица платформы: manifest в коде и строка настроек в `service_settings`. Manifest описывает, что модуль умеет (`capabilities`), какие настройки показывает и с каким приоритетом участвует в фолбэке. Пакет — `backend/research_panel/modules/`:

- `manifest.py` — `ModuleManifest`, `SettingField`, `SettingType`, `Capability`, кортеж `MANIFESTS`, `MANIFEST_BY_ID`, `get_manifest`, `manifests_for_capability`;
- `service.py` — `ModuleService`: список, карточка, обновление, проверка, маски, состояние, cooldown.

Поля manifest:

| Поле | Тип | Назначение |
|---|---|---|
| `id` | `ServiceName` | `serpapi`, `keysso`, `semrush`, `llm` |
| `name`, `description` | str | Название и описание для интерфейса и документации |
| `capabilities` | tuple[Capability, ...] | Роли модуля в пайплайне |
| `priority` | int | Приоритет в маршруте: меньше — раньше; при равенстве — по `id` |
| `settings` | tuple[SettingField, ...] | Схема настроек |

Поля `SettingField`: `key`, `label`, `hint`, `type` (`secret`, `url`, `text`, `select`, `number`, `boolean`), `default`, `required`, `options` (для `select`), `write_only` (у секретов). Хранилище ключей — существующие поля `service_settings`: `api_key` → `api_key_encrypted` (шифруется `SecretCipher`), `base_url` → `base_url`, `model` → `model`, `proxy_url` → `extra.proxy_url_encrypted`; прочие option-ключи — `extra[<key>]`. Секреты только на запись: в ответах приходят маска и признак наличия.

Встроенные модули (как в `modules/manifest.py`):

| id | priority | capabilities | Настройки и дефолты |
|---|---|---|---|
| `serpapi` | 30 | `serp`, `demand`, `related`, `questions` | `api_key` (secret, обяз.), `base_url` (`https://serpapi.com`), `proxy_url` (secret) |
| `keysso` | 20 | `demand`, `keywords`, `competitors`, `related`, `questions` | `api_key` (secret, обяз.), `base_url` (`https://api.keys.so`), `proxy_url` (secret) |
| `semrush` | 10 | `demand`, `keywords`, `competitors`, `related`, `questions` | `api_key` (secret, обяз.), `base_url` (`https://api.semrush.com`), `proxy_url` (secret) |
| `llm` | 10 | `llm` | `api_key` (secret, обяз.), `base_url` (дефолт провайдера LLM), `model` (дефолт `DEFAULT_MODEL`), `proxy_url` (secret) |

Дефолты `DEFAULT_BASE_URLS` (`services/service_config.py`) и модель LLM переносятся в manifest; `ServiceConfigService` берёт их из реестра. Состояние модуля (`ModuleState` в `schemas/modules.py`): `ok`, `unconfigured` (включён, но обязательное поле пустое), `paused` (выключен или активен cooldown), `error` (последняя проверка не `ok`). Дополнительно отдаются `enabled`, `configured`, `last_check`, `cooldown_until`.

Активный для маршрута модуль — `enabled = true` и заданы обязательные настройки (`configured = true`). Состояние `error` и активный cooldown маршрут не исключают: cooldown обрабатывается существующим `_cooldown_skip` на стадии. Модули регистрируются только кодом: новый модуль — manifest, адаптер, значение `ServiceName` (миграция enum), тесты. Горячей установки модулей нет.

## 2. Хранение и совместимость

Таблица `service_settings` остаётся единственным хранилищем настроек модулей и не меняет структуру: ключи, базовые URL, модели, `enabled`, `extra` (`proxy_url_encrypted`, `last_check`, option-ключи) читаются как раньше. Миграция `0009_provider_modules` только расширяет схему: добавляет `competitor_discoveries.mode VARCHAR(32) NOT NULL DEFAULT 'combined'`; откат удаляет колонку, остальные данные не затрагиваются.

Дефолты применяются при чтении: пустые `base_url`, `model` и option-ключи → значение из manifest. Поведение с пустыми настройками совпадает с текущим.

Совместимость:

- `GET /api/settings/services`, `GET /api/settings/services/{service}`, `PATCH`, `POST .../test`, `GET/PATCH /api/settings/app` сохраняют пути и схемы `schemas/settings.py`; `ModuleService` использует те же `SettingsService` и `ServiceConfigService`.
- MCP `list_service_settings`, `get_service_settings`, `update_service_settings`, `test_service_connection` сохраняют имена и аргументы, помечаются в `docs/mcp.md` как совместимый алиас.
- Проверка модуля `POST /api/modules/{id}/test` использует сохранённые настройки; проверка с непроверенными значениями остаётся в старом `POST /api/settings/services/{service}/test`.

## 3. Capability-роутинг

Маршрут capability — модули с этой capability, отсортированные по `(priority, id)` (`manifests_for_capability`), после фильтра по активным (`enabled` и `configured`):

| Capability | Маршрут (порядок) | Стратегия | Потребители |
|---|---|---|---|
| `serp` | `serpapi` | single | `RunService._stage_serp` |
| `demand` | `semrush` → `keysso` → `serpapi` | combine | `RunService._stage_demand` |
| `related` | `semrush` → `keysso` → `serpapi` | combine | похожие запросы в стадии demand |
| `questions` | `semrush` → `keysso` → `serpapi` | combine | вопросы в стадии demand |
| `keywords` | `semrush` → `keysso` | combine | `_stage_competitors`, авто-ключи |
| `competitors` | `semrush` → `keysso` | combine | автопоиск конкурентов |
| `llm` | `llm` | single | `_recommend`, `RecommendationService`, `ContentBriefService` |

Правила:

- `single`: вызывается первый активный модуль маршрута; при ошибке провайдера, активном cooldown или пустом результате — следующий.
- `combine`: вызываются все активные модули маршрута; ошибка одного не прерывает остальные, результаты объединяются существующими функциями (`merge_domain_keywords`, `demand_from_keywords`). Внутри `demand` сохраняется текущий фолбэк вопросов: при недоступном SemRush вопросы берутся из `similar_keys` Keys.so.
- Пустой маршрут — capability недоступна: стадия не выполняется, источники получают статус `disabled`, прогон не становится ошибкой (`_run_status` игнорирует `disabled`), `degradation` перечисляет потерянные метрики.
- Выключенный модуль исключается до стадии: `ConfiguredProviderFactory.build` не создаёт адаптер, маршрут не содержит модуль, `_cooldown_skip`/`_trip_cooldowns` для него не вызываются, таймауты стадии не ждут его ответа. Источник получает статус `disabled`, `duration_ms = null`. Сохранённый ключ выключенного модуля не участвует ни в запуске, ни в проверке `ensure_sources_configured`.
- `ProviderSet` сохраняет поля адаптеров, но они заполняются только для активных модулей; добавляются `active_modules: frozenset[str]` и `routes: Mapping[str, tuple[str, ...]]`. Стадии и сервисы спрашивают маршрут, а не `providers.semrush is not None`.
- Cooldown ключуется id модуля (`serpapi`, `keysso`, `semrush`); для выключенного модуля не читается и не пишется. Активный cooldown включённого модуля по-прежнему пропускает его стадию (`CooldownActive`) и попадает в статус.
- `degradation.py`: `SOURCE_TITLES` и `LOST_METRICS` ведутся по модулям; `disabled` уже в `DEGRADED_STATUSES`. Выключенный модуль даёт запись `disabled` и потерянные метрики, но не ошибку.

## 4. API и MCP модулей

Эндпоинты `backend/research_panel/api/modules.py` (роутер с префиксом `/modules`, под `/api`):

| Метод и путь | Назначение | Ответ |
|---|---|---|
| `GET /api/modules` | все модули в стабильном порядке `MANIFESTS` | `200 ModuleListRead.items: ModuleRead[]` |
| `GET /api/modules/{id}` | один модуль | `200 ModuleRead`; `404 not_found` |
| `PATCH /api/modules/{id}` | включение и настройки | `200 ModuleRead`; `404`, `422 validation_failed` |
| `POST /api/modules/{id}/test` | проверка подключения | `200 ModuleTestRead`; `404`, `422` |

`ModuleRead`: `id`, `name`, `description`, `capabilities`, `priority`, `enabled`, `configured`, `state` (`ok`/`paused`/`unconfigured`/`error`), `settings` — поля `ModuleSettingRead` (`key`, `label`, `type`, `value`, `masked`, `default`, `required`, `hint`, `options`; у секрета `value = null`, `masked` — маска), `last_check`, `cooldown_until`.

`PATCH` принимает `ModuleUpdate`: `{ "enabled": bool, "settings": { "<key>": value } }`; поля необязательны, лишние запрещены (`extra=forbid`). `enabled: null` — `422`. Ключ, которого нет в manifest модуля, неверный тип или значение вне `options` — `422 validation_failed`. Секретные значения шифруются, в ответе только маска; `null` в `settings` сбрасывает значение (`api_key` — удаляет ключ, `base_url`/`model` — возврат к дефолту manifest, `proxy_url` — очистка). Изменение пишет `audit_log` с действием `settings.service.update`, `actor` и `triggered_by`.

`POST /test` проверяет сохранённые настройки, работает и для выключенного модуля, сохраняет результат в `extra.last_check` и пишет аудит `settings.service.test`. Ответ `ModuleTestRead`: `status` (`ok`/`warning`/`error`), `message`, `latency_ms`; причина отказа — в `message`.

MCP (`mcp-server/research_panel_mcp/tools/modules.py`):

- `list_modules()` → `{items: [...]}`;
- `get_module(module)` → `ModuleRead`;
- `update_module(module, enabled=None, settings=None)` → `ModuleRead`, аудит `settings.service.update` с `actor=mcp`, `triggered_by=mcp`;
- `test_module(module)` → `ModuleTestRead`, аудит `settings.service.test`.

Неизвестный модуль — `not_found`, невалидные поля — `validation_failed`, прочее — `internal`. Секреты не логируются и не возвращаются.

## 5. Автопоиск через SemRush и авто-ключи

### 5.1 Режимы запуска

`POST /api/projects/{id}/competitors/discover` и MCP `discover_competitors(project_id, wait, timeout_seconds, mode="combined", query=None, include_keywords=True)`:

- `mode = combined` (по умолчанию) — текущие сигналы: снимок/SerpAPI, Keys.so `concurents`, SemRush `domain_organic_organic`, плюс новый сигнал SemRush по запросу. Требуется `site_url`, как сейчас.
- `mode = semrush` — только сигналы SemRush по ВЧ-запросу (`phrase_organic`) и `domain_organic_organic`, если `site_url` задан. `site_url` не обязателен; запрос берётся из `query`, иначе главный запрос проекта.
- `mode = semrush` при выключенном или ненастроенном модуле `semrush` отклоняется до создания запуска: `422 validation_failed`, код `module_not_available`.
- `409 discovery_in_progress` с `details.discovery_id` сохраняется.

### 5.2 Сигнал SemRush по запросу

В `providers/semrush.py` добавляется `phrase_organic(phrase, *, database, limit=100)`: отчёт SemRush `type=phrase_organic` (колонки `Po` — позиция, `Ur` — URL, `Dn` — домен), ставка расхода `phrase_organic` = 1, кэш 6 часов как у остальных ответов. Запросы для сигнала: `query` или главный запрос проекта; в режиме `combined` дополнительно до `competitor_serp_keywords` (20) ключей проекта по объёму — та же выборка `_select_keywords`, что у SerpAPI-сигнала. Домены нормализуются `extract_domain`, нижний регистр, без `www.`.

Исключения до скоринга — те же: категории из настроек, `extra_features.competitor_exclude_domains`, собственный домен и поддомены, уже известные конкуренты, отклонённые кандидаты, эвристика «портал» при доступных данных. Домены сортируются по лучшей позиции и числу попаданий в топ-10; в сигнал берётся не больше 50 лучших (`SEMRUSH_QUERY_CANDIDATES_LIMIT`) — это «найденные конкуренты».

### 5.3 Скоринг и кандидаты

Используется существующий `score_candidate` (`services/competitor_discovery.py`): `0.45*serp_freq + 0.25*min(theme/50,1) + 0.15*min(Np/20,1) + 0.15*position_norm`, веса отсутствующих сигналов перераспределяются пропорционально. Для сигнала по запросу `serp_freq` — доля запросов, где домен в топ-10; `position_norm` — нормированная лучшая позиция; `theme` — из Keys.so (`competitors`), только в `combined`; `Np` — из `domain_organic_organic`/`domain_organic`, когда они доступны. У кандидата сохраняются `signals` (позиции, источники) и `reason` на русском.

### 5.4 Автодобавление

Кандидат добавляется автоматически при выполнении всех условий:

- `score >= competitor_autoadd_threshold` (по умолчанию 0.5);
- в `combined` — подтверждён эффективным числом источников (`competitor_min_sources`, по умолчанию 2, с учётом калибровки `competitor_calibration`), как сейчас; в `semrush` — найден в топ-10 хотя бы одного запроса (один источник допускается);
- в проекте меньше `MAX_COMPETITORS` (30) валидных конкурентов.

Автодобавленный конкурент получает `source=auto`, `score`, `best_url`, `discovered_at`. Достигшие порога сверх лимита и остальные найденные домены сохраняются кандидатами `pending`; отклонённые не предлагаются повторно. Конкуренты `manual` не удаляются и не перезаписываются.

### 5.5 Авто-ключи

Стадия выполняется в том же воркере после стадии конкурентов при `include_keywords=true`:

1. `remaining = MAX_QUERIES_PER_PROJECT (200) − текущее число запросов`. При `remaining = 0` стадия пропускается без запросов: `source_statuses.keywords.status = "skipped"`, причина `limit_reached`.
2. Домены — все валидные конкуренты проекта (не более 30), порядок: `score` по убыванию, затем `id`. Для каждого вызывается `domain_organic(domain, database, limit=KEYWORDS_PER_DOMAIN)` по маршруту `keywords` (SemRush, при отказе — Keys.so `organic_keywords`). Ответы кэшируются 6 часов, расход идёт через `SpendMeter`.
3. Ключи нормализуются (обрезка, схлопывание пробелов, длина не более `MAX_QUERY_LENGTH` = 300), пустые отбрасываются. Дедупликация case-insensitive (`rules.dedupe_casefold`): с существующими запросами проекта и внутри выборки; дубли считаются в `duplicates`.
4. Сортировка: суммарная частотность по конкурентам по убыванию (0, если частотность неизвестна), число доменов по убыванию, текст по возрастанию. Берутся первые `remaining`, остальные — `skipped_limit`.
5. Запись идёт через `QueryService.add_queries` с `actor` запуска; главный запрос не меняется, если он уже задан; пишется `query.add` в аудит. Строка проекта блокируется на время записи, уникальный индекс `uq_key_queries_project_id_text_lower` — последний рубеж против дублей.
6. Результат: `stats.keywords = {status, domains, requests, candidates, added, duplicates, skipped_limit, skipped_invalid}`, `source_statuses.keywords = {status, items, error}`. Ошибка стадии не откатывает конкурентов: запуск получает статус `partial` с ошибкой стадии.

### 5.6 Повторный запуск и дедупликация

Перед созданием кандидата домен проверяется по реестру конкурентов проекта, а также по кандидатам со статусами `pending`, `auto_added`, `rejected`. Повторный запуск по тому же запросу не создаёт ни конкурентов, ни запросов: `auto_added = 0`, `keywords.added = 0`, счётчики `duplicates`/`suggestions` отражают пропуски. Запуск завершается успешно.

### 5.7 Отказ и отключение модулей

- SemRush выключен: сигналы `semrush` и `semrush_query` получают статус `disabled` и не вызываются (ни запросов, ни ожидания, ни cooldown); `combined`-поиск работает на SerpAPI и Keys.so, запуск не падает; стадия ключей уходит в `skipped`/`disabled`.
- SemRush включён, но ответил ошибкой: в `combined` остальные сигналы продолжают работу, запуск `partial`; в `semrush` запуск `partial` или `error`, если данных нет ни по одному сигналу. Ошибки `phrase_organic` не кэшируются.
- В прогоне ресерча SemRush может отсутствовать в маршрутах `demand` и `keywords`: прогон идёт по SerpAPI и Keys.so, статус `success`/`partial` не хуже, чем при ошибке SemRush; `degradation` показывает `semrush` как `disabled` с потерянными метриками (`kd`, `traffic`, `google_volume`, `questions`).

### 5.8 Ответ API и MCP

`CompetitorDiscoveryRead` получает `mode`, в `stats` — `keywords`. `source_statuses` дополняется ключами `semrush_query` и `keywords`; существующие ключи `serpapi`, `keysso`, `semrush` сохраняются. MCP `get_competitor_discovery` и `accept_competitor_candidates` не меняют контракт.

## 6. Интерфейс

### 6.1 Навигация

- `frontend/src/components/layout/sidebar.tsx` — рейл 57 px (`variant="rail"`) и нижняя иконко-панель (`variant="bottom"`) на ширине меньше 768 px; только иконки lucide (`strokeWidth` 1.5–2), активный пункт — белая плитка с тёмной иконкой, `aria-label` и `aria-current="page"`. `app-shell.tsx` резервирует 57 px под рейл. В список пунктов добавляется «Модули» (`/modules`); Overview — это страница Workspace (`/`).
- Шапка `topbar.tsx` компактная, не выше 48 px: заголовок страницы, выбор проекта, действия.
- Горизонтальные вкладки вместо рейла для разделов приложения не используются. Провайдерские вкладки из `pages/settings.tsx` убираются; `/settings?tab=serpapi|keysso|semrush|llm` перенаправляет на `/modules?module=<id>`. В «Настройках» остаются глобальные параметры: пороги автопоиска, исключения, расходы, retention.

### 6.2 Раздел «Модули»

- `pages/modules.tsx`, компоненты `components/modules/`: список модулей (`GET /api/modules`), карточка модуля с названием, описанием, capabilities, состоянием (`ok`/`paused`/`unconfigured`/`error`), `last_check`/`cooldown_until` и переключателем; выбор модуля — параметр `?module=<id>`.
- Настройки показываются только для выбранного включённого модуля: форма строится из `settings` manifest (react-hook-form + zod, схема собирается из `type`, `required`, `options`). Выключенный модуль показывает описание и действие «Включить», полей формы нет.
- Секретные поля: пустое поле с маской и подсказкой «задан/не задан», кнопки «Изменить ключ» и «Очистить» (отправка `null`). Кнопки «Сохранить» (`PATCH` с `enabled`/`settings`) и «Проверить» (`POST /test`, только сохранённые настройки). Ошибки валидации показываются у поля.

### 6.3 Страница «Конкуренты»

- Кнопка «Найти конкурентов и ключи» запускает `POST .../discover` с `mode` (пилюли «Все источники» / «SemRush по запросу») и полем запроса для режима SemRush; опрашивается статус запуска.
- Результат: найдено, добавлено, предложено, исключено; ключи — добавлено, дублей, пропущено по лимиту; статусы сигналов `serpapi`, `keysso`, `semrush`, `semrush_query`, `keywords`; сообщения лимитов 30 и 200; список кандидатов с `score`, `source`, `reason` и действиями «Принять»/«Отклонить» сохраняется.
- Ошибки `409`, `422 module_not_available`, ошибки источников показываются текстом без потери списка.

### 6.4 Визуальная система

Токены в `frontend/src/index.css` и `tailwind.config.ts`; компоненты используют только семантические классы:

| Токен | Значение |
|---|---|
| `--bg` | `#080808` — фон страницы и рейла |
| `--surface` | `#111113` — приподнятая поверхность, шапка |
| `--surface-2` | `#18191B` — карточка |
| `--border`, `--border-strong` | `#242426`, `#2A2A2C` |
| `--control`, `--control-border` | `#161618`, `#2A2A2C` |
| `--text` | `#FFFFFF` — основной текст |
| `--subtle` | `#7D7D7E` — подписи 8–10 px на `#080808`/`#111113` |
| `--muted` | `#9A9A9B` — подписи и вторичный текст на приподнятых поверхностях |
| `--blue`, `--green`, `--orange`, `--yellow`, `--lavender` | `#68A0F8`, `#48C880`, `#FF812E`, `#F0C020`, `#B898F8` — точечные акценты |
| `--red` | `#FF4040` — только ошибки и негативные дельты |
| `--radius-card` | `16px` |

Акценты точечные: статусы, дельты, серии графиков, индикаторы. Карточки — радиус 16 px, рамка 1 px `#242426`, без теней. Кнопки и контролы — пилюли и круги с рамкой `#2A2A2C` на `#161618`; выбранное состояние — белая заливка с тёмным содержимым. Градиентные кнопки, тени, эмодзи, стандартные нативные контролы без оформления и светлая тема запрещены.

Типографика — только Inter: заголовки карточек 13–14 px / 500–600, метрики 30–34 px / 500 с табличными цифрами, подписи 8–10 px. Иконки — только lucide, толщина 1.5–2 px. Графики (recharts) — тонкие оси, подписи 9–11 px, серии из акцентов, значения и легенда не только цветом.

### 6.5 Адаптив и доступность

- Точки 360 / 768 / 1024 / 1440: на 360 одна колонка и нижняя панель; от 768 рейл слева и две колонки; от 1024 три колонки; на 1440 контент ограничен по ширине. Горизонтального скролла нет, таблицы на мобильном превращаются в карточки или прокручиваются внутри контейнера.
- WCAG 2.2 AA: контраст текста не ниже 4.5:1 (крупного — 3:1), видимый `focus-visible` (2 px, `#68A0F8`, на белой заливке — `#080808`), полная навигация с клавиатуры, skip-link, `aria-current` у активного пункта, подписи полей и `aria-describedby` у ошибок, `aria-live` у результата проверки, цели не меньше 44×44 px, `prefers-reduced-motion` отключает переходы. На приподнятых поверхностях подписи используют `--muted` `#9A9A9B`: `#7D7D7E` на `#18191B` даёт около 4.3:1 и не проходит AA.

### 6.6 Страницы

Пересобираются все: Overview (`/`), «Конкуренты», «Поиск», «Мониторинг», «Модули», «Настройки», «Вход», 404. Overview показывает карточки и графики только из существующих данных API (проекты, запросы, конкуренты, прогоны, мониторинг, модули); при отсутствии данных — пустое состояние, а не ноль.

## 7. Риски и Trade-offs

- Реестр модулей в коде: новый модуль требует релиза и миграции enum. Взамен нет произвольного кода из конфигурации и проще тестировать.
- 50 найденных доменов против 30 валидных конкурентов: лимит `MAX_COMPETITORS` не меняется, лишние остаются предложениями. Пользователь видит, сколько добавлено и сколько ждёт решения.
- Режим `semrush` допускает автодобавление по одному источнику. Риск ложных конкурентов снижают порог `competitor_autoadd_threshold`, топ-10 и исключения.
- Авто-ключи запрашивают `domain_organic` до 30 раз за запуск. Кэш 6 часов и `SpendMeter` ограничивают расход; при заполненных 200 запросах запросов нет.
- Дедупликация опирается на блокировку строки проекта и уникальный индекс; конкурентная ручная вставка во время автопоиска может создать кандидата-дубль до проверки реестра.
- Парный API настроек сервисов и API модулей увеличивает поверхность кода; оба работают с одной таблицей и одним `SettingsService`.
- Низкие подписи 8–10 px читаемы, но требуют проверки на реальных экранах; контраст на приподнятых поверхностях исправлен токеном `--muted`.
- Выключенный модуль получает состояние `paused` и статус источника `disabled`, а не ошибку: прогон может быть `success`, а не `partial`. Отсутствующие метрики видны в `degradation`.
- Старая проверка `test_service_connection` умеет проверять непроверенные значения, новая `test_module` — только сохранённые. Это сужает сценарий «проверить до сохранения» в разделе «Модули».

## 8. Migration Plan

1. Миграция `0009_provider_modules` (расширяющая: `competitor_discoveries.mode`), без переноса данных.
2. Пакет `modules/` (`manifest.py`, `service.py`, `ModuleService`) и `ServiceConfigService` на manifest; старые API настроек не меняются.
3. `ConfiguredProviderFactory` и стадии ресерча, `recommendation.py`, `brief.py` переходят на capability-маршруты; выключенные модули не создаются; тесты фиксируют `disabled` без cooldown и ожиданий.
4. SemRush `phrase_organic`, режимы автопоиска, сигнал по запросу, авто-ключи, параметры API и MCP.
5. Раздел «Модули» и перенаправление старых вкладок; API `modules_*` и MCP-инструменты уже описаны в `schemas/modules.py` и `api/modules.py`.
6. Фронтенд: токены, рейл, модули, конкуренты, редизайн страниц.
7. Документация: корневые `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`, `docs/modules.md`, обновления `docs/providers.md`, `docs/mcp.md`, `docs/operations.md`, `docs/roadmap.md`, `README.md`.

Откат: код возвращается к предыдущему коммиту; колонка `mode` имеет значение по умолчанию и старым кодом не читается, downgrade допустим. Существующие проекты, конкуренты, запросы и настройки сервисов не мигрируются.

## 9. Открытые вопросы и принятые ответы

- **50 найденных или 30 добавленных.** В запросе пользователя — «50 найденных», в коде — лимит `MAX_COMPETITORS = 30`. **Ответ:** сигнал SemRush по запросу отдаёт до 50 доменов; в реестр автоматически добавляется не более 30 валидных, остальные остаются кандидатами `pending`.
- **Контраст подписей.** **Ответ:** `#7D7D7E` (`--subtle`) на `#080808`/`#111113`, `#9A9A9B` (`--muted`) на `#18191B`/`#161618` (см. 6.4). Отклонение от буквального `#7D7D7E` на приподнятых поверхностях вызвано WCAG AA.
- **Где «вкладка Модули».** Горизонтальные вкладки вместо рейла запрещены. **Ответ:** отдельный маршрут `/modules` в рейле; провайдерские вкладки настроек удалены.
- **Настройки модулей при выключенном модуле.** **Ответ:** форма скрыта, доступно только включение; просмотр и правка — после включения.
- **Подтверждение двумя источниками в режиме `semrush`.** **Ответ:** не применяется; критерий — топ-10 хотя бы одного запроса и порог `score`.
- **Ключи только новых конкурентов или всех.** **Ответ:** всех валидных конкурентов проекта (до 30), повторный запуск отсекается дедупликацией и лимитом 200.
- **Сохранение структуры `service_settings`.** **Ответ:** таблица не меняется; option-ключи и last_check живут в `extra`, миграция добавляет только `competitor_discoveries.mode`.
- **Старые инструменты настроек сервисов.** **Ответ:** остаются как совместимый алиас; аудит — существующие `settings.service.update` и `settings.service.test`.
