# Proposal

## Why

Состав источников данных зашит в код: перечисление `ServiceName` из четырёх значений, `DEFAULT_BASE_URLS` в `backend/research_panel/services/service_config.py`, `ProviderSet` из фиксированных полей, вкладки настроек — фиксированный список в `frontend/src/pages/settings.tsx`. Выключенный сервис остаётся частью пайплайна: его проверяют стадии, для него читается cooldown, а порядок и состав источников пользователь не задаёт. При отказе источника прогон деградирует, но управлять этой деградацией из интерфейса нельзя.

Автопоиск конкурентов (`services/competitor_discovery_service.py`) работает по домену проекта и ключам уже в проекте. Конкуренты, близкие по ВЧ-запросу, находятся неполно, а ключи конкурентов в запросы проекта не переносятся, хотя case-insensitive дедуп и лимит 200 уже есть (`services/query.py`, `services/rules.py`).

Интерфейс не соответствует референсу «Overview»: широкий текстовый сайдбар, горизонтальные вкладки настроек, светлые акценты и тени. В корне нет `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`; устройство провайдеров и модулей описано только фрагментами в `docs/providers.md`.

## What Changes

- Реестр модулей: manifest модуля — `id`, `name`, `description`, `capabilities`, схема настроек с типами, дефолтами и признаком секрета (write-only), приоритет `priority`. Встроенные модули: `serpapi`, `keysso`, `semrush`, `llm`.
- Capability-роутинг: capability маршрутизируется на упорядоченный список включённых и настроенных модулей. Для одиночных capability работает фолбэк на следующий модуль, для составных вызываются все включённые модули с объединением результатов. Выключенный модуль исключается до стадии: без вызовов, без ожидания таймаутов, без cooldown.
- Настройки модулей: таблица `service_settings` сохраняется без изменения структуры, миграция `0009_provider_modules` добавляет поле `competitor_discoveries.mode`. Дефолты (базовые URL, модель LLM) переносятся из кода в manifest. Существующие `/api/settings/services*` и MCP-инструменты настроек сервисов остаются совместимыми.
- API `/api/modules` (`GET /api/modules`, `GET /api/modules/{id}`, `PATCH /api/modules/{id}`, `POST /api/modules/{id}/test`) и MCP-инструменты `list_modules`, `get_module`, `update_module`, `test_module`. Изменения пишутся в аудит `settings.service.update`, проверки — `settings.service.test`.
- Автопоиск конкурентов через SemRush: `phrase_organic` по главному запросу проекта (или по явно переданному ВЧ-запросу), до 50 кандидатов, существующий скоринг с перераспределением весов, автодобавление по `score` с лимитом 30 валидных конкурентов. Остальные кандидаты остаются предложениями. Повторный поиск дублей не создаёт. Режим `combined` сохраняет текущие сигналы SerpAPI, Keys.so и SemRush и добавляет запросный сигнал SemRush.
- Авто-ключи: после добавления конкурентов SemRush `domain_organic` по валидным конкурентам проекта, нормализация и case-insensitive дедупликация с существующими запросами, лимит 200 не превышается; счётчики `keywords.added`, `keywords.duplicates`, `keywords.skipped_limit` в `stats` запуска.
- MCP `discover_competitors` получает параметры `mode`, `query`, `include_keywords`; HTTP `POST /api/projects/{id}/competitors/discover` принимает то же тело.
- Фронтенд: рейл 57 px только с иконками (активный пункт — белая плитка), компактная шапка, поверхности `#080808`/`#111113`/`#18191B`, рамка `#242426`, карточки r16 без теней, точечные акценты, Inter, lucide 1.5–2 px, пилюли и круги с рамкой `#2A2A2C` на `#161618`, выбранное — белая заливка. Новый раздел «Модули» с формой настроек из manifest. Страница «Конкуренты» показывает автопоиск и добавленные ключи. Пересобраны все страницы, включая Overview. Адаптив 360/768/1024/1440, доступность WCAG 2.2 AA.
- Документация: корневые `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`; `docs/modules.md`; обновления `docs/providers.md`, `docs/mcp.md`, `docs/operations.md`, `docs/roadmap.md`, `README.md`.

## Cost per run and discovery

- SemRush: `phrase_organic` — 1 запрос на ключ (до 20 ключей на автопоиск), `domain_organic_organic` — 1 (как сейчас), `domain_organic` — 1 на конкурента (до 30 валидных конкурентов). Все ответы кэшируются на 6 часов, расход учитывается `SpendMeter` и лимитами провайдеров.
- Выключенный модуль не даёт ни одного запроса и не расходует бюджет провайдера.

## Out of Scope

- Установка новых модулей без релиза и миграции (реестр модулей в коде, не плагины).
- Новые провайдеры данных: Яндекс.Вебмастер, Метрика, Google Search Console — отдельное изменение #11.
- Светлая тема интерфейса.
- Изменение лимитов `MAX_QUERIES_PER_PROJECT` (200) и `MAX_COMPETITORS` (30).
- Роли и права: управление модулями доступно администратору и ключу агента, как и настройки сервисов.

## Risks

- Кандидатов до 50, а валидных конкурентов в проекте — не более 30. Превышение остаётся предложениями; это сохраняет существующий лимит и анализ.
- В режиме `semrush` автодобавление опирается на один источник. Порог `competitor_autoadd_threshold` и правила исключений остаются обязательными.
- Подписи `#7D7D7E` на приподнятых поверхностях (`#18191B`, `#161618`) не проходят WCAG AA по контрасту. На них используется токен `--muted` `#9A9A9B`.
- Парный API настроек сервисов и API модулей существует переходный период; оба обязаны писать в одну таблицу.

## Status

**Статус: предложено.** Реализация не начата. Решения — в `design.md`, задачи — в `tasks.md`, сценарии — в `specs/`.

## Capabilities

### New Capabilities

- `provider-modules`: реестр модулей и manifest настроек, capability-роутинг с фолбэком, выключенные модули вне прогона, API и MCP модулей, совместимость с `service_settings`.
- `competitor-keywords-discovery`: автопоиск конкурентов по ВЧ-запросу через SemRush, автодобавление по `score` и лимиту 30, авто-ключи конкурентов в запросы проекта с лимитом 200.
- `dashboard-visual`: визуальная система тёмного дашборда — рейл, токены, типографика, иконки, контролы, адаптив, доступность, редизайн страниц.

### Modified Capabilities

- Нет. Поведение прогонов при отказе и отключении источника описано в `provider-modules`; контракты существующих сценариев не меняются.

## Impact

- Backend: новый пакет `backend/research_panel/modules/`; рефакторинг `services/service_config.py`, `providers/registry.py`, `services/research.py`, `services/recommendation.py`, `services/brief.py`, `services/degradation.py`, `services/competitor_discovery_service.py`; новый провайдерский метод SemRush `phrase_organic`; `api/modules.py`, `schemas/modules.py`; миграция `backend/alembic/versions/0009_provider_modules.py`; ставка расхода `phrase_organic` в `models/app_settings.py`.
- MCP: `mcp-server/research_panel_mcp/tools/modules.py`, правка `tools/discovery.py` и регистрации инструментов.
- Frontend: токены в `frontend/src/index.css` и `tailwind.config.ts`, layout (рейл, шапка), страницы `pages/workspace.tsx`, `competitors.tsx`, `research.tsx`, `monitoring.tsx`, `settings.tsx`, новая `pages/modules.tsx`, компоненты модулей и конкурентов.
- Данные: существующие проекты, конкуренты, запросы и ключи сервисов не мигрируются; новые колонки имеют безопасные значения по умолчанию.
