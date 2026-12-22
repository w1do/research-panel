# Spec Delta: semrush-page-keyword-insights (#100)

Статус: **предложено.** Возможности 6–9 модуля semrush: Keyword Gap, Top pages, ключи URL и изменения позиций.

## ADDED Requirements

### Requirement: Keyword Gap

Система SHALL предоставлять сравнение ключей своего сайта с конкурентом через `GET /api/projects/{project_id}/semrush/gap` и MCP `get_keyword_gap`, используя `/apis/v4/domain-analytics/v1/keywords/gap/monthly` (20 units за строку). Свой домен MUST браться из `site_url` проекта; при его отсутствии MUST возвращаться `422 validation_failed`. Параметр `gap_type` MUST принимать `missing`, `weak`, `strong`, `common` и по умолчанию быть `missing` (в запрос уходят только выбранные типы, по умолчанию — только MISSING). Ответ MUST содержать строки с `keyword`, `gap_type`, `competitor_position`, `own_position`, `competitor_url`, `own_url`, `volume`, `keyword_difficulty`, `intents`. Лимит строк — 1..500 (по умолчанию 50), `offset` — пагинация, `month` — месяц, `refresh` — обновление, `dry_run` — оценка без запроса. Результат MUST сохраняться в `semrush_insights` (kind `gap`, subject — домен конкурента) и при наличии MUST обогащать разрывы анализа (`own_url`, `competitor_url`, `keyword_difficulty`, `intents`, `source`), не ослабляя существующие фильтры релевантности; `common` MUST NOT попадать в разрывы. Ошибка/выключение модуля и лимиты MUST следовать общим правилам.

#### Scenario: Gap только MISSING по умолчанию
- **WHEN** вызван `get_keyword_gap(project_id, competitor="competitor.ru")` без `gap_type`
- **THEN** в v4-запрос уходит фильтр MISSING, возвращаются только строки `gap_type="missing"`, каждая с позициями и URL обеих сторон, volume, Kd и интентами, если v4 их отдал

#### Scenario: Фильтр типов
- **WHEN** передан `gap_type=weak` (или `strong`/`common`)
- **THEN** запрашиваются и возвращаются только строки выбранного типа; `common` доступен в ответе, но в `RunAnalysis.gaps` не добавляется; недопустимое значение даёт `422 validation_failed`

#### Scenario: Нет своего сайта
- **WHEN** у проекта не задан `site_url` и вызывается gap
- **THEN** возвращается `422 validation_failed` с понятным сообщением, провайдер не вызывается

#### Scenario: Лимиты и dry-run
- **WHEN** `limit` вне 1..500, отрицательный `offset`, неверный `month`, либо `dry_run=true`
- **THEN** неверные параметры дают `422 validation_failed`; `dry_run=true` не вызывает провайдера и возвращает число запрошенных строк и оценочный расход `limit × 20`

#### Scenario: Gap в анализе, кластерах и быстрых победах
- **WHEN** для проекта сохранён gap-insight и запрошен анализ прогона
- **THEN** `RunAnalysis.gaps` содержит обогащённые строки (URL, Kd, интенты, `source="semrush_gap"`) и добавленные релевантные отсутствующие разрывы; кластеры получают целевые страницы из сохранённых pages/url-данных, если они есть; `quick_wins` строится по сохранённым изменениям; без insight-данных анализ остаётся прежним

#### Scenario: Кэш, ошибки, модуль
- **WHEN** gap запрошен повторно в пределах TTL, затем с `refresh=true`, либо модуль выключен/провайдер упал
- **THEN** повтор не тратит units, `refresh=true` обновляет и тарифицирует по строкам; выключенный модуль — `module_not_available`, ошибка провайдера — `provider_error`, при 429 прогон/вызов деградирует без отмены других источников

### Requirement: Top pages домена

Система SHALL предоставлять страницы домена через `GET /api/projects/{project_id}/semrush/domains/{domain}/pages` и MCP `get_domain_pages`, используя `/apis/v4/domain-analytics/v1/organic-search/pages/monthly` (10 units за строку). Домен по умолчанию — `site_domain` проекта; при отсутствии домена MUST возвращаться `422 validation_failed`; домен нормализуется. Ответ MUST содержать строки с `url`, `organic_positions`, `organic_traffic`, `traffic_percent`, `intent_breakdown`; лимит — 1..500 (по умолчанию 100), `offset`, `month`, `refresh`. Результат MUST сохраняться в `semrush_insights` (kind `pages`, subject — домен) и сопоставляться кластерам детерминированным правилом по токенам URL (до трёх страниц по убыванию трафика). Сохранённые страницы MUST попадать в `AnalysisCluster.target_pages` и блок существующих страниц брифа; повторный запрос без `refresh` MUST браться из сохранённых данных без units.

#### Scenario: Страницы домена
- **WHEN** вызван `get_domain_pages(project_id, domain="competitor.ru", limit=100)`
- **THEN** возвращаются страницы с `url`, числом позиций, трафиком, долей трафика и разбивкой по интентам, `fetched_at` и `domain`; выполняется запрос v4 с расходом 10 units × число строк (если не из кэша)

#### Scenario: Свой домен по умолчанию
- **WHEN** `domain` не передан
- **THEN** используется `site_domain` проекта; при отсутствии домена — `422 validation_failed`

#### Scenario: Сопоставление кластер → страница
- **WHEN** в проекте сохранены страницы домена и строится анализ
- **THEN** каждый кластер получает до трёх `target_pages` по правилу совпадения токенов URL (главный ключ или не менее двух токенов ключей кластера), отсортированных по `organic_traffic`; при отсутствии сохранённых страниц список пуст; правило воспроизводимо и не использует LLM

#### Scenario: Бриф и перелинковка
- **WHEN** формируется бриф по кластеру при наличии `target_pages`
- **THEN** промпт брифа содержит блок существующих страниц для перелинковки; при отсутствии данных блок отсутствует, бриф генерируется как раньше

#### Scenario: Кэш, лимиты, ошибки
- **WHEN** повторный запрос, `refresh=true`, превышение лимита/страницы или ошибка/выключенный модуль
- **THEN** повтор бесплатен, `refresh` тарифицирует, неверные `limit`/`offset` дают `validation_failed`, выключенный модуль — `module_not_available`, ошибка провайдера — `provider_error`/cooldown по правилам модуля

### Requirement: Ключи URL

Система SHALL предоставлять ключи конкретного URL через `GET /api/projects/{project_id}/semrush/url-keywords` и MCP `get_url_keywords`, используя `/apis/v4/domain-analytics/v1/organic-search/keywords/monthly` с `scope=PAGE` (10 units за строку). Параметр `url` MUST быть обязательным и нормализоваться; при пустом/невалидном URL — `422 validation_failed`. Ответ MUST содержать строки с `keyword`, `position`, `position_previous`, `volume`, `keyword_difficulty`, `intents`, `traffic`, `url`; лимит — 1..500 (по умолчанию 100), `offset`, `month`, `refresh`. Результат MUST сохраняться в `semrush_insights` (kind `url_keywords`, subject — нормализованный URL). Сохранённые ключи URL MUST использоваться в брифе при переданном `target_url` и при пересечении с кластером для признака возможной каннибализации. Повторный запрос без `refresh` MUST браться из сохранённых данных без units.

#### Scenario: Ключи URL
- **WHEN** вызван `get_url_keywords(project_id, url="https://example.ru/uslugi/okna/")`
- **THEN** выполняется запрос v4 с `scope=PAGE`, возвращаются строки с позицией, прошлой позицией, объёмом, Kd, интентами, трафиком и URL, ответ сохраняется с `fetched_at`

#### Scenario: Валидация URL
- **WHEN** `url` пуст, не является http(s)-адресом или домен не относится к проекту/конкурентам (если проверка домена включена)
- **THEN** возвращается `422 validation_failed`, провайдер не вызывается

#### Scenario: Бриф с target_url
- **WHEN** создаётся бриф с `target_url` и для URL есть сохранённые ключи
- **THEN** промпт брифа содержит текущие ключи и позиции этого URL; при отсутствии сохранённых ключей блок отсутствует, SemRush не вызывается фоновой генерацией

#### Scenario: Каннибализация
- **WHEN** сохранённые ключи URL пересекаются с ключами кластера
- **THEN** в данных кластера/URL появляется признак возможной каннибализации с перечнем пересекающихся ключей; без сохранённых ключей признак не выставляется

#### Scenario: Кэш, лимиты, ошибки
- **WHEN** повторный запрос, `refresh=true`, лимит строк, ошибка или выключенный модуль
- **THEN** повтор бесплатен, `refresh` тарифицирует по строкам, лимиты валидируются, выключенный модуль — `module_not_available`, ошибка провайдера — `provider_error`/cooldown

### Requirement: Изменения позиций

Система SHALL предоставлять изменения позиций через `GET /api/projects/{project_id}/semrush/changes` и MCP `get_position_changes`, используя `/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly` и `/pages/changes/monthly` (ставка 10 units за строку, параметризуется). Параметр `kind` MUST принимать `keywords`/`pages` (по умолчанию `keywords`), `change` — `new`, `lost`, `rise`, `fall` (без значения — все), `domain` — по умолчанию `site_domain`; без домена и при неверных значениях — `422 validation_failed`. Ответ MUST содержать `items` с `keyword` (или `url`), `position`, `position_previous`, `change` и сводку `summary` по типам; лимит — 1..500 (по умолчанию 100), `offset`, `month`, `refresh`. Результат MUST сохраняться в `semrush_insights` (kind `changes_keywords`/`changes_pages`, subject — домен). Изменения MUST использоваться для блока мониторинга и для `RunAnalysis.quick_wins` (позиции 8–20 с `rise`/`new`), не меняя существующий diff снимков. Повторный запрос без `refresh` MUST браться из сохранённых данных без units.

#### Scenario: Изменения по ключам
- **WHEN** вызван `get_position_changes(project_id, kind="keywords", change="rise")`
- **THEN** возвращаются только строки роста с текущей/прошлой позицией и URL при наличии, `summary` содержит счётчики по всем типам; запрос v4 тарифицируется 10 units за строку

#### Scenario: Изменения по страницам
- **WHEN** `kind="pages"`
- **THEN** используется `/pages/changes/monthly`, строки содержат `url`, `position`, `position_previous`, `change`, сводка и хранение аналогичны ключам

#### Scenario: Быстрые победы 8–20
- **WHEN** в проекте сохранены изменения по ключам и запрошен анализ прогона
- **THEN** `RunAnalysis.quick_wins` содержит до 20 ключей с `position` в 8..20 и `change` `rise`/`new`, отсортированных по частотности (при наличии), с позицией/прошлой позицией/URL; без сохранённых изменений список пуст; `get_run_analysis` и REST отдают секцию `quick_wins`

#### Scenario: Мониторинг
- **WHEN** открыта страница мониторинга и запрошен блок изменений SemRush
- **THEN** UI получает данные через `GET .../semrush/changes` (с кэшем), при выключенном модуле показывает `module_not_available` и не ломает существующий `get_monitoring_diff`; дефолтный diff снимков не изменён

#### Scenario: Кэш, фильтры и модуль
- **WHEN** повторный запрос, `refresh=true`, неверные `kind`/`change`/`limit`/`month`, ошибка или выключенный модуль
- **THEN** повтор бесплатен, `refresh` тарифицирует, неверные параметры — `422 validation_failed`, выключенный модуль — `module_not_available`, ошибка — `provider_error`/cooldown

### Requirement: Лимиты строк, пагинация и деградация

Система SHALL проверять `limit` и `offset` у возможностей 6–9 до вызова провайдера: нецелые/отрицательные значения и `limit` вне диапазона MUST давать `422 validation_failed`; `limit` MUST клампиться не более максимума отчёта (gap 500, pages 500, url-keywords 500, changes 500), а не тихо урезаться. Постраничные ответы MUST передавать `offset`/`limit` в v4; `total` MUST заполняться только если v4 вернул метаданные пагинации, иначе `null`. При выключенном/недоступном SemRush возможности 6–9 MUST отвечать `module_not_available`/`provider_error`, не затрагивая остальные модули, а анализ и мониторинг MUST продолжать работу на снимке и сохранённых данных.

#### Scenario: Недопустимый лимит
- **WHEN** передан `limit=0`, `limit=501`, отрицательный `offset` или строка вместо числа
- **THEN** возвращается `422 validation_failed`, сетевой вызов не выполняется

#### Scenario: Пагинация
- **WHEN** запрошены страницы с `limit=50, offset=50`
- **THEN** v4 получает соответствующие `limit`/`offset`, ответ содержит ровно возвращённые строки и `offset`/`limit`; `total` равен значению v4 или `null`

#### Scenario: Деградация без SemRush
- **WHEN** модуль `semrush` выключен, на cooldown или провайдер вернул 429/ошибку, а вызываются возможности 6–9 и остальные функции панели
- **THEN** возможности 6–9 возвращают `module_not_available`/`provider_error` (при 429 — без cooldown, при auth/quota/spend — cooldown), анализ/брифы/мониторинг продолжают работать на снимке и сохранённых данных, другие модули и эндпоинты не затронуты

#### Scenario: Частичный отказ
- **WHEN** v4 вернул часть данных или ошибку на одном из вызовов (например, сводка получена, история — нет)
- **THEN** ответ содержит полученные данные и `warnings`, без ложного успеха по отсутствующим полям; при полном отказе — `provider_error`, прогон при этом получает `partial`, а не `error` из-за одного метода

### Requirement: Хранение, миграция и очистка

Система SHALL хранить данные возможностей 2–9 в таблицах `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights`, создаваемых миграцией `0010_semrush_v4`, с уникальностью по проекту/субъекту/месяцу и каскадным удалением при удалении проекта. Свежий результат (в пределах TTL) MUST переиспользоваться без обращения к провайдеру; `refresh=true` MUST перезаписывать строку и обновлять `fetched_at`. Устаревшие строки MUST очищаться по `retention_days` согласованно с очисткой снимков. Миграция MUST быть обратимой (downgrade удаляет только новые таблицы) и не менять существующие таблицы, снимки, настройки и ключи.

#### Scenario: Миграция и откат
- **WHEN** выполнены `alembic upgrade head` и затем downgrade на копии БД
- **THEN** создаются четыре таблицы с индексами и уникальными ключами, существующие таблицы и данные не меняются; downgrade удаляет новые таблицы, `test_migrations.py` фиксирует head и ожидаемые таблицы

#### Scenario: Повтор и обновление
- **WHEN** результат сохранён и запрошен снова без `refresh`, затем с `refresh=true`
- **THEN** первый вызов не обращается к провайдеру и не тратит units, второй обновляет строку и `fetched_at`, расход учитывается

#### Scenario: Очистка
- **WHEN** проект удалён или `fetched_at` строк старше `retention_days`
- **THEN** строки удаляются каскадом проекта или задачей очистки; снимки и прогоны чистятся по прежним правилам
