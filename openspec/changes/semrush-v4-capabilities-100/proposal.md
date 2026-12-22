# Proposal

## Why

Модуль SemRush работает через API v3: `backend/research_panel/providers/semrush.py` шлёт GET на `https://api.semrush.com/?type=...&key=...&database=...&export_columns=...`, получает CSV и разбирает колонки по кодам (`Ph`, `Po`, `Nq`, `Kd`, `In` и другие). SemRush объявляет v3 устаревшим с 16.11.2026 и отключает его в конце 2027 года. Ключи v4 отдельные, запросы идут на `https://api.semrush.com/apis/v4/...` с заголовком `Authorization: Apikey <key>`, ответ — JSON, параметры — `country`, `device_type`, `month`, `scope`, `limit`/`offset`, фильтры и сортировки. Без перевода модуля на v4 панель теряет SemRush-источник при отключении v3 и не может пользоваться новыми отчётами.

Учёт расходов сейчас условный: в `DEFAULT_PROVIDER_SPEND_RATES` (`backend/research_panel/models/app_settings.py`) у SemRush все операции стоят 1 кредит за запрос, а `operation_for_path` (`backend/research_panel/providers/http.py`) для v3 берёт `type` из параметров. Реальные ставки v4 тарифицируются по-разному: за запрос (`keywords/v1/metrics` — 20 units, `domain-summaries` — 10, `backlinks overview` — 45) и за строку (`keyword gap` — 20, `organic pages`/`keywords` — 10, `trend` — 10, `serp-results` — 20). Действующий `CreditMeter` списывает одну сумму за запрос и не умеет считать по числу полученных строк.

Возможности, которые сейчас недоступны, закрывают дыры в анализе и конкурентной разведке:

- в текущих отчётах нет части метрик v4: множественных интентов, прошлых позиций, SERP-фич (PAA и факт AI Overview), динамики спроса; `domain_organic` запрашивает только `Ph,Po,Nq,Ur,Tr,Cp`;
- массовых метрик ключей проекта нет, приоритизация опирается на то, что случайно пришло в стадии demand;
- карточка конкурента не показывает обзор домена и историю, а скоринг `services/competitor_discovery.py` не учитывает авторитет и ссылочный профиль;
- разрывы и кластеры строятся только по снимку выдачи и ключам конкурентов; Keyword Gap, страницы домена, ключи конкретного URL и изменения позиций (новые/потерянные/рост/падение) не собираются, поэтому «быстрые победы 8–20» и сопоставление «кластер → страница» невозможны.

Модульная архитектура уже есть: `backend/research_panel/modules/manifest.py` описывает модуль `semrush` и его настройки, `providers/registry.py` строит только активные модули, `services/research.py` и `services/degradation.py` дают деградацию и статусы источников, `services/spend.py` — лимиты и расход. Новые возможности должны встроиться в эту схему: при выключенном или упавшем SemRush остальные модули и остальные эндпоинты продолжают работать, ошибки и 429 не валят прогон, повторный запрос берётся из кэша без списания units.

## What Changes

- **Клиент API v4.** Новый адаптер `backend/research_panel/providers/semrush_v4.py` внутри модуля `semrush`: заголовок `Authorization: Apikey <key>`, JSON, параметры `country`, `device_type`, `month`, `scope`, `limit`/`offset`, фильтры и сортировки. `providers/semrush.py` сохраняет класс `SemRushProvider` и сигнатуры методов, выбирает v3 или v4 по настройкам и отдаёт прежние модели (`DomainKeyword`, `DemandKeyword`, `CompetitorDomain`, `PhraseCompetitor`, `CheckResult`). Семь текущих отчётов (`domain_organic`, `phrase_fullsearch`, `phrase_related`, `phrase_questions`, `phrase_this`, `domain_organic_organic`, `phrase_organic`) переводятся на v4 без потери поведения. Маппинг: `database` → `country` по каталогу регионов (`services/regions.py`), `device` → `device_type`, лимиты → `limit`/`offset`.
- **Настройки модуля.** В manifest SemRush добавляются `api_key_v4` (секрет, только на запись) и `api_version` (`auto`/`v4`/`v3`, по умолчанию `auto`); существующий `api_key` остаётся ключом v3 на переходный период. Хранение — `service_settings`: `api_key_encrypted` для v3, `extra.api_key_v4_encrypted` и `extra.api_version` для v4-ключа и версии. `ModuleService` и `ServiceConfigService` начинают сохранять и маскировать произвольные секреты и option-ключи из manifest. Режим `auto`: есть `api_key_v4` — используется v4, иначе `api_key` — v3. Проверка соединения показывает остаток units v4, успешная проверка и смена настроек снимают cooldown.
- **Транспорт, кэш, лимитер, cooldown и расходы.** v4-запросы идут через существующий `HttpTransport` с ретраями, `RateLimiter`, Redis-кэшем и `SpendMeter`. Ключ v4 передаётся только заголовком и не попадает в URL, кэш-ключ, логи и ответы. `operation_for_path` получает операции v4. Учёт расходов переводится на реальные v4-ставки: фиксированные units за запрос и units за строку с проверкой проектного максимума до вызова и списанием по фактическому числу строк после ответа; ставки переопределяются `provider_spend_rates`. Ответы из кэша units не тратят, ошибки и 429 не кэшируются. 429 после ретраев даёт `rate_limit` без cooldown и `partial` в прогоне; `auth`/`quota` ставят модуль на 6-часовой cooldown, исчерпание месячного лимита — до следующего месяца.
- **Девять возможностей модуля semrush** (каждая — REST + MCP, уважает выключение модуля, кэш, лимиты, cooldown и расходы):
  1. Дополнительные метрики текущих отчётов: интенты, Kd, прошлые позиции, traffic, SERP-фичи (включая PAA и факт AI Overview), trends — без роста числа запросов.
  2. Массовые метрики ключей `POST /api/projects/{project_id}/semrush/keyword-metrics` и MCP `get_keyword_metrics` на `/keywords/v1/metrics` (search_volume, cpc, keyword_difficulty, competitive_density, intents, trends, serp_features) для запросов проекта, приоритизации и брифов; батчи, `dry_run`.
  3. Обзор домена конкурента и история: `GET /api/projects/{project_id}/semrush/domains/{domain}/overview` и MCP `get_domain_overview` на `/domain-analytics/v1/domain-summaries/monthly` и `/domain-analytics/v1/trend/monthly` (rank, organic_positions, organic_traffic, позиции 1–3/4–10/11–20, новые/потерянные, branded).
  4. Backlinks overview: `GET /api/projects/{project_id}/semrush/domains/{domain}/backlinks` и MCP `get_domain_backlinks` на `/backlinks/v1/overview`; сигнал авторитета в скоринге конкурентов и контекст рекомендаций/брифов.
  5. SERP-фичи, PAA и AI Overview: `GET /api/projects/{project_id}/semrush/serp` и MCP `get_serp_features` на `/keywords/organic-search/serp-results/monthly`.
  6. Keyword Gap: `GET /api/projects/{project_id}/semrush/gap` и MCP `get_keyword_gap` на `/domain-analytics/v1/keywords/gap/monthly`; типы MISSING/WEAK/STRONG/COMMON, по умолчанию только MISSING; в разрывы, кластеры и быстрые победы.
  7. Top pages домена: `GET /api/projects/{project_id}/semrush/domains/{domain}/pages` и MCP `get_domain_pages` на `/domain-analytics/v1/organic-search/pages/monthly`; сопоставление кластер → страница и перелинковка.
  8. Ключи URL: `GET /api/projects/{project_id}/semrush/url-keywords` и MCP `get_url_keywords` на `/domain-analytics/v1/organic-search/keywords/monthly?scope=PAGE`; оценка черновика, каннибализация, связка бриф → URL → динамика.
  9. Изменения позиций: `GET /api/projects/{project_id}/semrush/changes` и MCP `get_position_changes` на `/domain-analytics/v1/organic-search/keywords/changes/monthly` и `/pages/changes/monthly`; new/lost/rise/fall для мониторинга и быстрых побед 8–20.
- **Хранение.** Миграция `0010_semrush_v4` создаёт таблицы `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights` (свежие результаты on-demand отчётов и их история по месяцам), обратимая downgrade. Снимки, анализ и рекомендации получают аддитивные поля без ломки существующих схем.
- **Анализ, брифы, рекомендации, мониторинг.** Снимок хранит новые метрики ключей и SERP-фичи; `RunAnalysis` получает `quick_wins`, разрывы — URL и метрики сторон, кластеры — целевые страницы; анализ остаётся детерминированным и работает по снимку и сохранённым insight-данным проекта. Бриф видит SERP-фичи, метрики и существующие страницы, поддерживает `target_url`; рекомендация — обзор домена и авторитет конкурентов. Страница мониторинга показывает блок изменений позиций SemRush; дефолтный diff снимков не меняется.
- **Интерфейс.** Модуль SemRush в «Модулях» показывает поля ключа v4, версии API, базового URL и прокси, маску секрета и «Проверить». Карточка конкурента — обзор домена с историей и бэклинки; анализ — метрики, SERP-фичи (PAA/AI Overview), разрыв с URL, целевые страницы, быстрые победы и панель ключей URL; мониторинг — изменения позиций. Тёмная тема референса, без градиентов, теней и эмодзи.
- **MCP и REST.** Новый роутер `api/semrush.py` (префикс `/api/projects/{project_id}/semrush`), схемы `schemas/semrush.py`, сервис `services/semrush_insights.py`; MCP-модуль `mcp-server/research_panel_mcp/tools/semrush.py` с инструментами `get_keyword_metrics`, `get_domain_overview`, `get_domain_backlinks`, `get_serp_features`, `get_keyword_gap`, `get_domain_pages`, `get_url_keywords`, `get_position_changes` и строками в `docs/mcp.md`. Инструменты read-only, отвечают в общем формате ошибок (`module_not_available`, `validation_failed`, `not_found`, `provider_error`).
- **Тесты и документация.** Backend: фикстуры v4 JSON, тесты провайдера, маршрутов, расходов, кэша, деградации, анализа, брифа, миграции. MCP: тесты `tools/call` всех инструментов. Frontend: vitest компонентов и страниц. Документы: `docs/providers.md`, `docs/mcp.md`, `docs/analysis.md`, `docs/operations.md`, `docs/modules.md`, `docs/roadmap.md`, `MAP.md`, `ARCHITECTURE.md`.

## Capabilities

### New Capabilities

- `semrush-v4-provider`: клиент API v4, ключи v3/v4 и `api_version`, маппинг параметров, семь текущих отчётов, проверка соединения, ошибки, ретраи, кэш, лимитер, cooldown, расходы по v4-ставкам, изоляция модуля и переходный период v3.
- `semrush-competitive-insights`: дополнительные метрики текущих отчётов, массовые метрики ключей, обзор домена и история, backlinks overview и сигнал в скоринге, SERP-фичи/PAA/AI Overview; REST/MCP-контракты, хранение и интеграция в анализ, брифы и рекомендации.
- `semrush-page-keyword-insights`: Keyword Gap, Top pages, ключи URL (`scope=PAGE`), изменения позиций (keywords/pages), быстрые победы 8–20, сопоставление кластер → страница, хранение insight-данных и связь с мониторингом.

### Modified Capabilities

- Нет. Поведение существующих возможностей и контракты прогонов не меняются; аддитивные поля снимка, анализа и настроек модуля описаны в новых capability. Выключенный модуль и capability-маршрутизация сохраняют правила `provider-modules`.

## Out of Scope

- Разрыв по ссылочным донорам (`backlinks ref-domains`, 40 units за строку).
- Поддомены как отдельная область анализа.
- Traffic & Market, Enterprise AIO, Site Audit, Position Tracking.
- Платные и иные отчёты SemRush, не перечисленные в девяти возможностях.
- Удаление v3-кода и ключа: v3 остаётся как переходный режим до отключения API в конце 2027 года.
- Новые провайдеры данных, изменение лимитов 200 запросов и 30 конкурентов, светлая тема, роли и права.
- Автоматическая покупка/изменение тарифа SemRush и сверка с биллингом.

## Impact

- Backend: `backend/research_panel/providers/semrush.py` (фасад и выбор версии), новый `backend/research_panel/providers/semrush_v4.py`; `providers/base.py` (протокол SemRush и модели), `providers/http.py` (операции v4 и списание по строкам), `providers/registry.py`, `providers/cache.py` (проверка кэш-ключа без секрета), `modules/manifest.py`, `modules/service.py`, `services/service_config.py`, `services/settings.py`, `services/spend.py`, `services/research.py`, `services/degradation.py`, `services/competitor_discovery.py`, `services/competitor_discovery_service.py`, `services/analysis.py`, `services/keyword_analysis/`, `services/brief.py`, `services/recommendation.py`, `schemas/semrush.py`, `schemas/analysis.py`, `schemas/brief.py`, `api/semrush.py`, `api/router.py`, `api/runs.py`, `api/settings.py`, `models/semrush.py`, `models/app_settings.py`, `services/regions.py`.
- Данные: миграция `backend/alembic/versions/0010_semrush_v4.py`; существующие таблицы, снимки, настройки и ключи не мигрируются, новые таблицы пустые.
- MCP: `mcp-server/research_panel_mcp/tools/semrush.py`, регистрация в `mcp-server/research_panel_mcp/tools/__init__.py`, правки `tools/analysis.py`, `tools/settings.py`, `tools/discovery.py`.
- Frontend: `frontend/src/pages/modules.tsx`, `competitors.tsx`, `research.tsx`, `monitoring.tsx`; `frontend/src/components/modules/module-settings-form.tsx`, `components/competitors/`, `components/research/`, `components/monitoring/`, `components/settings/provider-spend-card.tsx`; `frontend/src/api/hooks/use-semrush.ts`, `api/types.ts`, `api/query-keys.ts`.
- Документация: `docs/providers.md`, `docs/mcp.md`, `docs/analysis.md`, `docs/operations.md`, `docs/modules.md`, `docs/roadmap.md`, `MAP.md`, `ARCHITECTURE.md`.
- Совместимость: существующие вызовы API и MCP настроек сервисов остаются валидными; новые поля добавляются опционально. Старые снимки читаются без новых полей. Ключ v3 без ключа v4 при `api_version=auto` продолжает работать.

## Risks

- Точные v4-пути и имена полей для части текущих отчётов (`phrase_fullsearch`, `phrase_related`, `phrase_questions`, `phrase_this`, `domain_organic_organic`) и endpoint проверки ключа/остатка units в брифе не перечислены. Они фиксируются по официальному справочнику v4 до включения соответствующего метода (задача 1.1); до этого адаптер не отправляет запрос. Ошибка в пути не ломает панель: модуль деградирует как `error`, остальные источники работают.
- Цена `/organic-search/keywords/changes` и `/pages/changes` в брифе не указана; в дизайне принята ставка 10 units за строку по семейству organic-search и она параметризуется. До подтверждения тарифа ставка — открытый вопрос.
- Тарификация по строкам зависит от числа фактически возвращённых строк; неверный подсчёт даст перерасход или недосписание. Списание идёт в одной точке транспорта после разбора JSON, покрыто тестами; проверить в одном из первых запросов v4.
- Раздельные ключи v3/v4 и режим `auto`: после появления ключа v4 модуль переключается на v4 автоматически; при неверном v4-ключе cooldown останавливает модуль целиком, включая v3. Откат — смена `api_version` на `v3` или удаление ключа v4 в «Модулях».
- Массовые отчёты v4 дорогие (gap 20 units за строку, serp-results 20 за строку, backlinks 45 за запрос). Защита: лимиты строк и страниц, `dry_run` у массовых инструментов, TTL-кэш, сохранение свежих результатов в БД, ограничение backlinks в автопоиске 10 кандидатами, месячные лимиты расходов и cooldown при их исчерпании.
- Скоринг автопоиска меняется только при наличии сигнала backlinks; без него веса и баллы прежние. Ошибка backlinks не отменяет автопоиск, а даёт частичный результат.
- Свежие v4-данные в анализе и брифах появляются после явной загрузки соответствующей возможности; без них анализ остаётся прежним. Это сделано ради предсказуемого расхода units и отражено в UI (подпись источника и времени данных).
- Новые таблицы растут с числом проектов и доменов; очистка привязана к удалению проекта и `retention_days`, миграция обратима.

## Status

**Статус: предложено.** Реализация не начата. Решения — в `design.md`, задачи — в `tasks.md`, сценарии — в `specs/`.
