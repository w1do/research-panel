# Design: SemRush API v4 и девять возможностей модуля (#100)

Статус: **предложено.** Решения ниже фиксируют целевую архитектуру; имена полей, маршрутов, MCP-инструментов и операций расхода закреплены в этом документе и в `specs/`. Часть путей v4 и ставок взята из брифа задачи; места, где бриф не даёт точного значения, явно отмечены как требующие сверки в задаче 1.1 и вынесены в раздел 13.

## 1. Границы и архитектура

Вся интеграция остаётся внутри модуля `semrush` (`ServiceName.SEMRUSH`), его manifest и настроек. Capability-маршрутизация, выключение модуля, cooldown, деградация и расходы переиспользуются, а не дублируются новым транспортом.

Слои:

- `backend/research_panel/providers/semrush_v4.py` — новый v4-клиент: выбор endpoint, заголовок `Authorization: Apikey <key>`, JSON-запросы через `HttpTransport`, маппинг параметров, разбор JSON в существующие модели и новые модели v4, перевод ошибок в `ProviderError`, расчёт списания по строкам, проверка соединения. Ключ хранится только в экземпляре клиента и передаётся заголовком; в URL и параметры не попадает. Заголовки запросов не логируются; `redact_text` (`providers/redaction.py`) дополняется шаблоном для двухсловного заголовка `Authorization: Apikey <key>` и голого `Apikey <key>`, потому что текущее правило маскирует только слово после `Authorization`, а не сам ключ.
- `backend/research_panel/providers/semrush.py` — прежний фасад `SemRushProvider`, реализующий `SemrushProviderProtocol`. Держит v3-клиент (текущий CSV-код) и v4-клиент, выбирает версию по настройкам и проксирует методы. Сигнатуры семи текущих методов (`domain_organic`, `phrase_fullsearch`, `phrase_related`, `phrase_questions`, `phrase_this`, `domain_organic_organic`, `phrase_organic`) и типы возврата не меняются; добавляются необязательные параметры `device` (по умолчанию `desktop`) и новые методы v4. Пустой результат и разбор ошибок снаружи выглядят как раньше: `[]`/`None` и `ProviderError`.
- `backend/research_panel/providers/base.py` — расширение dataclass'ов (`DemandKeyword`, `DomainKeyword`, `PhraseCompetitor`, `CompetitorDomain`) аддитивными полями с значениями по умолчанию и новые модели v4; протокол `SemrushProviderProtocol` получает новые методы. Все старые конструкторы и тесты остаются валидными.
- `backend/research_panel/services/semrush_insights.py` — новый сервис возможностей 2–9: проверка активности модуля, проверка/нормализация параметров, чтение свежих сохранённых результатов, вызов провайдера, сохранение в таблицы, формирование ответов и ошибок `module_not_available`/`provider_error`. REST- и MCP-инструменты — тонкие адаптеры к нему.
- `backend/research_panel/api/semrush.py` — роутер с префиксом `/projects`, пути `/{project_id}/semrush/...`, подключается в `api/router.py`. Схемы — `backend/research_panel/schemas/semrush.py`.
- `mcp-server/research_panel_mcp/tools/semrush.py` — восемь read-only инструментов, регистрация в `mcp-server/research_panel_mcp/tools/__init__.py`.

v4-вызовы идут через существующий `HttpTransport` (`providers/http.py`): те же ретраи, `RateLimiter(10, 1.0)` из `registry.py`, `ConcurrencyLimiter` не меняется, таймаут `TIMEOUT = 30.0`, ошибки не кэшируются, кэш-ключ не содержит секрет. `ConfiguredProviderFactory.build` передаёт в `SemRushProvider` оба ключа, `api_version`, `base_url`, `proxy_url`, `cache`, `cache_ttl`, `limiter`, `meter`, `project_id`. `build_check_provider` для проверки соединения также передаёт оба ключа и версию, без кэша и лимитера, как сейчас.

Модуль `semrush` получает в manifest новую capability `insights` (`Capability.INSIGHTS = "insights"`). Она маршрутизируется только на `semrush`; остальные capability и их порядок (`priority = 10`) не меняются. `SemRushInsightsService` получает провайдера через `ProviderSet.for_capability(Capability.INSIGHTS)`: если модуль выключен, не настроен или не входит в маршрут, сервис отвечает `module_not_available`, не создавая адаптер и не читая cooldown. Возможности 1, 3, 4 в прогоне и автопоиске используют существующие маршруты `demand`/`keywords`/`competitors` и `ProviderSet.provider(ServiceName.SEMRUSH)`; выключенный модуль так же отсутствует.

## 2. Настройки модуля, ключи v3/v4 и переходный период

Поля manifest SemRush (`modules/manifest.py`, кортеж `SEMRUSH_FIELDS`):

| Ключ | Тип | По умолчанию | Обязательность | Назначение |
|---|---|---|---|---|
| `api_key` | `secret`, `write_only` | — | нет | Ключ API v3, переходный режим |
| `api_key_v4` | `secret`, `write_only` | — | нет | Ключ API v4 (отдельный от v3) |
| `api_version` | `select` | `auto` | нет | `auto`, `v4`, `v3` |
| `base_url` | `url` | `https://api.semrush.com` | нет | Базовый URL; v4-пути добавляются как `/apis/v4/...` |
| `proxy_url` | `secret`, `write_only` | — | нет | Прокси для обхода геоблокировки |

`required` у секретов SemRush снимается: модуль считается настроенным по версии. `ServiceConfig` (`services/service_config.py`) получает поле `api_key_v4: str | None` и свойство `configured`, учитывающее версию; для остальных модулей логика прежняя (`enabled` и `api_key`). Правило активности SemRush:

- `api_version = v4`: нужен `api_key_v4`; ключ v3 игнорируется, `configured = enabled and bool(api_key_v4)`.
- `api_version = v3`: нужен `api_key`; `configured = enabled and bool(api_key)`.
- `api_version = auto` (по умолчанию): при заданном `api_key_v4` используется v4; иначе при заданном `api_key` — v3; иначе `configured = false`.
- Неизвестное значение `api_version` (например, после ручной правки БД) трактуется как `auto`.

Хранение остаётся в `service_settings` без изменения схемы: ключ v3 — `api_key_encrypted` (как сейчас); ключ v4 — `extra["api_key_v4_encrypted"]`, шифруется `SecretCipher`; версия — `extra["api_version"]`; прокси — `extra["proxy_url_encrypted"]`; `base_url` — колонка. `ModuleService` (`modules/service.py`) расширяется: `_apply_setting` принимает любой секретный ключ manifest (не только `api_key`/`proxy_url`) и сохраняет его в `extra` зашифрованным, а несекретные `select`/`boolean`/`number`/`text`-поля — в `extra[<key>]`; `_secret_value`, `_plain_value`, `_setting_read` читают их обратно и маскируют секреты `mask_secret`. `null` в `settings` сбрасывает значение (`api_key_v4: null` удаляет ключ v4, `api_version: null` возвращает `auto`). Неизвестный ключ, неверный тип и значение не из `options` — `422 validation_failed`, как сейчас. Изменение, как и раньше, пишет аудит `settings.service.update` и снимает cooldown модуля после успешной проверки или изменения настроек.

Совместимость API и MCP настроек: `PATCH /api/settings/services/semrush`, `POST /api/settings/services/semrush/test`, MCP `update_service_settings` и `test_service_connection` остаются; в схемы `schemas/settings.py` и аргументы MCP добавляются необязательные `api_key_v4`, `api_version`, в ответ — маска нового ключа. Старые клиенты, передающие только `api_key`, продолжают работать. `GET/PATCH /api/modules/semrush`, MCP `get_module`/`update_module` возвращают новые поля в `settings` с маской и доступными `options`; `last_check`/`cooldown_until` — как раньше.

Переходный период:

- v3 устарел с 16.11.2026 и отключается в конце 2027 года; до тех пор v3-режим работает. Новые установки получают `api_version = auto` и ключ v4.
- Автоматического переключения v4 → v3 при ошибке v4 нет: ошибка ключа/квоты переводит модуль в cooldown, чтобы не тратить запросы. Пользователь меняет `api_version` на `v3` в «Модулях» или удаляет ключ v4, и `auto` возвращается к v3.
- Отображаемый `state` модуля считается как раньше (`unconfigured`, `paused`, `error`, `ok`), но `configured` — по правилу версии. Подсказка полей manifest сообщает, что v3-ключ устарел.
- Полное удаление v3-кода — вне scope этого изменения; отдельная задача после отключения v3.

## 3. Маппинг параметров и колонок v3 → v4

Общие параметры v4-запроса:

| v3 | v4 | Правило |
|---|---|---|
| `key=<key>` в query | заголовок `Authorization: Apikey <key>` | Ключ никогда не идёт в query; в `params` только публичные поля |
| `database=ru` | `country=ru` | По каталогу регионов: `Region.country` в нижнем регистре; для `semrush_database` `ru`/`ua`/`by`/`us` соответствие то же |
| `device` проекта | `device_type` | `desktop` → `desktop`, `mobile` → `mobile`; без значения — `desktop` |
| — | `month` | `YYYY-MM`; по умолчанию текущий месяц UTC; для истории — запрошенные месяцы |
| `display_limit` | `limit` | Клампится константами; `offset` — только у постраничных отчётов |
| `display_sort` | сортировка v4 | Передаётся полем сортировки v4; для `phrase_fullsearch` — по убыванию частотности |
| `export_columns` | выбираемые поля JSON | Адаптер запрашивает нужные поля v4 и игнорирует неизвестные |
| `type=...` | путь `/apis/v4/...` | Таблица endpoint ниже |

Регион → `country`: пустой или неизвестный регион даёт московский `DEFAULT_REGION` (`services/regions.py`) и `country=ru`; все российские города (`msk`, `spb`, `ekb`, …) — `ru`; `minsk`/`gmns` — `by`; `gkv` — `ua`; `gny` — `us`. Функция `country_from_database(value)` в `semrush_v4.py`: известные двухбуквенные значения (`ru`, `ua`, `by`, `us`, …) возвращаются в нижнем регистре, пустое/неизвестное — `ru`. Проектные вызовы берут `database` из `resolve_region(project.region, project.city).semrush_database`, как сейчас, и передают `project.device.value` в `device`.

Колонки v3 → поля v4 → модели:

| v3 | Смысл | Поле v4 / нормализованное имя | Модель |
|---|---|---|---|
| `Ph` | фраза | `keyword` | `DemandKeyword.keyword`, `DomainKeyword.keyword` |
| `Po` | позиция | `position` | `DomainKeyword.position`, `PhraseCompetitor.position` |
| `Nq` | частотность | `search_volume` | `volume` |
| `Cp` | CPC | `cpc` | `cpc` |
| `Kd` | сложность | `keyword_difficulty` | `difficulty` (существующее имя) / `keyword_difficulty` в новых схемах |
| `Co` | конкуренция | `competitive_density` | `competition` |
| `Nr` | число результатов | `results` (если отдаётся v4) | `results` |
| `In` | интент | `intents` (список) | `serp_intent` (первый) + `intents` (список) |
| `Ur` | URL | `url` | `url` |
| `Tr` | трафик | `traffic` | `traffic` |
| `Td` | тренды | `trends` | `trends: list[int]` (12 значений по месяцам) |
| `Pp` | прошлая позиция | `position_previous` | `position_previous` / `previous_position` |
| `Pd` | изменение позиции | `position_change` | `position_change` (для изменений) |
| `Sf` | SERP-фичи | `serp_features` | `serp_features: list[str]` |
| `Fk` | SERP-фичи по ключу | `keyword_serp_features` | `serp_features` |
| `Fp` | SERP-фича результата | `serp_feature` | строка результата `serp_results` |
| `Dn` | домен | `domain` | `CompetitorDomain.domain` |
| `Cr` | релевантность | `competitor_relevance` (если отдаётся) | `theme`/`relevance` не подменяет существующие поля |
| `Np` | общие ключи | `common_keywords` | `common_keywords` |
| `Or` | ключи домена | `organic_positions` (число) | `organic_keywords` |
| `Ot` | трафик домена | `organic_traffic` | `organic_traffic` |

Отсутствующее в ответе v4 поле превращается в `None`/пустой список, а не в ошибку. Приведение типов — те же `_as_int`/`_as_float`/`_as_str`-правила, что в `providers/semrush.py`, но по JSON-значениям (`int`, `float`, строка с числом, `null`). Нормализация интентов и SERP-фич — нижний регистр, обрезка пробелов, без пустых; распознавание PAA и AI Overview идёт по коду фичи (`paa`, `ai_overview`/`ai-overview`, в т.ч. в списке `keyword_serp_features`) и сохраняется булевыми признаками в итоговых структурах.

Endpoint mapping (v3-отчёт → v4):

| Метод | v4 endpoint | Статус в брифе |
|---|---|---|
| `domain_organic` | `/apis/v4/domain-analytics/v1/organic-search/keywords/monthly` (`scope=DOMAIN`) | endpoint из брифа (там же `scope=PAGE` для URL); `scope=DOMAIN` подтвердить в 1.1 |
| `phrase_organic` | `/apis/v4/keywords/organic-search/serp-results/monthly` | endpoint из брифа (поля position/domain/url) |
| `domain_organic_organic` | v4-отчёт конкурирующих доменов (`domain-analytics/...`) | путь в брифе не назван; фиксируется в 1.1 по справочнику v4 |
| `phrase_fullsearch` | v4 keyword-report семейства `/keywords/...` | путь и имя поля сортировки фиксируются в 1.1 |
| `phrase_related` | v4 keyword-report семейства `/keywords/...` | путь фиксируется в 1.1 |
| `phrase_questions` | v4 keyword-report семейства `/keywords/...` | путь фиксируется в 1.1 |
| `phrase_this` | `/apis/v4/keywords/v1/metrics` (один ключ) или v4-отчёт по фразе | выбирается в 1.1 по справочнику; поведение — один `DemandKeyword` или `None` |

Пока путь метода не подтверждён, вызов этого метода в v4-режиме возвращает `ProviderError(INVALID_RESPONSE)` с понятным сообщением без сетевого запроса; остальные методы работают; модуль можно перевести в `api_version=v3`. Это явный барьер приёмки задачи 1.1: таблица маппинга сверяется с официальным справочником и фиксируется в `docs/providers.md`; тесты используют фикстуры JSON v4.

Новые endpoint'ы из брифа (используются без изменений):

- `/apis/v4/keywords/v1/metrics` — метрики ключей (20 units/запрос);
- `/apis/v4/domain-analytics/v1/domain-summaries/monthly` — сводка домена (10/запрос);
- `/apis/v4/domain-analytics/v1/trend/monthly` — история домена (10/строка);
- `/apis/v4/backlinks/v1/overview` — обзор ссылок (45/запрос);
- `/apis/v4/keywords/organic-search/serp-results/monthly` — выдача и SERP-фичи (20/строка);
- `/apis/v4/domain-analytics/v1/keywords/gap/monthly` — Keyword Gap (20/строка);
- `/apis/v4/domain-analytics/v1/organic-search/pages/monthly` — страницы домена (10/строка);
- `/apis/v4/domain-analytics/v1/organic-search/keywords/monthly` — ключи домена и URL (`scope=DOMAIN`/`scope=PAGE`, 10/строка);
- `/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly` — изменения по ключам;
- `/apis/v4/domain-analytics/v1/organic-search/pages/changes/monthly` — изменения по страницам.

## 4. Ошибки, ретраи, проверка соединения

Ответ v4 — JSON. `_raise_for_v4` разбирает статус и тело:

| Условие | `ProviderError` | Действие |
|---|---|---|
| HTTP 401/403, ошибка ключа в теле | `AUTH` | cooldown 6 ч, сообщение «Неверный ключ SemRush» |
| HTTP 402, код исчерпания квоты/units | `QUOTA` | cooldown 6 ч, «Закончились лимиты SemRush» |
| HTTP 429 после ретраев (`Retry-After` ≤ 30 с) | `RATE_LIMIT` | без cooldown, `partial` в прогоне, `provider_error` в REST/MCP |
| HTTP 448, признак геоблокировки | `GEO_BLOCKED` | сообщение про `proxy_url` |
| HTTP 5xx, таймауты после ретраев | `UNAVAILABLE`/`TIMEOUT` | без cooldown |
| Прочие 4xx, ошибка валидации параметров | `BAD_REQUEST` | без cooldown, не кэшируется |
| Не JSON, пустое тело при 200, неожиданная структура | `INVALID_RESPONSE` | без cooldown, не кэшируется |
| 200 с пустым списком записей | не ошибка | `[]`/`None`, INFO в лог с `nothing_found`-признаком |

Ретраи — существующие `MAX_ATTEMPTS = 3` и `RETRY_STATUSES = {429, 500, 501, 502, 503, 504, 505}`, `Retry-After` не больше 30 с. `cooldown_seconds`/`cooldown_code` (`providers/breaker.py`) не меняются: блокируют `AUTH` и `QUOTA`, исчерпание `SpendLimitExceeded` — до следующего месяца UTC. Cooldown ключуется `semrush` и общий для v3/v4.

Проверка соединения v4 (`check_connection`): без кэша, без ретраев 429, без лимитера, как v3-проверка. Использует endpoint проверки ключа/остатка units v4 (конкретный путь фиксируется в 1.1; в брифе не назван). Успех — `CheckResult(status="ok", message="Доступно API units: N")`, если v4 вернул остаток; если остаток не отдаётся — `status="ok"` с сообщением «Ключ SemRush v4 принят». Ошибки маппятся в коды `CheckCode` (`auth_failed`, `quota_exceeded`, `geo_blocked`, `unavailable`, `invalid_response`, `forbidden`) через существующие правила; при выключенном/пустом ключе — `warning` с `not_configured` без сетевого вызова. Проверка не тратит отчётные units; `v4_check` имеет ставку 0 (или 1 при необходимости — параметризуется), в лимите изменений не участвует. Успешный `test_module`/`test_service_connection` и изменение настроек снимают cooldown (существующее поведение `services/settings.py`).

## 5. Кэш и повторные вызовы

Кэш — существующий `HttpTransport` + `providers/cache.py`:

- Кэш-ключ: `build_cache_key("semrush", path, params)`, где `path` — путь `/apis/v4/...`, `params` — все публичные query-параметры (`country`, `device_type`, `month`, `scope`, `limit`, `offset`, `domain`/`keyword`/`url`, фильтры, сортировка). Заголовок `Authorization` и ключ в ключ кэша не входят; `is_sensitive` уже исключает `api_key`/`key`.
- `cache_validator` для v4: статус 200, тело — JSON-объект без поля ошибки; ошибки, 4xx/429/5xx и геоблокировка не кэшируются. Пустой успешный ответ кэшируется.
- TTL — `settings.provider_cache_ttl_seconds` (по умолчанию 21600 с). `force_refresh`/`refresh=true` вызывают транспорт с `use_cache=False`, units списываются.
- Попадание в кэш возвращается до `meter.check`, лимитера и cooldown-проверки: units не списываются, запрос к SemRush не выполняется.
- Поверх Redis-кэша возможностей 2–9 работает БД-кэш (`semrush_insights`, `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`): если `refresh=false` и запись свежее TTL, ответ собирается из БД без обращения к провайдеру, включая случай недоступного Redis. Если запись устарела, сначала пробуется Redis-кэш транспорта (тоже бесплатно), затем провайдер; успешный ответ обновляет БД и `fetched_at`.

Ключи с разными `country`, `device_type`, `month`, `scope`, `limit`/`offset` и фильтрами дают разные записи кэша и не смешиваются. Версия API различается путём (`/apis/v4/...` против v3-запроса с `type`), поэтому v3- и v4-ответы не перетирают друг друга.

## 6. Расходы v4 и лимиты

`operation_for_path` (`providers/http.py`) дополняется распознаванием путей `/apis/v4/...`:

| Endpoint / операция | Имя операции | Тарификация | Ставка по умолчанию (кредит = unit SemRush) |
|---|---|---|---|
| `keywords/v1/metrics` | `v4_keyword_metrics` | за запрос | 20 |
| `domain-summaries/monthly` | `v4_domain_summaries` | за запрос | 10 |
| `backlinks/v1/overview` | `v4_backlinks_overview` | за запрос | 45 |
| `trend/monthly` | `v4_domain_trend` | за строку | 10 |
| `keywords/gap/monthly` | `v4_keyword_gap` | за строку | 20 |
| `organic-search/pages/monthly` | `v4_domain_pages` | за строку | 10 |
| `organic-search/keywords/monthly` | `v4_domain_keywords` | за строку | 10 |
| `organic-search/keywords/changes/monthly` | `v4_keyword_changes` | за строку | 10 (принято по семейству organic-search, подтвердить — раздел 13) |
| `organic-search/pages/changes/monthly` | `v4_page_changes` | за строку | 10 (то же) |
| `keywords/organic-search/serp-results/monthly` | `v4_serp_results` | за строку | 20 |
| проверка ключа v4 | `v4_check` | за запрос | 0 |
| операции v3 | `domain_organic`, `phrase_*`, `check` | как сейчас | прежние значения |

Ставки хранятся в `DEFAULT_PROVIDER_SPEND_RATES["semrush"]` рядом с существующими и переопределяются `provider_spend_rates` (`{"semrush": {"v4_keyword_gap": 20}}`). В `DEFAULT_PROVIDER_SPEND_LIMITS` лимит SemRush остаётся 5000 кредитов; в документации указывается, что теперь кредит равен unit SemRush и лимит стоит поднять/настроить под тариф. Операции v4 видны в `get_spend_summary` в `by_operation`.

Механика списания (одна точка — транспорт):

- `HttpTransport.request` получает необязательные параметры `projected_credits: float | None` и `credits_for_response: Callable[[httpx.Response], float] | None`. Для операций v4 клиент передаёт:
  - фиксированные: `projected = rate`, `credits_for_response = rate` (20/10/45);
  - построчные: `projected = rate × limit` (верхняя граница запрошенной страницы), `credits_for_response = rate × rows(response)`, где `rows` считает фактическое число записей в JSON-ответе; при пустом ответе — 0.
- До запроса `meter.check(provider, operation, projected=...)` (новый необязательный аргумент `CreditMeter`/`SpendMeter`/`SpendService.check`, по умолчанию 0) проверяет, что `текущие credits + projected` не превышают месячный глобальный/проектный лимит; иначе `SpendLimitExceeded` до сетевого вызова, cooldown до следующего месяца, `code=spend_limit` в статусе источника.
- После ответа (кроме 401/403) `meter.charge(provider, operation, credits=credits_for_response.value)`. `SpendService.charge` при переданных `credits > 0` пишет их, не подставляя ставку заново; запись по операциям и проектам — как сейчас. Ответ из кэша до `check`/`charge` не доходит.
- Для v3 поведение прежнее: `projected`/`credits_for_response` не передаются, списание по ставке за запрос.

Ретраи 429/5xx: каждый повтор — отдельный запрос; списание идёт по успешному ответу (и по ответу с ошибкой, кроме 401/403, как сейчас; при 429 units, как правило, не списываются, но фактическая тарификация на стороне SemRush вне нашего контроля — приоритет предсказуемости: списываем только успешный 200 с телом; для 4xx/5xx без 2xx — 0, чтобы не удваивать расход на ретраях). Это уточнение фиксируется тестом: неуспешные ответы v4 не увеличивают credits.

## 7. Возможности 1–9: контракты и поведение

Общие правила для возможностей 2–9:

- REST: `GET` для чтения, `POST` для массового расчёта метрик; авторизация администратора, как у остальных `/api`-эндпоинтов.
- MCP: read-only инструменты в `tools/semrush.py`, аргументы — с `Annotated`/`Field`-описаниями и валидацией; ошибки домена через `domain_errors()`/`validation_error()`.
- Проверка модуля: если `semrush` выключен, не настроен или версия не активна — `422 module_not_available` (`details.module="semrush"`), ни одного сетевого вызова, cooldown не читается; данные других модулей и уже сохранённые снимки доступны как обычно.
- Ошибка провайдера при включённом модуле — `502 provider_error` (`details.provider="semrush"`, `details.code` — код из `ProviderKind` или `cooldown`), в прогоне — статус источника и `partial`/`error` по существующим правилам. 429 после ретраев — `provider_error`/`rate_limit`; `auth`/`quota`/`spend_limit` дополнительно ставят cooldown.
- Свежесть и кэш: `refresh=false` по умолчанию; свежая запись (в пределах `provider_cache_ttl_seconds`) отдаётся из БД/кэша без units. `refresh=true` принудительно идёт к провайдеру. В ответе — `fetched_at`, `source` (`semrush` или `stored`), при частичном успехе — `warnings: list[str]`.
- Лимиты строк: целые числа в диапазонах; вне диапазона или неверный тип — `422 validation_failed`. У постраничных отчётов `limit`/`offset`; `limit` режется максимумом, указанным в таблице; превышение максимума — `422 validation_failed`, а не тихое усечение. В ответах, где v4 возвращает метаданные пагинации, добавляется `total`; иначе `total = null`.
- Секреты не возвращаются; ключ v4 отсутствует в ответах, логах, кэш-ключах и сообщениях об ошибках (`redact_text`/`redaction.py` уже маскирует `authorization`, `key`, `apikey`).

| № | Возможность | REST | MCP | v4 endpoint и тарификация | Параметры (основные) | Ключевые поля ответа | Хранение |
|---|---|---|---|---|---|---|---|
| 1 | Метрики в текущих отчётах | существующие `GET /api/runs/{run_id}`, `/analysis`, `/briefs/{brief_id}`; новых путей нет | существующие `get_run`, `get_research_report`, `get_run_analysis`, `generate_content_brief`, `get_content_brief` | те же 7 отчётов; дополнительных запросов и units нет | — | `intents`, `difficulty`, `position_previous`, `traffic`, `serp_features`, `trends` в снимке и анализе | `snapshot.data`, JSON анализа |
| 2 | Массовые метрики ключей | `POST /api/projects/{project_id}/semrush/keyword-metrics` | `get_keyword_metrics` | `/keywords/v1/metrics`; 20/запрос, батч ≤ 100 ключей | `query_ids`, `keywords`, `month`, `refresh`, `dry_run` | `keyword`, `search_volume`, `cpc`, `keyword_difficulty`, `competitive_density`, `intents`, `trends`, `serp_features`; `dry_run` → `estimated_units`, `requests` | `keyword_metrics` |
| 3 | Обзор домена и история | `GET /api/projects/{project_id}/semrush/domains/{domain}/overview` | `get_domain_overview` | `domain-summaries/monthly` 10/запрос + `trend/monthly` 10/строка | `months` 1..24 (по умолчанию 12), `refresh` | `domain`, `latest` (`month`, `rank`, `organic_positions`, `organic_traffic`, `positions_top3`, `positions_top4_10`, `positions_top11_20`, `new_keywords`, `lost_keywords`, `branded_traffic`), `history: list` | `domain_metrics_monthly` |
| 4 | Backlinks overview | `GET /api/projects/{project_id}/semrush/domains/{domain}/backlinks` | `get_domain_backlinks` | `backlinks/v1/overview`; 45/запрос | `domain`, `refresh` | `domain`, `score`, `backlinks_count`, `domains_count`, `follows`, `nofollows`, `new_backlinks`, `lost_backlinks` | `domain_backlinks`, `candidate.signals` |
| 5 | SERP-фичи/PAA/AI Overview | `GET /api/projects/{project_id}/semrush/serp` | `get_serp_features` | `serp-results/monthly`; 20/строка, `limit` ≤ 100 (по умолчанию 10) | `keyword` (по умолчанию главный запрос), `limit`, `month`, `refresh` | `keyword`, `results` (`position`, `domain`, `url`, `traffic`, `keyword_serp_features`, `serp_feature`), `paa_present`, `ai_overview_present` | `semrush_insights` (kind `serp_results`) |
| 6 | Keyword Gap | `GET /api/projects/{project_id}/semrush/gap` | `get_keyword_gap` | `keywords/gap/monthly`; 20/строка, `limit` ≤ 500 (по умолчанию 50) | `competitor`, `gap_type` (по умолчанию `missing`), `limit`, `offset`, `month`, `refresh`, `dry_run` | `competitor`, `own_domain`, `items` (`keyword`, `gap_type`, `competitor_position`, `own_position`, `competitor_url`, `own_url`, `volume`, `keyword_difficulty`, `intents`) | `semrush_insights` (kind `gap`) |
| 7 | Top pages домена | `GET /api/projects/{project_id}/semrush/domains/{domain}/pages` | `get_domain_pages` | `organic-search/pages/monthly`; 10/строка, `limit` ≤ 500 (по умолчанию 100) | `domain` (по умолчанию `site_domain`), `limit`, `offset`, `month`, `refresh` | `items` (`url`, `organic_positions`, `organic_traffic`, `traffic_percent`, `intent_breakdown`), `domain`, `month` | `semrush_insights` (kind `pages`) |
| 8 | Ключи URL | `GET /api/projects/{project_id}/semrush/url-keywords` | `get_url_keywords` | `organic-search/keywords/monthly?scope=PAGE`; 10/строка, `limit` ≤ 500 (по умолчанию 100) | `url` (обязателен), `limit`, `offset`, `month`, `refresh` | `url`, `items` (`keyword`, `position`, `position_previous`, `volume`, `keyword_difficulty`, `intents`, `traffic`, `url`) | `semrush_insights` (kind `url_keywords`) |
| 9 | Изменения позиций | `GET /api/projects/{project_id}/semrush/changes` | `get_position_changes` | `keywords/changes/monthly` и `pages/changes/monthly`; 10/строка, `limit` ≤ 500 (по умолчанию 100) | `kind` (`keywords`/`pages`, по умолчанию `keywords`), `change` (`new`/`lost`/`rise`/`fall`), `domain` (по умолчанию `site_domain`), `limit`, `offset`, `month`, `refresh` | `kind`, `domain`, `items` (`keyword` или `url`, `position`, `position_previous`, `change`), `summary` (`new`, `lost`, `rise`, `fall`) | `semrush_insights` (kind `changes_keywords`/`changes_pages`) |

Детали по фичам:

1. **Метрики текущих отчётов.** v4-ответы по `domain_organic` и demand-отчётам дополняют модели полями `intents: list[str]`, `position_previous`, `position_change`, `serp_features: list[str]`, `trends: list[int]`, `traffic` и признаками `paa`/`ai_overview` там, где v4 их отдаёт. `DemandKeyword`/`DomainKeyword`/`DemandItem`/`AnalysisKeyword` получают аддитивные поля с дефолтами (`None`/`[]`); `research.py` кладёт их в снимок через существующие payload-функции, анализ переносит в `AnalysisKeyword`, `AnalysisSerpPatterns` получает `serp_features: list[str]`, `paa_present`, `ai_overview_present`. Бриф (`services/brief.py`) и рекомендация (`services/recommendation.py`) включают SERP-фичи и метрики в prompt, если они есть. Отсутствие полей в v3-режиме — не ошибка и не деградация.
2. **Массовые метрики ключей.** Без `keywords`/`query_ids` берутся все запросы проекта (не более `MAX_QUERIES_PER_PROJECT = 200`, `services/rules.py`); переданные `query_ids` должны принадлежать проекту (`422 validation_failed`), `keywords` нормализуются и дедуплицируются case-insensitive. Ключи режутся на батчи по `SEMRUSH_V4_METRICS_BATCH = 100`; каждый батч — один запрос (20 units), ответы кэшируются. Результат пишется в `keyword_metrics` (по одному ряду на ключ; `month` — запрошенный/текущий). `dry_run=true` не вызывает провайдера: возвращает число ключей, число батчей и `estimated_units = 20 × батчи`. Метрики используются в приоритизации: при построении анализа/списка ключей проекта, если для ключа есть строка `keyword_metrics`, `difficulty`/`intents`/`trends` доступны без запроса; в бриф попадает блок метрик кластера из БД/снимка.
3. **Обзор домена.** `domain` по умолчанию — `project.site_domain`; если домена нет — `422 validation_failed`. Домен нормализуется `normalize_domain` (`services/competitor_discovery.py`). `months` — 1..24; `history` — строки `domain_metrics_monthly` по месяцам по возрастанию; отсутствующие месяцы запрашиваются `trend/monthly`, текущий — `domain-summaries/monthly`; успешный частичный ответ даёт `warnings`, полный отказ обоих — `502 provider_error`. Обзор домена конкурента показывается в карточке конкурента и участвует в контексте рекомендации/брифа, если строки уже есть в БД (в прогоне — чтение БД без provider-вызовов).
4. **Backlinks overview.** Вызов 45 units за запрос; результат пишется в `domain_backlinks` (последний на домен) и возвращается с `fetched_at`. В автопоиске (`services/competitor_discovery_service.py`) после первого скоринга берутся до `SEMRUSH_BACKLINKS_CANDIDATES_LIMIT = 10` кандидатов с наибольшим `score`; для каждого (если модуль semrush активен) запрашивается обзор (кэш 6 ч); `authority = min(score/100, 1)` передаётся в `score_candidate(..., authority=...)` с весом `WEIGHT_BACKLINKS = 0.10`, который перераспределяется пропорционально только между присутствующими сигналами; без authority формула и баллы не меняются. `signals` кандидата получает `backlinks_score`, `backlinks_domains`; ошибки и пауза дают статус `source_statuses["semrush_backlinks"]` (`success`/`empty`/`error`/`disabled`/`skipped`) и не отменяют автопоиск. В `_reason` добавляется фраза про авторитет. В снимок и рекомендацию/бриф данные попадают из `domain_backlinks` по доменам конкурентов (только чтение БД).
5. **SERP-фичи.** `keyword` по умолчанию — главный запрос проекта (`main_query`); `limit` 1..100, по умолчанию 10 (контроль стоимости: 20 units/строка). `paa_present`/`ai_overview_present` вычисляются по совокупности `keyword_serp_features`/`serp_feature` строк и по факту возврата соответствующих кодов; факт из поля `Fk/Fp` текущих отчётов (фича 1) сохраняется в снимке без отдельного запроса. `AnalysisSerpPatterns` дополняется агрегатом фич, `get_run_analysis` и бриф используют его; детальный список результатов доступен через endpoint/инструмент и хранится в `semrush_insights`.

Интеграция возможностей 6–9 с анализом/брифом/мониторингом описана в разделе 9.

## 8. Данные и миграция

Миграция `backend/alembic/versions/0010_semrush_v4.py` (`revision="0010"`, `down_revision="0009"`), только добавление таблиц и индексов, существующие таблицы не меняются:

- `keyword_metrics`: `id`, `project_id` FK `projects.id` on delete cascade (индекс), `keyword` text, `keyword_norm` text, `month` varchar(7), `search_volume` int null, `cpc` float null, `keyword_difficulty` int null, `competitive_density` float null, `intents` JSONB (список), `trends` JSONB (список int), `serp_features` JSONB (список), `source` varchar(32) default `semrush`, `fetched_at` timestamptz; unique `(project_id, keyword_norm, month)`.
- `domain_metrics_monthly`: `id`, `project_id` FK cascade (индекс), `domain` varchar(255), `month` varchar(7), `rank` int null, `organic_positions` int null, `organic_traffic` int null, `positions_top3` int null, `positions_top4_10` int null, `positions_top11_20` int null, `new_keywords` int null, `lost_keywords` int null, `branded_traffic` int null, `fetched_at`; unique `(project_id, domain, month)`.
- `domain_backlinks`: `id`, `project_id` FK cascade (индекс), `domain` varchar(255), `score` float null, `backlinks_count` int null, `domains_count` int null, `follows` int null, `nofollows` int null, `new_backlinks` int null, `lost_backlinks` int null, `fetched_at`; unique `(project_id, domain)`.
- `semrush_insights`: `id`, `project_id` FK cascade (индекс), `kind` varchar(32) (`gap`, `pages`, `url_keywords`, `changes_keywords`, `changes_pages`, `serp_results`), `subject` varchar(512) (домен конкурента, URL, ключ, домен), `payload` JSONB (нормализованный список строк/ответ), `fetched_at`; unique `(project_id, kind, subject)`; индекс `(project_id, kind)`.

Модели — новый `backend/research_panel/models/semrush.py` (4 класса) и регистрация в `models/__init__.py`, репозиторий `backend/research_panel/repositories/semrush.py` (get/upsert по уникальному ключу, список по kind, свежесть по `fetched_at`, удаление проекта каскадом). Очистка: при удалении проекта строки уходят каскадом; `services/maintenance.py` при чистке прогонов удаляет строки `semrush_insights`/`keyword_metrics`/`domain_*`, у которых `fetched_at` старше `retention_days` (согласованно с `purge_expired`). Downgrade удаляет таблицы в обратном порядке; данные снимков и настройки не затрагиваются. `test_migrations.py` обновляется: ожидаемые таблицы и head.

Снимок и схемы (без миграции, JSONB и аддитивные поля Pydantic):

- `DemandKeyword`, `DomainKeyword`, `DemandItem`: `intents`, `position_previous`, `position_change`, `serp_features`, `trends`, `traffic` (где применимо), `paa`, `ai_overview`; все с дефолтами.
- `services/research.py`: payload спроса/доменов дополняется этими полями; `snapshot.data["competitors"][*]` получает `backlinks_score`, `backlinks_count`, `backlinks_domains`, `domain_rank`, `organic_traffic` из БД, если есть; новый блок `snapshot.data["semrush"]` с фактами SERP-фич по запросу (из фичи 1) — только при наличии данных.
- `schemas/analysis.py`: `AnalysisKeyword` — `position_previous`, `traffic`, `serp_features`, `trends`, `intents`; `AnalysisGap` — `own_url`, `competitor_url`, `keyword_difficulty`, `intents`, `source` (`snapshot`/`semrush_gap`); `AnalysisCluster` — `target_pages: list[AnalysisTargetPage]` (`url`, `organic_traffic`, `traffic_percent`, `intent_breakdown`); `AnalysisSerpPatterns` — `serp_features: list[str]`, `paa_present: bool | None`, `ai_overview_present: bool | None`; `RunAnalysis` — `quick_wins: list[AnalysisQuickWin]` (`keyword`, `position`, `position_previous`, `url`, `volume`, `market`/`source`), `sources`/`insights_fetched_at` при необходимости. Все новые поля с `default_factory`/`None`, поэтому старые снимки и тесты валидны.
- `schemas/brief.py`: `ContentBriefCreate` — необязательный `target_url` (нормализованный URL, проверка формата); `BriefPayload` не меняется, чтобы не ломать валидацию ответа LLM; контекст промпта дополняется.
- `services/degradation.py`: `LOST_METRICS["semrush"]` расширяется: `("kd", "traffic", "google_volume", "questions", "intents", "serp_features", "trends", "backlinks", "domain_overview", "gap", "pages", "url_keywords", "position_changes")`; `METRIC_TITLES` — русские подписи. Существующие ключи и порядок сохраняются, тесты деградации обновляются.

## 9. Интеграция в анализ, брифы, рекомендации и мониторинг

- **Анализ остаётся детерминированным.** `services/keyword_analysis/build.py` получает дополнительный вход `semrush` (payload'ы сохранённых insight'ов проекта: gap, pages, url_keywords, changes, serp_results, а также строки `keyword_metrics`). `RunService.get_analysis` читает их репозиторием и передаёт в `build_analysis`; результат зависит только от снимка и БД, без сетевых вызовов и LLM. Старые снимки без insight'ов дают прежний результат.
- **Разрывы.** Строки Keyword Gap (`MISSING`→`missing`, `WEAK`→`weak`, `STRONG`→`strong`; `COMMON` не разрыв и в gaps не попадает) сливаются с разрывами снимка по ключу: существующая строка обогащается `own_url`, `competitor_url`, `keyword_difficulty`, `intents`, `source="semrush_gap"`, новая строка добавляется, если ключ релевантен теме (существующие фильтры `keyword_analysis` не ослабляются) и есть позиция/частотность. `priority` считается существующей формулой (`scoring.py`), `reason` дополняется URL/позициями.
- **Кластеры и страницы.** Top pages из `semrush_insights` сопоставляются кластеру правилом по URL: путь страницы нормализуется (`keyword_analysis/text.py`), страница подходит кластеру, если в её пути встречается главный ключ (значащие токены) или не меньше двух токенов кластерных ключей; берутся до трёх страниц по убыванию `organic_traffic`. `AnalysisCluster.target_pages` заполняется этими строками; при совпадении ключей URL с ключами кластера (по сохранённым `url_keywords`) выставляется признак возможной каннибализации в `reason`/поле `cannibalization` (аддитивно).
- **Быстрые победы 8–20.** Из `changes_keywords` берутся строки с `position` в диапазоне 8..20 и `change` в `rise`/`new`; при наличии `volume` из анализа/`keyword_metrics` сортировка по частотности, лимит 20. `RunAnalysis.quick_wins` возвращается в `GET /api/runs/{run_id}/analysis`, MCP `get_run_analysis` (секция `quick_wins` добавляется в `ANALYSIS_SECTIONS` и `get_run_analysis` возвращает её по умолчанию), используется в рекомендации (`quick_wins` prompt-блок) и в брифе (`checklist`). Если insight'ов нет — список пуст.
- **Бриф.** `build_brief_prompt` (`services/brief.py`) дополняется блоками: SERP-фичи запроса (PAA/AI Overview и коды фич), метрики кластера (Kd/CPC/intents/trends из снимка/`keyword_metrics`), существующие страницы кластера (`target_pages`), ключи URL при переданном `target_url` (из `url_keywords`), конкуренты с авторитетом/трафиком при наличии. `ContentBriefCreate.target_url` — необязательное поле только для промпта: URL подставляется в `brief.prompt` (он уже хранится у записи), отдельной колонки в `content_briefs` не заводим, `BriefPayload` не меняется. Бриф не вызывает SemRush сам: при отсутствии сохранённых данных блоки просто отсутствуют.
- **Рекомендация.** `build_prompt` (`services/recommendation.py`) получает в блоке конкурентов `backlinks_score`, `backlinks_count`, `domains_count`, обзор домена (`rank`, `organic_traffic`, `organic_positions`), SERP-фичи и быстрые победы из анализа; LLM-схема `RecommendationPayload` не меняется. Если данных нет — prompt как раньше.
- **Автопоиск.** Добавляется стадия backlinks (раздел 7, фича 4) и источник `semrush_backlinks` в `source_statuses`/`stats`; существующие сигналы и автодобавление не меняются. `discover_competitors` и REST-тело не получают новых обязательных параметров.
- **Мониторинг.** Дефолтный `get_monitoring_diff`/`MonitoringDiffRead` и `services/diff.py` не меняются. Страница мониторинга дополнительно запрашивает `GET .../semrush/changes` (блок «Изменения позиций SemRush» с фильтрами `new/lost/rise/fall` и переключателем keywords/pages); это on-demand, кэшируется и не создаёт расходов, пока пользователь не обновит данные. `run_monitoring` не добавляет v4-вызовов автоматически.

## 10. API и MCP: общие формы

REST (`api/semrush.py`, под `/api`):

- `POST /api/projects/{project_id}/semrush/keyword-metrics` — тело `KeywordMetricsRequest` (`query_ids: list[int] | None`, `keywords: list[str] | None`, `month: str | None`, `refresh: bool = false`, `dry_run: bool = false`), ответ `KeywordMetricsRead` (`items`, `missing`, `requests`, `dry_run`, `estimated_units`, `fetched_at`, `warnings`).
- `GET /api/projects/{project_id}/semrush/domains/{domain}/overview?months=12&refresh=false` → `DomainOverviewRead`.
- `GET /api/projects/{project_id}/semrush/domains/{domain}/backlinks?refresh=false` → `DomainBacklinksRead`.
- `GET /api/projects/{project_id}/semrush/serp?keyword=&limit=10&month=&refresh=false` → `SerpFeaturesRead`.
- `GET /api/projects/{project_id}/semrush/gap?competitor=&gap_type=missing&limit=50&offset=0&month=&refresh=false&dry_run=false` → `KeywordGapRead`.
- `GET /api/projects/{project_id}/semrush/domains/{domain}/pages?limit=100&offset=0&month=&refresh=false` → `DomainPagesRead`.
- `GET /api/projects/{project_id}/semrush/url-keywords?url=&limit=100&offset=0&month=&refresh=false` → `UrlKeywordsRead`.
- `GET /api/projects/{project_id}/semrush/changes?kind=keywords&change=&domain=&limit=100&offset=0&month=&refresh=false` → `PositionChangesRead`.

Все ответы — Pydantic-схемы с `description`/`examples` (стиль `schemas/analysis.py`); секретов в ответах нет. Ошибки: `401 unauthorized`, `404 not_found` (проект/домен субъекта не найден), `422 validation_failed` (параметры, домен/URL/ключ не из проекта, `module_not_available` — код в `code`, `details.module="semrush"`), `502 provider_error` (`details.provider`, `details.code`). `GET`-эндпоинты только читают/кэшируют и не пишут аудит; `POST keyword-metrics` — тоже операция чтения провайдера, аудит не пишется (как у прогонов чтения); изменения данных проекта отсутствуют.

MCP (`mcp-server/research_panel_mcp/tools/semrush.py`):

- `get_keyword_metrics(project_id, query_ids=None, keywords=None, month=None, refresh=False, dry_run=False)`;
- `get_domain_overview(project_id, domain=None, months=12, refresh=False)`;
- `get_domain_backlinks(project_id, domain=None, refresh=False)`;
- `get_serp_features(project_id, keyword=None, limit=10, month=None, refresh=False)`;
- `get_keyword_gap(project_id, competitor, gap_type="missing", limit=50, offset=0, month=None, refresh=False, dry_run=False)`;
- `get_domain_pages(project_id, domain=None, limit=100, offset=0, month=None, refresh=False)`;
- `get_url_keywords(project_id, url, limit=100, offset=0, month=None, refresh=False)`;
- `get_position_changes(project_id, kind="keywords", change=None, domain=None, limit=100, offset=0, month=None, refresh=False)`.

Tool-описания — по-русски, с ограничениями `Field(ge/le)`, без секретов в аргументах. Ошибки домена — через `domain_errors()` (код в начале текста, `details` — JSON), `validation_error()` для локальных проверок. Инструменты read-only, аудит не пишут; в `docs/mcp.md` добавляется раздел «SemRush-инсайты (`tools/semrush.py`)» с таблицей параметров и примерами. `tools/analysis.py` обновляется под новые секции/поля, `tools/settings.py` — под `api_key_v4`/`api_version` в настройках и проверке, `tools/discovery.py` — под источник `semrush_backlinks` в `source_statuses`/`stats`.

## 11. Интерфейс

Тёмная визуальная система референса (`frontend/src/index.css`, `tailwind.config.ts`): поверхности `#080808`/`#111113`/`#18191B`, рамка `#242426`, контролы `#161618`/`#2A2A2C`, акценты `#68A0F8`/`#48C880`/`#FF812E`/`#F0C020`/`#B898F8`, ошибка `#FF4040`, радиус карточек 16 px, без теней, градиентных кнопок и эмодзи, Inter, иконки lucide 1.5–2 px, подписи `--subtle`/`--muted` только по контрасту AA.

- **Модули** (`pages/modules.tsx`, `components/modules/module-settings-form.tsx`): форма строится из manifest, поэтому появляются поля `api_key_v4` (секрет, маска, «Очистить»), `api_version` (select `auto`/`v4`/`v3` с подсказкой о deprecated v3), `base_url`, `proxy_url`. Кнопка «Проверить» показывает остаток units или ошибку. Для `api_version=auto` подсказка объясняет выбор версии по наличию ключей.
- **Конкуренты** (`pages/competitors.tsx`, `components/competitors/competitors-table.tsx`, новый `components/competitors/competitor-semrush-panel.tsx`): в строке/карточке конкурента — кнопка «SemRush»/«Обновить», обзор домена (rank, organic positions/traffic, позиции 1–3/4–10/11–20, новые/потерянные, branded), спарклайн/график истории месяцев, бэклинки (score, счётчики, follows/nofollows, новые/потерянные) и время данных. Ошибки модуля показываются как `module_not_available`, старые данные конкурентов остаются.
- **Анализ** (`components/research/analysis-tab.tsx`, `analysis-gaps.tsx`, `analysis-clusters.tsx`, `analysis-serp.tsx`, `analysis-keywords.tsx`, `analysis-metrics.tsx`, новый `components/research/semrush-insights.tsx`): в ключах — метрики (Kd, CPC, intents, trends, traffic, прошлые позиции), бейджи SERP-фич PAA/AI Overview; в разрывах — URL сторон, Kd, интенты, источник `semrush_gap`; в кластерах — целевые страницы и признак каннибализации; вкладка SERP — агрегат фич и детальная выдача по запросу; блок «Быстрые победы 8–20»; панель «Ключи URL» с полем URL и списком ключей/позиций для оценки черновика. Загрузка по кнопке, состояния загрузки/ошибки/пусто, подпись «по данным SemRush от … / сохранено».
- **Бриф** (`components/research/brief-view.tsx`, `brief-create-dialog.tsx`): отображаются SERP-фичи и метрики, если они были в контексте; поле `target_url` в диалоге создания брифа (необязательное; уходит в `POST /api/runs/{run_id}/briefs`).
- **Мониторинг** (`pages/monitoring.tsx`, `components/monitoring/monitoring-diff.tsx`, `monitoring-charts.tsx`, новый `components/monitoring/semrush-changes.tsx`): блок изменений позиций SemRush (keywords/pages, фильтры new/lost/rise/fall), диаграмма истории обзора домена из сохранённых строк; diff снимков не меняется.
- **Настройки** (`pages/settings.tsx`, `components/settings/provider-spend-card.tsx`): в расходах видны операции v4 и их ставки; подсказка, что ставки — единицы SemRush, переопределяются в `provider_spend_rates`.
- **Хуки и типы**: `frontend/src/api/hooks/use-semrush.ts`, `api/types.ts`, `api/query-keys.ts`; кэширование react-query ключами с project/domain/params/refresh. Адаптив 360/768/1024/1440, таблицы на мобильном прокручиваются внутри контейнера, `focus-visible`, `aria-live` для загрузки/ошибок, цели 44×44 px, `prefers-reduced-motion`. Светлая тема и редизайн рейла не входят.

## 12. Риски и Trade-offs

- **Неизвестные v4-пути.** Часть текущих отчётов и endpoint проверки ключа не имеют подтверждённого пути в брифе; закрывается сверкой в 1.1 и тестовыми фикстурами. До подтверждения метод v4 недоступен и даёт `invalid_response`; v3-режим остаётся рабочим.
- **Тарифы.** Ставки v4 зашиты как дефолты (единицы SemRush) и параметризуются; `changes`-эндпоинты приняты по семейству organic-search до подтверждения. Ошибка в ставке не ломает функциональность, но искажает лимит расходов; `provider_spend_rates` и предупреждение при 80% смягчают.
- **Списание по строкам.** Зависит от корректного подсчёта строк в JSON; проверяется тестами и первым реальным запросом. Проектная проверка `projected` может отказать в запросе раньше, чем реально потратится меньше units (консервативно), это осознанный выбор в пользу лимита.
- **Раздельные ключи и `auto`.** Пользователь, добавивший v4-ключ, сразу уходит на v4; плохой ключ блокирует модуль cooldown'ом. Явный `api_version=v3`/удаление ключа v4 возвращает v3; в UI и документации это описано.
- **Стоимость новых отчётов.** Gap и SERP-результаты billable per row; лимиты строк, `dry_run`, кэш, сохранение результатов и лимиты расходов ограничивают расход. Автопоиск ограничивает backlinks 10 кандидатами; иначе было бы до 30 × 45 = 1350 units за запуск.
- **Смешение данных в анализе.** Анализ зависит от сохранённых insight'ов проекта; при их отсутствии/устаревании `quick_wins`/`target_pages`/gap-обогащение пусты. В ответе и UI видны `source`/`fetched_at`; тесты фиксируют одинаковый результат при одинаковых БД-данных.
- **Кэш и свежесть.** БД-кэш живёт массово дольше Redis-кэша; обновление — только `refresh=true` или истечение TTL. Месячные данные могут отставать до TTL (6 ч по умолчанию); в UI показывается время.
- **Старые тесты.** Расширение `LOST_METRICS["semrush"]`, новые поля снимков/анализа, `configured` для SemRush и `required=false` у секретов требуют правки существующих тестов (`test_modules.py`, `test_providers_semrush.py`, `test_research_degradation.py`, `test_keyword_analysis.py` и др.) без изменения поведения по умолчанию: при `api_key` и `auto` используется v3, пока v4-ключ не задан; в v4-режиме тесты используют JSON-фикстуры.
- **Новые таблицы.** Растут с числом проектов; очистка по `retention_days` и каскад проекта; индексы под запросы `(project_id, kind, subject)`. Миграция обратима, данные не переносятся.

## 13. Открытые вопросы и принятые ответы

- **Отдельный ключ v4?** Да: по условию задачи ключи v4 отдельные. Введены `api_key_v4` и `api_version`; v3-ключ остаётся для переходного периода.
- **Режим по умолчанию.** `auto`: v4 при наличии `api_key_v4`, иначе v3. Это сохраняет работу существующих установок после обновления и переводит на v4 при добавлении ключа.
- **Где хранится ключ v4.** В `service_settings.extra["api_key_v4_encrypted"]`, шифрование `SecretCipher`; схема таблицы не меняется, секрет write-only.
- **Сколько стоит строка.** Для `organic-search/keywords|pages/changes` цена в брифе не указана; принято 10 units за строку (семейство organic-search) с переопределением через `provider_spend_rates`; подтвердить по тарифам до релиза.
- **Точные пути v4 для `phrase_*` и `domain_organic_organic`, endpoint проверки ключа.** В брифе не приведены; фиксируются в задаче 1.1 по официальному справочнику v4, затем в `docs/providers.md` и фикстурах. До подтверждения соответствующие методы в v4 не выполняют сетевой вызов.
- **`scope` для `domain_organic`.** Принято `scope=DOMAIN` для домена и `scope=PAGE` для URL на одном endpoint `/organic-search/keywords/monthly`; подтвердить в 1.1.
- **Тарификация ретраев.** Неуспешные ответы v4 (4xx/5xx, таймауты) credits не увеличивают; успешный 200 — увеличивает по фактическим строкам. Для v3 поведение прежнее.
- **Разрыв `COMMON`.** В `gaps` не попадает (не разрыв), доступен в ответе gap как справочный тип; по умолчанию запрашивается только `MISSING`.
- **Кэш в БД vs Redis.** Свежесть по `fetched_at` в пределах `provider_cache_ttl_seconds`; `refresh=true` обходит оба кэша. Это даёт бесплатный повтор и избавляет от лишнего расхода при закрытии/открытии UI.
- **Хранение `target_url` брифа.** Отдельной колонки в `content_briefs` не заводим: URL передаётся в промпт и остаётся в сохранённом `brief.prompt`; таблица не меняется.
- **Capability.** Новые возможности — capability `insights` только у SemRush; отдельная capability на каждую фичу не вводится, чтобы не плодить фиктивные маршруты.

## 14. План миграции и откат

1. Миграция `0010_semrush_v4`: таблицы `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights`; модели, репозиторий, обновление `test_migrations.py`. Данные не переносятся.
2. v4-клиент и маппинг: `semrush_v4.py`, расширение `semrush.py`/`base.py`; сверка путей v4 (1.1), фикстуры JSON, перевод семи отчётов; `api_version`/`api_key_v4` в manifest, `ModuleService`, `ServiceConfigService`, `settings.py`, `schemas/settings.py`.
3. Транспорт и деньги: `operation_for_path`, `projected_credits`/строка-списание в `http.py`, `check(projected=...)` в `CreditMeter`/`SpendMeter`/`SpendService`, v4-операции в `DEFAULT_PROVIDER_SPEND_RATES`, тесты.
4. Интеграция в прогон: модель `device` в вызовах провайдера, новые поля в снимке/анализе/брифах/рекомендациях, `LOST_METRICS`, `quick_wins`/`target_pages`/слияние gap; обновление существующих тестов.
5. Возможности 2–9: `semrush_insights.py`, `models/semrush.py`, `repositories/semrush.py`, `schemas/semrush.py`, `api/semrush.py`, MCP `tools/semrush.py`; backlinks в автопоиске; `target_url` в брифе.
6. UI: «Модули» (новые поля), конкуренты, анализ, мониторинг, настройки расходов, хуки/типы, тесты vitest.
7. Документация: `docs/providers.md`, `mcp.md`, `analysis.md`, `operations.md`, `modules.md`, `roadmap.md`, `MAP.md`, `ARCHITECTURE.md`, примеры запросов/расходов.

Откат:

- Код возвращается к предыдущему состоянию; миграция `0010` имеет обратимый downgrade (удаление 4 таблиц). Снимки, настройки, ключи и расходы остаются.
- Пока v3 не отключён, откат на v3 возможен без отката кода: `api_version: "v3"` в `PATCH /api/modules/semrush` (или удаление `api_key_v4` при `auto`); ключ v3 сохранён.
- Новые настройки (`api_key_v4`, `api_version`) и операции расходов старым кодом не читаются и не ломают его (ключ v4 остаётся в `extra`, ставки v4 — в `provider_spend_rates`); неизвестные операции в `operation_rate` дают 1.0 по умолчанию.
- v4-данные в новых таблицах при откате кода не используются; старые снимки и анализ продолжают работать без новых полей.

## Подтверждено по документации (22.12.2026)

Официальные страницы SemRush API проверены через архивные копии (`web.archive.org`, снимки от 08.08.2026–17.12.2026, включая сохранённые 22.12.2026): `developer.semrush.com/api/v4/seo/keyword-reports/`, `/seo/domain-analytics/`, `/seo/backlinks/`, `/seo/overview/`, `/get-started/authorization/`, `/get-started/api-units-balance/`, `/migrate-to-version-4/v3-v4-comparison-reference/`. Прямой доступ к `developer.semrush.com` с IP РФ возвращает HTTP 448, поэтому сверка шла по архиву официальных страниц.

Подтверждённые пути, параметры и ставки:

| Метод | v4 endpoint | Тарификация | Основные параметры |
|---|---|---|---|
| `domain_organic` | `GET /apis/v4/domain-analytics/v1/organic-search/keywords/monthly` | 10/строка | `url`, `scope=ROOT_DOMAIN`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields`, `order_by`, `direction`, `filter` |
| `phrase_organic` | `GET /apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly` | 10/строка | `keyword`, `country`, `device_type`, `month`, `position_type=ORGANIC`, `limit`, `offset`, `fields` |
| `domain_organic_organic` | `GET /apis/v4/domain-analytics/v1/organic-search/competitors/monthly` | 40/строка | `domain`, `country`, `device_type`, `month`, `limit`, `offset`, `fields`, `order_by`, `direction` |
| `phrase_fullsearch` | `GET /apis/v4/keywords/v1/ideas/broad-match` | 40/строка | `keyword`, `country`, `limit` (1..1000), `offset`, `order_by=search_volume`, `direction=DESC`, `filter`, `is_question`, `format` |
| `phrase_related` | `GET /apis/v4/keywords/v1/ideas/related` | 40/строка | как broad-match, плюс `relevance` в строке ответа |
| `phrase_questions` | `GET /apis/v4/keywords/v1/ideas/broad-match` с `is_question=true` | 40/строка | как broad-match и `is_question=true` |
| `phrase_this` | `GET /apis/v4/keywords/v1/metrics` | 20/запрос | `keyword`, `country`, `month`, `format` |
| проверка ключа v4 | `GET /apis/v4/domain-analytics/v1/meta/countries` (бесплатный) | 0 | заголовок `Authorization: Apikey <key>`; остаток units v4 через API не отдаётся |

Прочие подтверждённые endpoint'ы для этапов 3–4: `/apis/v4/domain-analytics/v1/domain-summaries/monthly` (10/запрос), `/apis/v4/domain-analytics/v1/domain-summaries/trend/monthly` (10/строка, путь исправлен с `/trend/monthly`), `/apis/v4/backlinks/v1/overview` (45/запрос), `/apis/v4/keywords/v1/metrics` (20/запрос), `/apis/v4/domain-analytics/v1/keywords/gap/monthly` (20/строка), `/apis/v4/domain-analytics/v1/organic-search/pages/monthly` (10/строка), `/apis/v4/domain-analytics/v1/organic-search/keywords/monthly` (10/строка), `/apis/v4/domain-analytics/v1/organic-search/keywords/changes/monthly` (20/строка), `/apis/v4/domain-analytics/v1/organic-search/pages/changes/monthly` (20/строка), `/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly` (10/строка), `/apis/v4/domain-analytics/v1/organic-search/competitors/monthly` (40/строка).

Отличия от предположений выше:

- `phrase_organic` идёт через `/apis/v4/domain-analytics/v1/keywords/organic-search/serp-results/monthly` (10/строка, а не 20), `domain_organic_organic` — через `/organic-search/competitors/monthly` (40/строка), `phrase_fullsearch`/`phrase_related` — через `/keywords/v1/ideas/broad-match` и `/ideas/related` (40/строка), `phrase_questions` подтверждён как broad-match с `is_question=true`.
- Ставки `changes` — 20 units за строку, `serp-results` — 10 units за строку (не 10 и 20, как предполагалось в разделе 6); ставки `ideas` — 40, `competitors` — 40. Дефолты `DEFAULT_PROVIDER_SPEND_RATES` исправлены.
- Канонические значения v4: `device_type` — `DESKTOP`/`MOBILE` (верхний регистр), `scope` — `ROOT_DOMAIN`/`SUBDOMAIN`/`SUBFOLDER`/`PAGE`, `position_type` — `ORGANIC`/`SERP_FEATURE`. `country` регистронезависим (двухбуквенный ISO, `gb` вместо `uk`). `month` — `YYYY-MM`.
- Ответ v4: `{"meta": {"success": true, "status_code": 200, "request_id": ...}, "data": [...] | {...}}`; ошибка: `{"meta": {"success": false, ...}, "error": {"code", "message", "retryable", "details"}}`; статусы 400, 401, 403, 404, 409, 429, 499, 500, 501, 503, 504. HTTP 448 с IP РФ — геоблокировка (как и раньше).
- Поля строк domain-отчётов: `keyword`, `position`, `position_previous`, `position_difference`, `volume`, `cpc {value, currency="USD"}`, `keyword_difficulty`, `competition_density` (0–100), `results`, `url`, `traffic`, `traffic_percent`, `trends`, `intents` (COMMERCIAL/INFORMATIONAL/NAVIGATIONAL/TRANSACTIONAL), `keyword_serp_features` (включая `PEOPLE_ALSO_ASK`, `AI_OVERVIEW`), `is_serp_feature`, `serp_feature`, `type`. В моделях `cpc` приводится к USD (центы metrics делятся на 100), `competition` — к 0–1 (`competitive_density` делится на 100), интенты и SERP-фичи нормализуются в нижний регистр.
- В ответе `keywords/v1/metrics` при отсутствии данных `data` содержит только пустые `intents`, `trends`, `serp_features`; такой ответ трактуется как `None` для `phrase_this`. `cpc` в metrics/ideas — целые USD-центы.
- Официальная страница «API unit balance» от 09.12.2026 больше не публикует endpoint остатка units (только раздел Subscription info в кабинете); старый `countapiunits.html` относится к v3. Поэтому проверка ключа v4 использует подтверждённый бесплатный `/apis/v4/domain-analytics/v1/meta/countries` с заголовком `Authorization: Apikey <key>` и возвращает `ok` с сообщением «Ключ SemRush v4 принят» без остатка units. Балансовый endpoint остатка units v4 остаётся неподтверждённым.
- Неподтверждённых путей среди семи текущих отчётов не осталось.
