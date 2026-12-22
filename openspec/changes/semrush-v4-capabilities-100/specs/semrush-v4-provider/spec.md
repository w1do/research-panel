# Spec Delta: semrush-v4-provider (#100)

Статус: **предложено.** Сценарии описывают целевое поведение модуля SemRush на API v4.

## ADDED Requirements

### Requirement: Клиент API v4 и защита ключа

Система SHALL выполнять запросы SemRush v4 на базовый URL модуля с путём `/apis/v4/...`, заголовком `Authorization: Apikey <key>` и JSON-телом ответа. Ключ v4 MUST передаваться только заголовком и MUST NOT попадать в URL, параметры запроса, ключ кэша, логи, текст ошибок, ответы REST и MCP. Транспорт, ретраи, лимитер, кэш и учёт расходов MUST использовать существующие `HttpTransport`, `Cache`, `RateLimiter`, `SpendMeter` модуля semrush.

#### Scenario: Запрос v4
- **WHEN** модуль semrush активен в режиме v4 и вызывается любой отчёт модуля
- **THEN** запрос уходит на `{base_url}/apis/v4/...` с заголовком `Authorization: Apikey <key>` и параметрами `country`, `device_type`, `month`/`scope`/`limit`/`offset`/фильтрами по отчёту; в query-параметрах ключа нет

#### Scenario: Ключ не раскрывается
- **WHEN** выполнены запрос, проверка соединения, ошибка провайдера или чтение настроек модуля
- **THEN** значение ключа v4 отсутствует в URL, кэш-ключе, логах, `message`/`details` ошибок и в ответах `GET /api/modules/semrush`, `GET /api/settings/services/semrush`, `PATCH` и MCP `get_module`/`list_service_settings`; возвращается только маска или `null`

#### Scenario: Некорректный ответ
- **WHEN** v4 отвечает 200 с невалидным JSON или без ожидаемой структуры списка
- **THEN** провайдер поднимает `ProviderError` с видом `invalid_response`; ответ не кэшируется, прогон не валится целиком

### Requirement: Настройки модуля и переходный период v3/v4

Система SHALL иметь в manifest модуля `semrush` поле `api_key_v4` (секрет, только на запись), поле `api_version` со значениями `auto`, `v4`, `v3` (по умолчанию `auto`) и существующее поле `api_key` для ключа v3. Ключ v4 MUST храниться зашифрованным в `service_settings.extra["api_key_v4_encrypted"]`, версия — в `extra["api_version"]`; схема таблицы `service_settings` не меняется. Модуль MUST считаться настроенным по правилу выбранной версии; в `auto` используется v4 при заданном ключе v4, иначе v3 при заданном ключе v3. Неизвестное значение версии MUST трактоваться как `auto`. Изменения настроек MUST писать аудит `settings.service.update`; успешная проверка и изменение настроек MUST снимать cooldown модуля.

#### Scenario: Сохранение ключа v4
- **WHEN** `PATCH /api/modules/semrush` передаёт `settings: {"api_key_v4": "v4-secret-1234", "api_version": "v4"}`
- **THEN** ключ шифруется в `extra.api_key_v4_encrypted`, `api_version` сохраняется в `extra`, ответ содержит `masked` вида `v4-…1234` и `value = null`, `configured = true` при включённом модуле, пишется `settings.service.update`

#### Scenario: Режим auto с прежним ключом
- **WHEN** у модуля задан только `api_key` (v3), `api_key_v4` пуст, `api_version = auto`
- **THEN** модуль `configured = true`, прогон идёт через v3 CSV как до изменения, запросы v4 не выполняются

#### Scenario: Нет ключа для выбранной версии
- **WHEN** `api_version = v4`, а `api_key_v4` пуст (или `api_version = v3`, а `api_key` пуст)
- **THEN** модуль `configured = false`, состояние `unconfigured`, адаптер не создаётся, SemRush-источник получает `disabled`, SemRush-инструменты отвечают `module_not_available`

#### Scenario: Сброс и валидация
- **WHEN** `settings` передаёт `api_key_v4: null` или `api_version: null`, либо неизвестный ключ/значение не из `options`/неверный тип
- **THEN** `null` очищает ключ v4 или возвращает `api_version = auto`; невалидное значение даёт `422 validation_failed`, настройки не меняются

#### Scenario: Переключение без автоперехода
- **WHEN** ключ v4 задан, но v4 отвечает ошибкой ключа или квоты
- **THEN** модуль уходит в cooldown; автоматического перехода на v3 в этом прогоне нет; после смены `api_version` на `v3` или удаления ключа v4 режим `auto` снова использует v3

### Requirement: Маппинг параметров v4

Система SHALL переводить `database` v3 в `country` v4 по каталогу регионов: российские регионы и регион по умолчанию дают `country=ru`, `gkv` — `ua`, `mns`/`gmns` — `by`, `gny` — `us`; неизвестное или пустое значение MUST давать `ru`. Параметр `device` проекта MUST переводиться в `device_type` (`desktop`/`mobile`, по умолчанию `desktop`). Месяц MUST передаваться в формате `YYYY-MM` (по умолчанию текущий месяц UTC), лимиты — через `limit`/`offset`; запрошенные строки MUST ограничиваться константами отчёта.

#### Scenario: Русский регион
- **WHEN** проект с регионом `msk`, `spb` или пустым регионом вызывает SemRush-отчёт в v4
- **THEN** в запросе `country=ru`

#### Scenario: Местный регион
- **WHEN** проект с регионом `gkv`, `mns` или `gny` вызывает SemRush-отчёт в v4
- **THEN** в запросе `country=ua`, `country=by` и `country=us` соответственно

#### Scenario: Устройство проекта
- **WHEN** у проекта `device = mobile` (или `desktop`) и вызывается SemRush-отчёт
- **THEN** в запросе `device_type=mobile` (или `desktop`); при отсутствии параметра используется `desktop`

#### Scenario: Месяц и лимиты
- **WHEN** запрошен отчёт с явным `month` и `limit` (или без них)
- **THEN** `month` уходит в `YYYY-MM` (по умолчанию текущий месяц UTC), `limit`/`offset` уходят в запрос и не превышают допустимых максимумов; неверный формат месяца даёт `422 validation_failed` в API/MCP

### Requirement: Семь текущих отчётов без потери поведения

Система SHALL сохранять методы `domain_organic`, `phrase_fullsearch`, `phrase_related`, `phrase_questions`, `phrase_this`, `domain_organic_organic`, `phrase_organic` с прежними сигнатурами и типами результата (`DomainKeyword`, `DemandKeyword`, `CompetitorDomain`, `PhraseCompetitor`, `DemandKeyword | None`). В v4-режиме методы MUST возвращать нормализованные данные v4 с теми же полями; пустой результат MUST быть `[]`/`None`, а не ошибкой; лимиты MUST соблюдаться. Точные v4-пути и поля этих отчётов MUST быть сверены со справочником v4 до их включения (задача 1.1).

#### Scenario: domain_organic
- **WHEN** вызывается `domain_organic(domain, database, limit, device)` в v4-режиме
- **THEN** возвращаются `DomainKeyword` с `keyword`, `position`, `volume`, `url`, `traffic`, `source="semrush"` и новыми полями (intents, difficulty, position_previous, serp_features, trends — если v4 их отдал); старые поля совпадают по смыслу с v3

#### Scenario: Demand-отчёт
- **WHEN** вызывается `phrase_fullsearch`, `phrase_related` или `phrase_questions` в v4-режиме
- **THEN** возвращаются `DemandKeyword` с `keyword`, `volume`, `cpc`, `difficulty`, `competition`, `results`, `serp_intent` и новыми полями, порядок для `phrase_fullsearch` — по убыванию частотности

#### Scenario: phrase_organic и phrase_this
- **WHEN** вызываются `phrase_organic` и `phrase_this` в v4-режиме
- **THEN** `phrase_organic` возвращает домены с позицией, URL и доменом (без пустых/нулевых позиций), `phrase_this` возвращает один `DemandKeyword` или `None`, если запись не найдена

#### Scenario: Пустой ответ
- **WHEN** v4 вернул 200 с пустым списком записей
- **THEN** метод возвращает `[]` (или `None` для `phrase_this`), в лог пишется INFO с признаком пустого результата, ошибка не поднимается и деградация не включается

#### Scenario: v3-режим
- **WHEN** `api_version = v3` или `api_version = auto` без ключа v4
- **THEN** методы выполняют прежние v3 CSV-запросы и возвращают прежние результаты; поведение и тесты v3 сохраняются

### Requirement: Проверка соединения

Система SHALL проверять ключ v4 и, если v4 возвращает остаток units, сообщать его в `CheckResult.message`; проверка MUST использовать выбранную версию, не использовать кэш и ретраи 429, не списывать отчётные units и MUST возвращать `warning` с кодом `not_configured` без сетевого вызова при пустом ключе. Неверный ключ, квота, геоблокировка, недоступность и мусорный ответ MUST маппиться в коды `CheckCode`.

#### Scenario: Успешная проверка v4
- **WHEN** `POST /api/modules/semrush/test` или `test_service_connection` с сохранённым ключом v4
- **THEN** возвращается `status="ok"` и сообщение с остатком units v4 (или «Ключ SemRush v4 принят», если остаток не отдаётся); активный cooldown модуля снимается

#### Scenario: Ошибки проверки
- **WHEN** v4 отвечает 401/403, квотой, 448/геоблокировкой, 429 или 5xx/невалидным JSON
- **THEN** возвращается `status="error"` с кодом `auth_failed`, `quota_exceeded`, `geo_blocked`, `unavailable` или `invalid_response` соответственно; ключ не раскрывается

#### Scenario: Нет ключа
- **WHEN** у модуля нет ключа для выбранной версии
- **THEN** проверка возвращает `status="warning"` с кодом `not_configured` и не делает сетевой запрос

### Requirement: Ошибки, ретраи и cooldown

Система SHALL различать ошибки v4: `401/403` и неверный ключ — `AUTH`, `402`/квота — `QUOTA`, `429` после ретраев — `RATE_LIMIT`, `448`/геоблокировка — `GEO_BLOCKED`, прочие 4xx — `BAD_REQUEST`, 5xx/таймауты — `UNAVAILABLE`/`TIMEOUT`. `AUTH` и `QUOTA` MUST ставить cooldown модуля на 6 часов, исчерпание месячного лимита расходов — до начала следующего месяца UTC; `RATE_LIMIT` и таймауты MUST NOT ставить cooldown. Ретраи MUST использовать существующие `MAX_ATTEMPTS = 3` и `Retry-After` не более 30 секунд.

#### Scenario: 429 и частичный прогон
- **WHEN** в прогоне v4 отвечает 429 на все попытки
- **THEN** источник получает статус ошибки с кодом `rate_limit`, cooldown не включается, остальные источники продолжают работу, прогон получает статус `partial`, если другие источники дали данные

#### Scenario: Ошибка ключа и cooldown
- **WHEN** v4 отвечает 401/403 или QUOTA
- **THEN** источник получает статус ошибки с кодом `auth`/`quota`, модуль `semrush` ставится на паузу 6 часов; следующий вызов в пределах паузы не обращается к провайдеру и получает `error` с `code="cooldown"`

#### Scenario: Исчерпан лимит расходов
- **WHEN** месячный лимит расходов SemRush исчерпан
- **THEN** запрос не выполняется, возвращается `spend_limit`, модуль получает cooldown до начала следующего месяца UTC, в аудит пишется `spend.blocked`; после изменения лимита пауза снимается

#### Scenario: Временные ошибки
- **WHEN** v4 отвечает 5xx или таймаутом
- **THEN** транспорт повторяет запрос до 3 попыток с паузой; после исчерпания провайдер возвращает `unavailable`/`timeout`, cooldown не ставится; успешный повтор возвращает обычный результат

### Requirement: Кэш и повторный запрос без units

Система SHALL кэшировать успешные ответы v4 на TTL `provider_cache_ttl_seconds` (по умолчанию 6 часов) по ключу из пути `/apis/v4/...` и публичных параметров запроса, без заголовка авторизации и ключа. Кэш-ключ MUST различаться для разных `country`, `device_type`, `month`, `scope`, `limit`/`offset`, домена/ключа/URL, фильтров и сортировок. Ошибочные ответы MUST NOT кэшироваться. Повторный запрос из кэша MUST NOT тратить units, не проходить лимитер и проверку лимита расходов. `force_refresh`/`refresh=true` MUST обходить кэш и тарифицироваться.

#### Scenario: Повторный запрос
- **WHEN** два одинаковых v4-запроса выполнены в пределах TTL
- **THEN** второй ответ берётся из кэша, сетевой запрос не выполняется, units не списываются, запись `provider_spend` не увеличивается

#### Scenario: Разные параметры
- **WHEN** запросы отличаются `country`, `device_type`, `month`, `scope`, `limit`/`offset`, URL или фильтром
- **THEN** они дают разные ключи кэша и отдельные ответы; ответ для одного набора не подменяет другой

#### Scenario: Ошибка не кэшируется
- **WHEN** запрос вернул 429, 4xx, 5xx или невалидный JSON
- **THEN** значение не записывается в кэш; следующий запрос снова идёт к провайдеру

#### Scenario: Принудительное обновление
- **WHEN** запрос передан с `force_refresh=true` (в API/MCP — `refresh=true`)
- **THEN** кэш обходится, выполняется сетевой запрос и списываются units по правилам v4

### Requirement: Учёт расходов по ставкам v4

Система SHALL учитывать расходы SemRush v4 в единицах SemRush (1 кредит = 1 unit): за запрос — `keywords/v1/metrics` 20, `domain-summaries` 10, `backlinks overview` 45; за строку — `keyword gap` 20, `organic pages`/`keywords` 10, `trend` 10, `serp-results` 20; операции `changes` — по ставке семейства organic-search (10 за строку) с возможностью переопределения. Ставки MUST храниться в `DEFAULT_PROVIDER_SPEND_RATES["semrush"]` и переопределяться `provider_spend_rates`; операции v4 MUST быть видны в `get_spend_summary` в `by_operation`. До вызова MUST проверяться проектный максимум расхода (fixed или `rate × limit`), после успешного ответа MUST списываться фактическое значение (fixed или `rate × число строк`); кэш и ответы 401/403 MUST NOT списывать units; неуспешные ответы (4xx/5xx/таймауты) MUST NOT увеличивать credits.

#### Scenario: Списание за запрос
- **WHEN** выполнен `POST /api/projects/{id}/semrush/keyword-metrics` на один батч
- **THEN** в расходе появляется операция `v4_keyword_metrics` с 1 запросом и 20 кредитами (если ставка не переопределена), при 2 батчах — 2 запроса и 40 кредитов

#### Scenario: Списание за строки
- **WHEN** выполнен отчёт `keyword gap` со ставкой 20 за строку и v4 вернул 15 строк
- **THEN** списывается 300 кредитов (15 × 20) по операции `v4_keyword_gap`; пустой ответ списывает 0; при `limit=50` проектная проверка резервирует верхнюю границу 1000 credits

#### Scenario: Переопределение ставки
- **WHEN** в `provider_spend_rates` задано `{"semrush": {"v4_keyword_gap": 5}}`
- **THEN** списание и проверка лимита используют ставку 5 за строку, а не 20

#### Scenario: Лимит и кэш
- **WHEN** текущие кредиты SemRush плюс проектный максимум превышают месячный лимит
- **THEN** запрос не выполняется, возвращается `spend_limit_exceeded`/`spend_limit`; повторный запрос из кэша в лимит не упирается и units не тратит

#### Scenario: Неуспешный вызов
- **WHEN** v4 ответил 401, 403, 429, 500 или таймаутом
- **THEN** credits по этому вызову не увеличиваются

### Requirement: Выключенный и недоступный SemRush

Система SHALL сохранять изоляцию модуля: выключенный или ненастроенный `semrush` MUST исключаться из маршрутов до стадии, не создавать адаптер, не читать и не писать cooldown, не тратить таймауты; его источник получает `disabled`, прогон идёт на остальных модулях со статусом не хуже прежнего, а `degradation` перечисляет потерянные метрики SemRush, включая новые (intents, serp_features, trends, backlinks, domain_overview, gap, pages, url_keywords, position_changes). Включённый, но упавший SemRush MUST давать `partial`, а не отменять остальные источники. REST/MCP, относящиеся только к SemRush, MUST отвечать `module_not_available` без сетевых вызовов; остальные эндпоинты и инструменты MUST работать.

#### Scenario: SemRush выключен
- **WHEN** модуль `semrush` выключен и запускается прогон или автопоиск при включённых SerpAPI и Keys.so
- **THEN** адаптер SemRush не создаётся, его источник имеет статус `disabled` с `duration_ms = null`, запросов к SemRush и пауз нет; прогон/автопоиск завершается на других модулях, статус не хуже прежнего

#### Scenario: Нет ключа при включённом модуле
- **WHEN** модуль включён, но для выбранной версии нет ключа
- **THEN** состояние `unconfigured`, SemRush-источник `disabled`, `GET /api/projects/{id}/semrush/...` и MCP-инструменты SemRush отвечают `module_not_available`; остальные REST и MCP работают без ошибок

#### Scenario: Авария при включённом модуле
- **WHEN** SemRush включён и отвечает ошибкой/429 во время прогона
- **THEN** остальные источники продолжают работу, прогон получает `partial`, статус и код причины видны в `source_statuses`, `degradation` поясняет потерянные метрики; при `auth`/`quota` включается cooldown

#### Scenario: Сбой SemRush и REST/MCP
- **WHEN** модуль включён, cooldown активен или провайдер вернул ошибку, и вызван SemRush-эндпоинт/инструмент
- **THEN** ответ — `502 provider_error` с `details.provider="semrush"` и кодом (`cooldown`, `rate_limit`, `auth`, `quota`, `timeout` и т. п.); остальные эндпоинты и инструменты не затронуты
