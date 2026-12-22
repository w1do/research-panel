# Провайдеры

Панель использует четыре внешних сервиса: SerpAPI (выдача поиска), Keys.so (частотность и позиции), SemRush (аналитика) и LLM (OpenAI-совместимый API). Ключи и параметры хранятся в настройках сервисов (`update_service_settings` в MCP или UI). Секреты принимаются только на запись и возвращаются масками.

Реализация провайдеров: `backend/research_panel/providers/` (`serpapi.py`, `keysso.py`, `semrush.py`, `semrush_v4.py`, `llm.py`), общий HTTP-транспорт и ретраи — `providers/http.py`.

## Модули провайдеров

Провайдеры описаны манифестами в `backend/research_panel/modules/manifest.py` (`MANIFESTS`) и доступны через API `/api/modules` и MCP-инструменты `list_modules`, `get_module`, `update_module`, `test_module`. Полное описание реестра, состояний, маршрутов и добавления модуля — [docs/modules.md](modules.md). Манифест задаёт `id`, название, описание, роли `capabilities` (`serp`, `demand`, `keywords`, `competitors`, `related`, `questions`, `llm`), `priority` для порядка фолбэка внутри роли и схему настроек (`key`, `label`, `type`, `default`, `required`, `hint`, `options`, `write_only`). Значения по умолчанию `base_url` и модель LLM берутся из манифестов; `providers/*.py` и `services/service_config.py` читают их оттуда же.

Состояние модуля строится из таблицы `service_settings` (`enabled`, ключ, `extra` с `proxy_url` и `last_check`) и cooldown провайдера. В ответе модуль содержит `enabled`, `configured`, `state` (`ok`, `paused`, `unconfigured`, `error`), `last_check`, `cooldown_until` и настройки с масками секретов. `GET /api/modules` возвращает `{"items": [...]}`, `GET /api/modules/{id}` — один модуль, `PATCH /api/modules/{id}` принимает `enabled` и `settings` по схеме, `POST /api/modules/{id}/test` возвращает `status`, `message`, `latency_ms` и работает даже для выключенного модуля. Обновление и проверка пишутся в `audit_log` теми же действиями, что и настройки сервисов (`settings.service.update`, `settings.service.test`). Существующие `/api/settings/services/*` и инструменты настроек сохранены для совместимости.

Провайдеры для стадии ресерча выбираются по capability из манифестов: только включённые и настроенные модули в порядке `priority`. Выключенный модуль не вызывается и не тратит квоту, его источник получает статус `disabled`; остальные включённые модули той же роли продолжают работу, поэтому отказ одного источника не останавливает прогон. LLM для рекомендаций и брифов также создаётся через реестр модулей. При отсутствии ни одного включённого источника данных прогон возвращает `sources_not_configured`.

## Сводка

| Сервис | Назначение | Base URL по умолчанию | Проверка соединения |
|---|---|---|---|
| `serpapi` | органическая выдача, автодополнение | `https://serpapi.com` | `GET {base}/account.json` |
| `keysso` | частотность, позиции | `https://api.keys.so` | `GET {base}/limits/all` |
| `semrush` | аналитика | `https://api.semrush.com` | v3: `GET https://www.semrush.com/users/countapiunits.html?key=…` — остаток API units; v4: `GET {base}/apis/v4/domain-analytics/v1/meta/countries` с `Authorization: Apikey <key>` — ключ принят (`providers/semrush.py`, `providers/semrush_v4.py`). HTTP 448 или признаки блокировки → `geo_blocked`; ответ `ERROR 120/122` → `auth_failed`, `ERROR 130–135` → `quota_exceeded`; v4 HTTP 401/403 → `auth_failed`, квота → `quota_exceeded` |
| `llm` | генерация рекомендаций | `https://opencode.ai/inference/go/openai/v1` | для хоста `opencode.ai` — фиксированный `GET https://opencode.ai/inference/go/v1/usage`; для остальных хостов — `GET {base}/models` (`providers/llm.py`) |

Base URL переопределяется параметром `base_url` в `update_service_settings`; `reset_base_url=true` возвращает значение по умолчанию.

## Настройка

Через MCP (см. [docs/mcp.md](mcp.md)):

```text
update_service_settings(service="serpapi", api_key="<ключ>")
update_service_settings(service="llm", api_key="<ключ>", model="<модель>")
test_service_connection(service="serpapi")
```

Прокси для запросов провайдеров задаётся `proxy_url`; `clear_proxy_url=true` его удаляет. Прокси для загрузки страниц — отдельная настройка приложения `pages_proxy_url` (`update_app_settings`).

`enabled=false` отключает сервис без удаления ключа.

## Проверка соединения

`test_service_connection(service, ...)` возвращает `ok`, `warning` или `error` с кодом. Переданные в вызове `api_key`, `base_url`, `model`, `proxy_url` используются только для этой проверки и не сохраняются. Проверка обрывается по таймауту 20 секунд.

Коды (`CheckCode` в `backend/research_panel/providers/base.py`):

| Код | Статус | Значение |
|---|---|---|
| `not_configured` | `warning` | Ключ не задан; сетевой вызов не выполняется |
| `model_not_found` | `warning` | Модель LLM отсутствует в списке моделей сервиса |
| `auth_failed` | `error` | Ключ отклонён: HTTP 401 у всех; HTTP 403 у Keys.so (`providers/keysso.py`) и SemRush (`providers/semrush.py`) |
| `forbidden` | `error` | Доступ запрещён: у LLM HTTP 403 без признаков Cloudflare — «Нужна подписка OpenCode Go» (`providers/llm.py`) |
| `unavailable` (LLM) | `error` | HTTP 403 при блокировке Cloudflare (`providers/llm.py`) |
| `quota_exceeded` | `error` | Закончились запросы или лимит (SerpAPI: 402/429) |
| `unavailable` | `error` | Сервис недоступен, таймаут, rate limit |
| `geo_blocked` | `error` | Запрос заблокирован по географии |
| `invalid_response` | `error` | Неожиданный ответ сервиса |

Соответствие ошибок провайдера кодам — `code_for_provider_error` в `providers/base.py`.

Типовая последовательность после добавления ключа:

```text
test_service_connection(service="keysso")
list_llm_models()
update_service_settings(service="llm", model="<модель из списка>")
```

`list_llm_models()` работает только с настроенным ключом LLM: без него — `llm_not_configured`, при сбое апстрима — `provider_error`.

## Ошибки LLM при генерации

Генерация рекомендаций и брифов (`services/recommendation.py`, `services/brief.py`) вызывает `LlmProvider.complete()` (`providers/llm.py`). Сбой провайдера превращается в `ProviderError(kind, message, provider, status_code)` (`providers/base.py`) и сохраняется в записи рекомендации или брифа: `error` — текст вида `"{code}[ HTTP {status}]: {message}"`, `error_code` — код.

Код ошибки в `error_code` — атрибут `code` исключения, если он задан (как у `LlmModelNotFoundError`), иначе `ProviderKind.value` (функция `provider_error_code` в `services/recommendation.py`):

| HTTP-статус от OpenCode Go | `ProviderKind` → `error_code` | Сообщение |
|---|---|---|
| 401 | `auth` | Неверный ключ OpenCode Go |
| 403 с признаками Cloudflare | `unavailable` | Сообщение о блокировке Cloudflare |
| 403 без признаков Cloudflare | `auth` | Нужна подписка OpenCode Go |
| 400 без признаков сессии | `bad_request` | OpenCode Go отклонил запрос: ... |
| 400 с признаками отсутствия сессии | `bad_request` | Не удалось установить сессию OpenCode Go |
| 404 или ответ «модель не найдена» | `model_not_found` (класс `LlmModelNotFoundError`, атрибут `code`) | Модель {model} не найдена — подсказка `MODEL_HINT` |
| 429 | `rate_limit` | OpenCode Go ограничил частоту запросов, попробуйте позже |
| 5xx | `unavailable` | OpenCode Go недоступен (HTTP {status}) |
| Прочие статусы, отличные от 200 | `unavailable` | OpenCode Go вернул неожиданный статус {status} |
| Пустой или невалидный JSON в ответе | `invalid_response` | — |
| Ответ, не прошедший схему после repair-запроса | `invalid_response` (префикс `invalid_response: ...` в `error`) | — |

Источник: `_raise_for_status` в `providers/llm.py` и `complete()` в том же модуле.

### Повторы и repair-запрос

`LlmProvider.complete()` (`providers/llm.py`) повторяет вызов в рамках двух лимитов: `MAX_ATTEMPTS = 4` попытки и `RETRY_BUDGET = 600` секунд общего бюджета.

- Статусы из `RETRY_STATUSES` (408, 409, 425, 429, 500, 502, 503, 504, 529) повторяются в пределах бюджета.
- Ответ 400, не являющийся признаком отсутствия сессии, повторяется без `response_format`.
- `finish_reason = length` даёт компактный повтор с `COMPACT_MAX_TOKENS = 24000` и просьбой вернуть только JSON.
- Ответ, который не разбирается как JSON-объект или не проходит схему, получает повтор с системным напоминанием `STRICT_JSON_REMINDER`. Если схема не проходит, рекомендация и бриф используют `build_repair_prompt` при `ValidationError`.
- Исчерпание попыток или бюджета даёт `invalid_response` с текстом `Модель вернула ответ без корректного JSON (<причина>)`.

### Два пространства кодов

В документации и API встречаются два разных набора кодов:

- **`CheckCode`** (`providers/base.py`, функция `code_for_provider_error`) — коды проверки соединения из раздела «Проверка соединения» выше: `auth_failed`, `forbidden`, `quota_exceeded`, `unavailable`, `geo_blocked`, `invalid_response` и др.
- **`error_code` рекомендаций и брифов** — значения `ProviderKind.value`: `auth`, `quota`, `rate_limit`, `timeout`, `unavailable`, `geo_blocked`, `bad_request`, `invalid_response`, а также `model_not_found` (если сработал `LlmModelNotFoundError`).

Соответствие между ними: `auth` → `auth_failed`, `quota` → `quota_exceeded`, `rate_limit` и `timeout` → `unavailable`, `bad_request` и `invalid_response` → `invalid_response`.

Коды уровня API, которые возвращаются до вызова провайдера (`llm_not_configured`, `snapshot_not_found`, `not_configured` в брифе), описаны в [docs/mcp.md](mcp.md#ошибки).

## Последовательность стадий ресерча

Прогон выполняет стадии строго по очереди (`backend/research_panel/services/research.py`): каждый `await` ждёт завершения предыдущей стадии.

1. `_stage_demand` — SemRush и Keys.so.
2. `_stage_serp` — SerpAPI.
3. Сборка реестра доменов.
4. `_stage_competitors` — загрузка страниц конкурентов.
5. Финальная стадия: анализ, рекомендация.

Параллельность (`asyncio.gather`) есть только внутри стадии: вызовы SemRush в demand, запросы SerpAPI в serp, загрузка страниц через `providers.pages.fetch_many`.

Значения по умолчанию (`backend/research_panel/core/config.py`):

| Параметр | Значение | Что задаёт |
|---|---|---|
| `research_demand_fullsearch_limit` | 300 | строк `phrase_fullsearch` на сид |
| `research_demand_related_limit` | 150 | строк `phrase_related` на сид |
| `research_demand_questions_limit` | 50 | строк `phrase_questions` на сид |
| `research_demand_head_count` | 2 | сколько «голов» запроса добавляется к сидам |
| `research_serp_extra_queries` | 3 | сколько дополнительных запросов SerpAPI сверх основного |

Число вызовов SemRush:

- demand: до `3 × (1 + research_demand_head_count)` вызовов — на каждый сид `phrase_fullsearch`, `phrase_related`, `phrase_questions`; сиды = основной запрос + головы запроса. По умолчанию (`head_count=2`) — до 9 вызовов, при `head_count=0` — 3.
- competitors: `domain_organic` по каждому домену, но не больше `research_max_domains` (по умолчанию 30, `_collect_domain_keywords`).
- Итог при значениях по умолчанию — до ~39 вызовов за прогон.

Расход API units SemRush списывается за каждую строку ответа. В v3 списание идёт условными кредитами (по 1 за вызов), в v4 — по ставкам API units из таблицы ниже (`phrase_fullsearch` — 40 units за строку, `domain_organic` — 10 units за строку и т. д.). Главный расход — `phrase_fullsearch` (до 300 строк на сид, умножается на число сидов и на 40 units за строку). Лимит SemRush по умолчанию — 5000 кредитов (`DEFAULT_PROVIDER_SPEND_LIMITS`): с v4 кредит равен API unit, поэтому лимит стоит поднять под тариф через `provider_spend_limits`. Вызов SerpAPI — один на каждый запрос выдачи: основной плюс до 3 дополнительных, итого до 4 вызовов `search`, и один `autocomplete`.

Мониторинг (`run.kind is RunKind.MONITORING`): сид один (сам запрос), `phrase_fullsearch` не вызывается, дополнительные запросы SerpAPI отключены (`extra = 0`), а `related` и `questions` берут устаревшие лимиты `LEGACY_RELATED_LIMIT` и `LEGACY_QUESTIONS_LIMIT`.

## SemRush: поведение

- Методы стадии demand: `phrase_fullsearch` (broad match, по убыванию частотности), `phrase_related`, `phrase_questions` (`backend/research_panel/providers/semrush.py`).
- Запрашиваемые колонки: `DEMAND_EXPORT_COLUMNS = "Ph,Nq,Cp,Kd,Co,Nr,In"` — ключ (Ph), частотность (Nq), CPC (Cp), сложность (Kd), конкуренция (Co), число результатов (Nr), интент (In). Лимит строк одного запроса — `MAX_DEMAND_LIMIT = 500`.
- SemRush отдаёт CSV. Заголовки могут быть человекочитаемыми (`keyword difficulty`, `cpc`, `competition`, `number of results`, `intent`); их переводит в коды `_COLUMN_ALIASES`. Пустой вывод из-за заголовков раньше был именно этой проблемой, теперь исправлено.
- `ERROR 50` и `NOTHING FOUND` — не ошибка, а пустой результат: `_parse_csv` возвращает `[]`. Проверка идёт по подстроке `NOTHING FOUND` в тексте ответа (`_is_nothing_found`), а не по точному коду `ERROR 50`.
- Метод `domain_organic_organic` (`providers/semrush.py`, экспорт `Dn,Cr,Np,Or,Ot`) используется поиском конкурентов как источник сигналов `common` (`Np`, общие ключи) и кандидатов. Keys.so для того же поиска вызывает `/report/simple/organic/concurents` (`providers/keysso.py`); параметр `top` принимает только `10` или `50`, иначе подставляется `10`.
- `phrase_organic(phrase, database, limit=100)` (`providers/semrush.py`, `type=phrase_organic`, экспорт `Po,Ur,Dn`) возвращает домены органической выдачи по запросу: позицию, URL и домен (`PhraseCompetitor`). Используется запросным сигналом автопоиска конкурентов; ошибки не кэшируются, успешные ответы — общий кэш 6 часов, ставка расхода `phrase_organic` = 1 в `DEFAULT_PROVIDER_SPEND_RATES`, операция учёта — `phrase_organic` (`providers/http.py`, `operation_for_path`).
- Пустой ответ по `phrase_fullsearch`, `phrase_related`, `phrase_questions` (и по `domain_organic`) пишет INFO-запись в лог с полем `nothing_found`: `True`, если текст содержит `NOTHING FOUND` (`_is_nothing_found`, `providers/semrush.py`; запись — в методе многострочного запроса). `phrase_this` пишет то же поле. Поле `nothing_found` — только в логе; в статус прогона оно не выводится. В статусе пустой отчёт отмечается как `0 (пусто)` (`_demand_counts_note`, `services/research.py`), ошибка — как `ошибка`.

### SemRush API v4

SemRush объявил v3 устаревшим с 16.11.2026 и отключает его в конце 2027 года. Панель умеет обе версии и выбирает её настройкой модуля `api_version`:

- `auto` (по умолчанию): v4, если задан `api_key_v4`, иначе v3, если задан `api_key`;
- `v4`: только v4, нужен `api_key_v4`; без него модуль `configured=false`;
- `v3`: только v3, нужен `api_key`; без него модуль `configured=false`. Переключения между версиями при ошибках нет.

Ключ v3 хранится в `service_settings.api_key_encrypted` (поле модуля `api_key`), ключ v4 — в `service_settings.extra.api_key_v4_encrypted` (поле модуля `api_key_v4`), версия — в `extra.api_version`. Все секреты write-only и возвращаются только масками; `api_version: null` возвращает `auto`. Схема `service_settings` не меняется. Подробности полей — [modules.md](modules.md).

Клиент v4 — `backend/research_panel/providers/semrush_v4.py` (`SemRushV4Client`), фасад с прежними сигнатурами семи методов — `providers/semrush.py` (`SemRushProvider`). Запросы идут на `{base_url}/apis/v4/...` с заголовком `Authorization: Apikey <key>`, ответ — JSON, ключ не попадает в URL, параметры, кэш-ключи и сообщения об ошибках. `redact_text` маскирует `Authorization: Apikey <key>` и `Apikey <key>`. Параметры регионов: `database` → `country` (`services/regions.py`: `ru`, `ua`, `by`, `us`; неизвестное значение и `mobile-<код>` нормализуются, неизвестное → `ru`), `device` проекта → `device_type` (`DESKTOP`/`MOBILE`, по умолчанию `DESKTOP`), месяц `YYYY-MM` (по умолчанию текущий UTC-месяц).

Подтверждено по официальной документации SemRush (архивные снимки 08.08.2026–17.12.2026, 22.12.2026). Параметры в таблице — то, что реально передаёт `SemRushV4Client`; `limit` клампится `MAX_ROW_LIMIT = 500`, `device` фасада (`desktop`/`mobile`) в v4-отчёты идей и `phrase_this` не передаётся.

| Метод панели | Endpoint v4 | Параметры запроса | Тарификация |
|---|---|---|---|
| `domain_organic` | `GET /apis/v4/domain-analytics/v1/organic-search/keywords/monthly` | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit` (1..500), `offset=0`, `fields` | 10 units за строку |
| `phrase_organic` | `GET /apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly` | `keyword`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields` | 10 units за строку |
| `domain_organic_organic` | `GET /apis/v4/domain-analytics/v1/organic-search/competitors/monthly` | `domain`, `country`, `device_type`, `month`, `limit`, `offset`, `fields` | 40 units за строку |
| `phrase_fullsearch` | `GET /apis/v4/keywords/v1/ideas/broad-match` | `keyword`, `country`, `limit` (1..500), `offset`, `order_by=search_volume`, `direction=DESC` | 40 units за строку |
| `phrase_related` | `GET /apis/v4/keywords/v1/ideas/related` | `keyword`, `country`, `limit`, `offset` | 40 units за строку |
| `phrase_questions` | `GET /apis/v4/keywords/v1/ideas/broad-match` с `is_question=true` | `keyword`, `country`, `limit`, `offset`, `is_question=true` | 40 units за строку |
| `phrase_this` | `GET /apis/v4/keywords/v1/metrics` | `keyword`, `country`, `month` | 20 units за запрос |
| проверка ключа | `GET /apis/v4/domain-analytics/v1/meta/countries` | без параметров, тот же заголовок | 0 units |

Новые endpoint'ы возможностей 2–9 (`SemRushV4Client` и `services/semrush_insights.py`):

| Отчёт | Endpoint v4 | Операция расхода | Тарификация | Параметры |
|---|---|---|---|---|
| Метрики ключей | `/apis/v4/keywords/v1/metrics` | `v4_keyword_metrics` | 20/запрос | `keyword` (батч до 100 ключей через запятую), `country`, `month` |
| Сводка домена | `/apis/v4/domain-analytics/v1/domain-summaries/monthly` | `v4_domain_summaries` | 10/запрос | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `fields` |
| История домена | `/apis/v4/domain-analytics/v1/domain-summaries/trend/monthly` | `v4_domain_trend` | 10/строка | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `date_from`, `date_to`, `fields` |
| Backlinks overview | `/apis/v4/backlinks/v1/overview` | `v4_backlinks_overview` | 45/запрос | `url`, `scope=ROOT_DOMAIN`, `fields`, `format=json` |
| SERP-выдача ключа | `/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly` | `v4_serp_results` | 10/строка | `keyword`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields` |
| Keyword Gap | `/apis/v4/domain-analytics/v1/keywords/gap/monthly` | `v4_keyword_gap` | 20/строка | `url` (свой домен), `competitor`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `gap_type` (`MISSING`/`WEAK`/`STRONG`/`COMMON`), `limit`, `offset`, `fields` |
| Страницы домена | `/apis/v4/domain-analytics/v1/organic-search/pages/monthly` | `v4_domain_pages` | 10/строка | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields` |
| Ключи URL | `/apis/v4/domain-analytics/v1/organic-search/keywords/monthly` | `v4_domain_keywords` | 10/строка | `url`, `scope=PAGE`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields` |
| Изменения ключей | `/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly` | `v4_keyword_changes` | 20/строка | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields`; `change_type` передаётся только при явном фильтре, сервис инсайтов запрашивает без него и фильтрует локально |
| Изменения страниц | `/apis/v4/domain-analytics/v1/organic-search/pages/changes/monthly` | `v4_page_changes` | 20/строка | то же для `fields` страниц |
| Конкуренты домена | `/apis/v4/domain-analytics/v1/organic-search/competitors/monthly` | `v4_domain_competitors` | 40/строка | `domain`, `country`, `device_type`, `month`, `limit`, `offset`, `fields` |

Поля ответа v4 и модели:

| Отчёт | Поля `data` | Модели |
|---|---|---|
| `domain_organic`, ключи URL | `keyword`, `position`, `position_previous`, `position_difference`, `volume`, `cpc {value, currency}`, `keyword_difficulty`, `competition_density`, `results`, `url`, `traffic`, `traffic_percent`, `trends`, `intents`, `keyword_serp_features` | `DomainKeyword`, `UrlKeywordData`; `cpc` — USD (`value`), `competition` — 0–1 (`competitive_density / 100`), интенты и SERP-фичи в нижнем регистре; `traffic` берётся из `traffic`, иначе `traffic_percent` |
| Идеи (`broad-match`, `related`) | `keyword`, `metrics {search_volume, cpc, keyword_difficulty, competitive_density, number_of_results, intents, trends, serp_features}` | `DemandKeyword`; `cpc` — целые центы делятся на 100 |
| Метрики ключа | `data {search_volume, cpc, keyword_difficulty, competitive_density, number_of_results, intents, trends, serp_features}`; пустые `intents`/`trends`/`serp_features` — `None` для `phrase_this` | `DemandKeyword` / `KeywordMetricData` |
| Конкуренты домена | `domain`, `common_keywords`, `organic_positions`, `organic_traffic`, `competition_density` | `CompetitorDomain` |
| SERP-выдача | `position`, `domain`, `url`, `traffic`, `keyword_serp_features`, `serp_feature` | `PhraseCompetitor`, `SerpResultData` |
| Сводка и история домена | `rank`, `month`, `organic_positions`, `organic_positions_1_3`, `organic_positions_4_10`, `organic_positions_11_20`, `organic_positions_new`, `organic_positions_lost`, `organic_traffic`, `organic_traffic_branded` | `DomainMetricData` |
| Backlinks | `score`, `backlinks_count`, `domains_count`, `follows_count`, `nofollows_count`, `new_count`, `lost_count` | `DomainBacklinksData` |
| Keyword Gap | `keyword`, `gap_type`, `competitor_position`, `own_position`, `competitor_url`, `own_url`, `volume`, `keyword_difficulty`, `intents` | `KeywordGapData` |
| Страницы домена | `url`, `organic_positions`, `organic_traffic`, `traffic_percent`, `intent_breakdown` | `DomainPageData` |
| Изменения позиций | `keyword` (для `pages` — `url`), `url`, `position`, `position_previous`, `change` | `PositionChangeData` |

Распознавание SERP-фич: коды `PEOPLE_ALSO_ASK`/`PAA` → `paa`, `AI_OVERVIEW` → `ai_overview`; отсутствующее поле превращается в `None`/пустой список, а не в ошибку. Интенты нормализуются в нижний регистр; в `AnalysisSerpPatterns` PAA/AI Overview — булевы признаки по совокупности кодов и флагов.

Ошибки v4: `{"meta": {"success": false, ...}, "error": {"code", "message", "retryable", "details"}}`. Статусы 400, 401, 403, 404, 409, 429, 499, 500, 501, 503, 504; HTTP 448 с IP РФ — геоблокировка.

| Условие | `ProviderKind` | Cooldown / эффект |
|---|---|---|
| HTTP 401/403 или ошибка ключа в теле | `auth` | 6 ч, общий для v3/v4; сообщение «Неверный ключ SemRush» |
| HTTP 402 или сообщение о квоте/units | `quota` | 6 ч; «Закончились лимиты SemRush» |
| HTTP 429 после ретраев | `rate_limit` | без паузы; в прогоне источник `partial` (если есть данные), в REST/MCP — `provider_error` |
| HTTP 448 или признаки блокировки | `geo_blocked` | без паузы; сообщение про `proxy_url` |
| HTTP ≥ 500 после ретраев | `unavailable` | без паузы |
| Прочие 4xx, ошибка валидации параметров, `success=false` без признаков auth/quota/geo | `bad_request` | без паузы, не кэшируется |
| Пустое тело, не JSON, нет `data` или неожиданная структура | `invalid_response` | без паузы, не кэшируется |
| 200 с пустым `data` | не ошибка | `[]`/`None`; INFO в лог с `nothing_found=True` |
| Исчерпан лимит расходов (`SpendLimitExceeded`) | — | `spend_limit`, пауза до начала следующего месяца UTC |

Официальная страница «API unit balance» (снимок от 09.12.2026) больше не публикует отдельный endpoint остатка units — остаток смотрят в кабинете. Старый `countapiunits.html` оставлен только для v3. Поэтому `check_connection` в режиме v4 вызывает подтверждённый бесплатный `meta/countries` без кэша и без ретраев (`retry_statuses=frozenset()`) и при успехе возвращает `status="ok"`, `message="Ключ SemRush v4 принят"` (без числа units); остаток units v4 через API на 22.12.2026 не подтверждён. Ошибки проверки переводятся в `CheckCode` через `code_for_provider_error`: `auth_failed`, `quota_exceeded`, `geo_blocked`, `unavailable`, `invalid_response`; без ключа — `warning` с `not_configured` без сетевого вызова. Проверка v4 не тратит отчётные units (`v4_check` = 0), но проходит через общий `SpendMeter.check` и при исчерпанном лимите расходов может вернуть `spend_limit_exceeded`. Успешная проверка и изменение настроек снимают cooldown. Неподтверждённых путей среди семи текущих отчётов нет.

Кэш `providers/cache.py` общий: ключ `build_cache_key("semrush", path, params)` включает путь endpoint'а, поэтому ответы v3 (`/`) и v4 (`/apis/v4/...`) хранятся раздельно, а параметры `country`, `device_type`, `month`, `scope`, `limit`, `offset`, `date_from`/`date_to` и фильтры входят в ключ. Ключ API и заголовок `Authorization` в ключ кэша не входят. Валидатор v4 (`_is_v4_success_payload`): HTTP 200, JSON-объект, нет `error`, `meta.success = true`; ошибки, 4xx/5xx и геоблокировка не кэшируются, пустой успешный ответ кэшируется. TTL — `provider_cache_ttl_seconds` (по умолчанию 21600 с). Попадание в кэш возвращается до `meter.check`, лимитера и cooldown, units не списываются. `force_refresh` прогона отключает кэш транспорта (`use_cache=False`); `refresh=true` в SemRush-инсайтах также открывает провайдера с `use_cache=False`, то есть обходит и сохранённые строки БД, и транспортный Redis-кэш — запрос реально уходит в SemRush; при `refresh=false` работают оба кэша, повторный вызов в пределах TTL не тратит units. Ретраи v4 — `MAX_ATTEMPTS = 3`, статусы `{429, 500, 501, 502, 503, 504, 505}`, `Retry-After` не больше 30 с; проверка соединения повторов не делает. Cooldown (`providers/breaker.py`) общий для v3 и v4 по источнику `semrush`: `auth`/`quota` — 6 ч, `spend_limit` — до начала следующего месяца UTC, `rate_limit`/`unavailable`/таймауты паузу не включают.

Расходы v4: ставки по умолчанию лежат в `DEFAULT_PROVIDER_SPEND_RATES["semrush"]` и переопределяются `provider_spend_rates` (`{"semrush": {"v4_keyword_gap": 20}}`). Кредит равен API unit. Для операций «за запрос» (`v4_keyword_metrics`, `v4_domain_summaries`, `v4_backlinks_overview`, `v4_check`) перед вызовом проверяется `credits + ставка`, списывается ставка после успешного ответа; для построчных (`v4_domain_trend`, `v4_keyword_gap`, `v4_domain_pages`, `v4_domain_keywords`, `v4_keyword_changes`, `v4_page_changes`, `v4_serp_results`, `v4_keyword_ideas_broad`, `v4_keyword_ideas_related`, `v4_domain_competitors`) перед вызовом проверяется `credits + ставка × limit`, после успешного ответа списывается `ставка × число строк data`. Ошибки, пустой `data`, 401/402/403/429/5xx, повторы и ответы из кэша units не списывают. Проверка лимита идёт по глобальному (`provider_spend_limits`) и проектному (`project.extra_features["spend_limits"]`) лимиту; превышение даёт `spend_limit_exceeded` до сетевого вызова. Пример переопределения ставок:

```text
update_app_settings(provider_spend_rates={"semrush": {"v4_keyword_gap": 20, "v4_serp_results": 10}})
```

```http
PATCH /api/settings/app
Content-Type: application/json

{"provider_spend_rates": {"semrush": {"v4_backlinks_overview": 45}}}
```

### Автопоиск конкурентов: SemRush по запросу и авто-ключи

`POST /api/projects/{id}/competitors/discover` и MCP `discover_competitors` принимают `mode` (`combined` по умолчанию, `semrush`), `query` (ВЧ-запрос; без него берётся главный запрос проекта) и `include_keywords` (по умолчанию `true`). Запуск хранит `mode` в `competitor_discoveries.mode` (миграция `0009_provider_modules`), параметры запроса — в `stats.query` и `stats.include_keywords`, исполнитель задачи — в `stats.actor` при постановке.

- `mode=semrush` требует включённый и настроенный модуль `semrush`; иначе запуск отклоняется `422` с кодом `module_not_available` до создания записи и без вызовов провайдеров. В этом режиме `site_url` не обязателен; сигналы — `phrase_organic` по запросу (`semrush_query`) и, если задан `site_url`, `domain_organic_organic` (`semrush`). Серверный домен и поддомены исключаются.
- `mode=combined` сохраняет прежние сигналы `serpapi`, `keysso`, `semrush` (`domain_organic_organic`) и добавляет `semrush_query`: не больше `competitor_serp_keywords` (20) запросов — главный запрос (или переданный `query`) и запросы проекта по частотности из последнего снимка (неизвестные — после известных), `phrase_organic` на каждый запрос. Выключенный модуль не вызывается и получает статус `disabled`; `combined` продолжает работу на оставшихся модулях.
- В сигнал `semrush_query` попадает не больше 50 доменов (`SEMRUSH_QUERY_CANDIDATES_LIMIT`), отобранных по лучшей позиции и числу попаданий в топ-10; `serp_frequency` — доля запросов, где домен присутствует в organic-выдаче, `avg_position`/`best_position` — по лучшей позиции с нормировкой по топ-10, `query_top10_hits` сохраняется в `signals`. Скоринг — `score_candidate` (`services/competitor_discovery.py`), веса отсутствующих сигналов перераспределяются; `sources` кандидата включает `serp`, `keysso`, `semrush`, `signals` сохраняет `query_hits`, `query_top10_hits`, `query_best_position`, `serp_hits`, `theme`, `common_keywords`.
- После первого скоринга автопоиск запрашивает backlinks overview для до 10 кандидатов с наибольшим `score` (`SEMRUSH_BACKLINKS_CANDIDATES_LIMIT`): 45 units за домен, свежая строка `domain_backlinks` из БД (TTL `provider_cache_ttl_seconds`) расход не создаёт. Из `score` вычисляется `authority = min(max(score / 100, 0), 1)`, сигнал входит в `score_candidate` с весом `WEIGHT_BACKLINKS = 0.10` и перераспределяется между доступными сигналами; без `authority` балл не меняется. В `signals` попадают `backlinks_score`, `backlinks_domains`, `backlinks_count`, в `reason` — «Авторитет домена по SemRush: N/100.». Статус стадии — `source_statuses["semrush_backlinks"]` и `stats["semrush_backlinks"]` (`success`/`empty`/`error`/`disabled`/`skipped`); ошибка backlinks не отменяет автопоиск и не откатывает кандидатов.
- Автодобавление: в `combined` — порог `competitor_autoadd_threshold` и не меньше эффективного числа подтверждающих источников (`competitor_min_sources`, с калибровкой); в `semrush` — только порог `score` (из `competitor_autoadd_threshold` или калибровки), без обязательного попадания в топ-10, поэтому по одному ВЧ-запросу автоматически добавляются все прошедшие порог домены. Лимит `MAX_COMPETITORS = 30` валидных конкурентов не превышается; остальные остаются `pending`, собственный домен, чёрный список и порталы исключены, отклонённые не предлагаются повторно, ручные не меняются, повторный запуск дублей не создаёт.
- Авто-ключи (`include_keywords=true`): после конкурентов стадия `keywords` берёт всех валидных конкурентов проекта (до 30, по `score` вниз) и вызывает `domain_organic` по маршруту capability `keywords` (SemRush, при отказе или паузе — Keys.so `organic_keywords`); ключи любого из этих источников проходят один фильтр релевантности. Запрос нормализуется (lower, `ё→е`, пунктуация/пробелы схлопываются), слова длиной ≥3 (и известные короткие `ии`, `ai`, `gpt`, `llm`) приводятся к основе: отбрасывается частый русский суффикс, берётся префикс до 5 букв (`установка→устан`, `газобаллонное→газоб`, `оборудования→обору`). Общие термины (`цена`, `купить`, `установка`, `ремонт`, `отзывы`, `москва`, `авто`, `разработка` и др.) не делают ключ релевантным; если в запросе только общие термины, работает фолбэк на совпадение любой основы. Для содержательных терминов и групп синонимов (`гбо` → `гбо`/`газобаллонное`/`газовое оборудование`; `ии` → `ии`/`нейросети`/`искусственный интеллект`/`ai`/`gpt`/`llm`; `дизайн` → `дизайн`/`веб дизайн`/`верстка`/`интерфейс`) ключ должен совпасть хотя бы с одним якорным концептом. `relevance_score(candidate, query)` возвращает 0 для нерелевантных («дом ростов», «машина», «мерседес», «дром» против «установка гбо»; «уборка квартир» против «разработка ии агентов») и >0 для релевантных («установка гбо цена», «гбо 4 поколение», «установка газобаллонного оборудования», «создание ии агентов», «разработка ai агентов»). Ключи нормализуются (обрезка, схлопывание пробелов, длина ≤ 300), нерелевантные считаются в `skipped_irrelevant` и не попадают в запросы и `added_items`, дубли без учёта регистра с существующими запросами и внутри выборки — в `duplicates`; сортировка — релевантность по убыванию, затем суммарная частотность, число доменов, лучшая позиция, текст; добавляются первые `remaining = 200 − текущее число запросов`, остальные — `skipped_limit`. Запись идёт через `QueryService.add_queries` с блокировкой строки проекта, главный запрос не меняется, пишется аудит `query.add` с `source=competitor_discovery`. При уже заполненных 200 запросах стадия пропускается без вызовов провайдеров (`status=skipped`, `reason=limit_reached`).
- Статус `source_statuses.keywords` (`success`, `empty`, `error`, `skipped`, `disabled`) и `stats.keywords` (`status`, `domains`, `requests`, `candidates`, `added`, `duplicates`, `skipped_limit`, `skipped_invalid`, `skipped_irrelevant`, `remaining`, `added_items`, при необходимости `reason`/`error`). Ошибка стадии ключей не откатывает добавленных конкурентов и даёт `partial`; пауза/отказ SemRush на сигналах сохраняет кандидатов остальных источников и статус `partial` с `code=cooldown`.
- Очистка ранее добавленных нерелевантных ключей — `POST /api/projects/{id}/queries/prune-irrelevant` и MCP `prune_irrelevant_queries(project_id, query=None, dry_run=True, confirm=False)`. Целевой запрос — `query` или главный запрос проекта; проверяются все запросы, кроме главного, через `relevance_score`; в `dry_run` возвращаются только кандидаты (`queries`, `irrelevant`, `checked`), удаление выполняется при `dry_run=false` и `confirm=true` (иначе `confirmation_required`), пишется аудит `query.prune`. Исторические авто-ключи не помечены в `audit_log` поштучно (`query.add` хранит только счётчики), поэтому очистка идёт по релевантности к главному/исходному запросу.

Коды ошибок SemRush (`_raise_for_text`):

| Условие | Код |
|---|---|
| `ERROR 120/121/122`, неверный ключ, HTTP 401/403 | auth |
| `ERROR 130–134` | quota |
| прочие `ERROR NNN` | bad_request |
| `RATE_LIMIT` | rate_limit |
| HTTP ≥ 500 | unavailable |
| HTTP 448 или текст блокировки | geo_blocked |
| таймаут стадии (`SEMRUSH_TIMEOUT`) | сообщение в `errors["semrush"]`, `timeout` не присваивается |
| нераспознанный ответ | invalid_response |

Ошибка одного вызова не останавливает стадию: она попадает в `errors["semrush"]` стадии demand.

## Отказ источника и деградация

Ошибка одного провайдера не валит прогон: она попадает в `source_statuses` снимка и в `run.error`, остальные источники продолжают работу.

| Источник | Что теряется при отказе | Итог прогона |
|---|---|---|
| `semrush` | Kd (в приоритете ключа `_difficulty_factor` = 1.0, сложность не учитывается), трафик, вопросы, частотность Google, интенты, SERP-фичи, динамика спроса, обзор домена, бэклинки, разрывы, страницы, ключи URL, изменения позиций (`LOST_METRICS["semrush"]`: `kd`, `traffic`, `google_volume`, `questions`, `intents`, `serp_features`, `trends`, `backlinks`, `domain_overview`, `gap`, `pages`, `url_keywords`, `position_changes`) | `partial`, если Keys.so или SerpAPI отдали данные |
| `serpapi` | выдача, подсказки, PAA, похожие запросы | `partial` |
| `keysso` | частотность Wordstat, похожие ключи, дашборд ключа, ключи конкурентов | `partial` |

Статусы источника (`SourceStatusRead.status`): `success` — всё пришло, `partial` — источник отдал часть данных и ошибку, `error` — источник не отдал ничего, `disabled` — выключен в настройках. Итог прогона (`RunStatus`): `success` — ни одного отказа; `partial` — хоть один включённый источник отказал или ответил частично; `error` — отказали все включённые источники (`_run_status`, `services/research.py`).

Автопоиск конкурентов (`services/competitor_discovery_service.py`) считает деградацией потерю подтверждений, а не отказ прогона: живыми там считаются `success` и `empty` (честный пустой ответ), упавшие `error` попадают в `failed_sources`, `disabled` не учитывается вовсе. Если живых меньше `competitor_min_sources`, эффективный минимум снижается, а порог авто-добавления поднимается; счётчики — в `stats` (`get_competitor_discovery`), правила — в `operations.md`, раздел «Автопоиск конкурентов: скоринг и автодобавление».

Исчерпание лимита расходов (`SpendLimitExceeded` из `services/spend.py`) на любой стадии — ошибка источника, а не прогона: `source_statuses[<источник>].code = "spend_limit"`.

### Cooldown провайдера

После фатальной ошибки провайдер ставится на паузу, чтобы не тратить десятки запросов на битый ключ (`providers/breaker.py`):

- `auth`/`auth_failed` и `quota`/`quota_exceeded` — 6 часов (TTL-страховка); пауза снимается успешной проверкой подключения (`test_service_connection` со статусом `ok`) или изменением настроек сервиса (`update_service_settings`);
- `spend_limit` — до начала следующего месяца (UTC); пауза снимается изменением лимитов (`update_app_settings`, поле `provider_spend_limits`).

Пока пауза активна, прогон не обращается к провайдеру: `source_statuses[<источник>]` = `error` с `code = "cooldown"` и исходной причиной (`на паузе после ошибки (… )`). Состояние хранится в общем Redis-кеше провайдеров по ключу `provider-cooldown:<источник>`; если Redis недоступен, паузы не работают и прогон идёт как обычно. `rate_limit`, `unavailable` и таймауты паузу не включают — для них работают повторы в `providers/http.py`.

### Поле degradation

Снимок и ответы API/MCP явно говорят, каких данных нет. В JSON снимка, `RunDetail` (`degradation`), `get_research_report` и `get_run_analysis` есть:

- `degraded` — true, если хотя бы один источник не дал данных;
- `sources` — источник, статус, код причины и потерянные метрики (`kd`, `traffic`, `google_volume`, `questions`, `serp`, `dashboard` и другие);
- `lost_metrics` — объединённый список потерянных метрик;
- `notes` — пояснения для человека: «SemRush: источник вернул ошибку — потеряны метрики: …».

Строится в `services/degradation.py`, хранится в JSONB-снимке — миграция БД не нужна.

### Вопросы без SemRush

Если `phrase_questions` недоступен (ошибка, пауза или SemRush не настроен), а Keys.so вернул похожие запросы, вопросы собираются из них: отбираются фразы, начинающиеся с как/что/почему/зачем/где/когда/сколько/какой/какие/можно/чем/кто. Они попадают в `related.questions` с пометкой `related.questions_source = "keysso"`; когда вопросы пришли из SemRush — `questions_source = "semrush"`.

## Ретраи и кэш

- Повторы выполняются для статусов 429, 500, 502, 503, 504 (`RETRY_STATUSES`). Проверка соединения для SerpAPI повторов не делает (`_NO_RETRY_429`).
- `Retry-After` учитывается, но не больше 30 секунд (`MAX_RETRY_AFTER`). У Keys.so без заголовка пауза при 429 — 10 секунд (`RATE_LIMIT_PERIOD`).
- Ответы кэшируются на `PROVIDER_CACHE_TTL_SECONDS` (по умолчанию 21600 с, см. `infra/dokploy/docker-compose.yml`). Проверки соединения кэш не используют.

## Учёт расходов и лимиты

- Все внешние запросы через `HttpTransport.request` (`backend/research_panel/providers/http.py`) учитываются в месячном расходе провайдера. Перед запросом проверяется лимит. Если лимит исчерпан, запрос не выполняется и возвращается `spend_limit_exceeded`.
- Списание происходит после ответа, кроме статусов 401 и 403.
- v4: перед вызовом проверяется проектный лимит `credits + projected`, где `projected` — ставка за запрос или `ставка × limit` для построчных отчётов. После успешного ответа списывается фактическое число: ставка за запрос либо `ставка × число строк data`. Ошибки, пустой `data` и ответы с ошибкой units не списывают; повторы и ответы из кэша не списывают. `check` v4 не тратит units.
- Ответы из кэша (`providers/cache.py`) не учитываются и лимит не проверяют.
- Загрузка страниц (`PageMetaProvider`, `providers/page_meta.py`) в учёт не входит.

Настройки, формат периода и ответ `get_spend_summary` — в [operations.md](operations.md#расходы-провайдеров-и-лимиты) и [mcp.md](mcp.md).

Подробнее о лимитах и эксплуатации: [docs/operations.md](operations.md).
