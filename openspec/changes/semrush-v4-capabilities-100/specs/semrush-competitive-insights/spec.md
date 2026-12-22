# Spec Delta: semrush-competitive-insights (#100)

Статус: **предложено.** Возможности 1–5 модуля semrush: метрики текущих отчётов, массовые метрики ключей, обзор домена и история, backlinks overview, SERP-фичи/PAA/AI Overview.

## ADDED Requirements

### Requirement: Дополнительные метрики текущих отчётов

Система SHALL сохранять и передавать в снимок, анализ, бриф и рекомендацию дополнительные метрики, которые v4 возвращает в текущих отчётах: `intents` (список), `difficulty`/Kd, `position_previous`/`position_change` (прошлые позиции), `traffic`, `serp_features` (включая факт PAA и AI Overview) и `trends` (динамика спроса). Получение этих метрик MUST NOT увеличивать число запросов и расход units относительно вызова отчёта. Отсутствие поля в ответе (в том числе в v3-режиме) MUST давать `null`/пустой список, не ошибку и не деградацию.

#### Scenario: Метрики в снимке и анализе
- **WHEN** прогон выполнен в v4-режиме и SemRush вернул расширенные поля
- **THEN** `snapshot.data` содержит их в ключах спроса/доменов, `GET /api/runs/{run_id}/analysis` и MCP `get_run_analysis` показывают их в `keywords`/`serp_patterns` (`serp_features`, `paa_present`, `ai_overview_present`), а бриф и рекомендация включают их в контекст

#### Scenario: Метрики не пришли
- **WHEN** SemRush работает в v3-режиме или v4 не отдал часть полей
- **THEN** соответствующие поля равны `null`/`[]`, анализ и бриф строятся как раньше, источник не считается упавшим, лишние запросы не выполняются

### Requirement: Массовые метрики ключей

Система SHALL предоставлять массовый запрос метрик ключей проекта через `POST /api/projects/{project_id}/semrush/keyword-metrics` и MCP `get_keyword_metrics`, используя `/apis/v4/keywords/v1/metrics` (20 units за запрос). Ключи MUST отбираться из запросов проекта (`query_ids` или все запросы, не более `MAX_QUERIES_PER_PROJECT = 200`) и/или явного списка `keywords`, нормализоваться и дедуплицироваться без учёта регистра, резаться на батчи не более 100 ключей. Ответ MUST содержать `items` с `keyword`, `search_volume`, `cpc`, `keyword_difficulty`, `competitive_density`, `intents`, `trends`, `serp_features`; результаты MUST сохраняться в `keyword_metrics` и использоваться в приоритизации и брифах без новых запросов. Режим `dry_run=true` MUST NOT обращаться к провайдеру и возвращать число ключей, батчей и `estimated_units`.

#### Scenario: Метрики по запросам проекта
- **WHEN** вызывается `get_keyword_metrics(project_id)` без `keywords`/`query_ids`
- **THEN** берутся все запросы проекта (до 200), они батчируются по 100, выполняется 1–2 запроса v4, списываются 20 units за каждый батч, строки пишутся в `keyword_metrics`, ответ содержит `items`, `requests`, `fetched_at`

#### Scenario: Dry-run
- **WHEN** вызван `get_keyword_metrics(..., dry_run=true)` или REST с `dry_run: true`
- **THEN** провайдер не вызывается, units не списываются, возвращаются `dry_run=true`, число ключей/батчей и `estimated_units = 20 × батчи`

#### Scenario: Повтор без расхода
- **WHEN** метрики запрошены повторно с `refresh=false` в пределах TTL и сохранённые строки свежие
- **THEN** ответ собирается из `keyword_metrics`/кэша, сетевого запроса нет, units не списываются; с `refresh=true` запрос выполняется заново и тарифицируется

#### Scenario: Ограничения и ошибки
- **WHEN** передан `query_ids` чужого проекта/несуществующий, пустой набор при пустом проекте, больше 200 уникальных ключей или неверный `month`
- **THEN** возвращается `422 validation_failed`, провайдер не вызывается; при выключенном модуле — `module_not_available`; при ошибке провайдера — `502 provider_error`

#### Scenario: Метрики в приоритизации и брифе
- **WHEN** для ключей уже есть строки `keyword_metrics`
- **THEN** анализ и бриф используют `keyword_difficulty`/`intents`/`trends` из сохранённых строк (в пределах существующих правил приоритета), не вызывая SemRush дополнительно

### Requirement: Обзор домена конкурента и история

Система SHALL предоставлять обзор домена через `GET /api/projects/{project_id}/semrush/domains/{domain}/overview` и MCP `get_domain_overview`, используя `/apis/v4/domain-analytics/v1/domain-summaries/monthly` (10 units за запрос) и `/apis/v4/domain-analytics/v1/trend/monthly` (10 units за строку). Домен по умолчанию — `site_domain` проекта; `domain` MUST нормализоваться; при отсутствии домена MUST возвращаться `422 validation_failed`. Ответ MUST содержать `latest` (`month`, `rank`, `organic_positions`, `organic_traffic`, `positions_top3`, `positions_top4_10`, `positions_top11_20`, `new_keywords`, `lost_keywords`, `branded_traffic`) и `history` по месяцам; глубина `months` — 1..24 (по умолчанию 12). Данные MUST сохраняться в `domain_metrics_monthly`, повторный ответ в пределах TTL MUST браться из сохранённых данных без units, `refresh=true` MUST обновлять. Обзор MUST использоваться в карточке конкурента и контексте рекомендации/брифа при наличии сохранённых строк.

#### Scenario: Обзор домена конкурента
- **WHEN** вызван `get_domain_overview(project_id, domain="competitor.ru", months=6)`
- **THEN** возвращаются `latest` с полями обзора и `history` до 6 месяцев по возрастанию, строки пишутся в `domain_metrics_monthly`, в ответе есть `fetched_at` и `source`

#### Scenario: Свой домен по умолчанию
- **WHEN** `domain` не передан и у проекта задан `site_url`
- **THEN** обзор запрашивается и сохраняется для домена из `site_url`; если `site_url` пуст — `422 validation_failed` без вызова провайдера

#### Scenario: История и частичный отказ
- **WHEN** сводка домена получена, а `trend/monthly` вернул ошибку
- **THEN** ответ содержит `latest` и доступные сохранённые месяцы, `warnings` с ошибкой истории, `partial`-признак; полный отказ обоих запросов даёт `502 provider_error`

#### Scenario: Кэш и refresh
- **WHEN** обзор запрошен повторно с `refresh=false` при свежих строках, затем с `refresh=true`
- **THEN** первый вызов не делает сетевых запросов и не тратит units; второй обращается к провайдеру, списывает 10 units за сводку и 10 за каждую новую строку истории и обновляет `fetched_at`

#### Scenario: Выключенный модуль
- **WHEN** модуль `semrush` выключен или не настроен
- **THEN** вызов даёт `422 module_not_available` без сетевого запроса; карточка конкурента и анализ продолжают работать на ранее сохранённых данных проекта

### Requirement: Backlinks overview и сигнал авторитета

Система SHALL предоставлять обзор обратных ссылок через `GET /api/projects/{project_id}/semrush/domains/{domain}/backlinks` и MCP `get_domain_backlinks`, используя `/apis/v4/backlinks/v1/overview` (45 units за запрос). Ответ MUST содержать `score`, `backlinks_count`, `domains_count`, `follows`, `nofollows`, `new_backlinks`, `lost_backlinks`, `fetched_at`; результат MUST сохраняться в `domain_backlinks` и браться из сохранённых данных при `refresh=false` в пределах TTL. В автопоиске (`services/competitor_discovery_service.py`) обзор MUST запрашиваться не более чем для 10 лучших кандидатов по первому скорингу при активном модуле; сигнал `authority = min(score/100, 1)` MUST участвовать в `score_candidate` с весом 0.10, перераспределяемым пропорционально только между присутствующими сигналами. Без сигнала формула и баллы MUST оставаться прежними. Ошибка backlinks MUST NOT отменять автопоиск: источник получает статус ошибки в `source_statuses`, остальные сигналы и кандидаты сохраняются. Сохранённые данные MUST попадать в снимок, рекомендацию и бриф.

#### Scenario: Обзор бэклинков
- **WHEN** вызван `get_domain_backlinks(project_id, domain="competitor.ru")`
- **THEN** возвращаются поля обзора и `fetched_at`, выполняется один запрос v4 с расходом 45 units (если не из кэша), строка пишется в `domain_backlinks`

#### Scenario: Скоринг с авторитетом
- **WHEN** автопоиск в режиме `combined`/`semrush` нашёл кандидата, для него получен `score` бэклинков и модуль активен
- **THEN** в `signals` кандидата есть `backlinks_score`/`backlinks_domains`, балл считается с компонентой `authority` и весом 0.10; остальные веса перераспределены пропорционально; в `reason` есть упоминание авторитета

#### Scenario: Скоринг без авторитета
- **WHEN** модуль выключен, сигнал не получен или кандидат вне первых 10
- **THEN** `score_candidate` вызывается без `authority`, баллы и автодобавление совпадают с прежним поведением; `semrush_backlinks` имеет статус `disabled`/`skipped`/`empty`/`error`, автопоиск не падает

#### Scenario: Контекст рекомендации и брифа
- **WHEN** в проекте есть сохранённые `domain_backlinks`/`domain_metrics_monthly` для доменов конкурентов
- **THEN** снимок получает их значения при сборе конкурентов (чтение БД без provider-вызовов), рекомендация и бриф видят авторитет, число доменов и трафик конкурентов; при отсутствии данных блок отсутствует

#### Scenario: Ошибка и отключение
- **WHEN** v4 вернул ошибку на backlinks или модуль выключен
- **THEN** SemRush-эндпоинт отвечает `provider_error`/`module_not_available`, а автопоиск продолжает работу на остальных сигналах; кэш/лимиты/cooldown действуют по общим правилам модуля

### Requirement: SERP-фичи, PAA и AI Overview

Система SHALL предоставлять детальную выдачу и SERP-фичи через `GET /api/projects/{project_id}/semrush/serp` и MCP `get_serp_features`, используя `/apis/v4/keywords/organic-search/serp-results/monthly` (20 units за строку). Ключ по умолчанию — главный запрос проекта; `limit` — 1..100 (по умолчанию 10) для контроля расхода. Ответ MUST содержать `keyword`, строки `results` (`position`, `domain`, `url`, `traffic`, `keyword_serp_features`, `serp_feature`) и признаки `paa_present`, `ai_overview_present`; результат MUST сохраняться в `semrush_insights` (kind `serp_results`). Факт PAA/AI Overview из полей текущих отчётов (возможность 1) MUST попадать в `AnalysisSerpPatterns` без отдельного запроса; детальный список MUST использоваться в панели SERP анализа и в блоке SERP-фич брифа.

#### Scenario: SERP по главному запросу
- **WHEN** вызван `get_serp_features(project_id)` без `keyword`
- **THEN** используется главный запрос проекта, выполняется v4-запрос с `limit=10`, возвращаются `results`, `paa_present`, `ai_overview_present`, `fetched_at`; расход — 20 units × число строк

#### Scenario: Факт PAA/AI Overview без лишнего запроса
- **WHEN** прогон получил поля SERP-фич в текущих отчётах v4
- **THEN** `AnalysisSerpPatterns` и бриф содержат факт PAA/AI Overview и коды фич без вызова `serp-results`; пустой список фич даёт `false`/`null`, а не ошибку

#### Scenario: Лимит и валидация
- **WHEN** `limit` вне 1..100, неверный `month` или ключ не из запроса/пустой
- **THEN** возвращается `422 validation_failed`; провайдер не вызывается

#### Scenario: Кэш, ошибки, модуль
- **WHEN** тот же SERP запрошен повторно в пределах TTL, затем с `refresh=true`, либо модуль выключен/провайдер упал
- **THEN** повтор берётся из сохранённого/кэша без units, `refresh=true` обновляет и тарифицируется; выключенный модуль — `module_not_available`, ошибка провайдера — `provider_error`/cooldown по общим правилам

### Requirement: REST и MCP контракты, изоляция и секреты

Система SHALL предоставлять каждую из возможностей 1–5 через REST и MCP с одинаковыми правилами: авторизация администратора, Pydantic-схемы с описаниями, валидация параметров, коды ошибок `module_not_available`/`validation_failed`/`not_found`/`provider_error`, общий формат MCP-ошибок. Все инструменты MUST быть read-only, не писать аудит и не возвращать секреты. Вызовы SemRush MUST учитываться в расходах, уважать лимитер, cooldown и лимиты строк; при выключенном/недоступном SemRush остальные модули и эндпоинты MUST продолжать работать.

#### Scenario: Паритет REST и MCP
- **WHEN** вызывается REST-эндпоинт и соответствующий MCP-инструмент с одинаковыми параметрами на одном проекте
- **THEN** возвращаются одинаковые данные и одинаковые ошибки домена; аргументы MCP валидируются диапазонами, при нарушении — `validation_failed` в формате MCP

#### Scenario: Секреты и логи
- **WHEN** выполняются любые вызовы возможностей 1–5
- **THEN** ключи v3/v4 и прокси не появляются в ответах, ошибках, логах и кэш-ключах; в настройках только маска

#### Scenario: Изоляция модуля
- **WHEN** модуль `semrush` выключен или на cooldown, а вызваны остальные REST/MCP (проекты, запросы, конкуренты, прогоны, анализ, брифы, мониторинг, настройки, Keys.so/SerpAPI)
- **THEN** они работают как раньше; SemRush-эндпоинты/инструменты отвечают `module_not_available` (выключен) или `provider_error` с `cooldown` (пауза), сетевых вызовов нет

#### Scenario: 429 и лимиты
- **WHEN** v4 отвечает 429 после ретраев или документ превышает лимит расходов
- **THEN** SemRush-эндпоинт возвращает `provider_error` с кодом `rate_limit`/`spend_limit_exceeded` (429), cooldown ставится только для `spend_limit`/`auth`/`quota`; прогон при этом деградирует до `partial`, не отменяя другие источники
