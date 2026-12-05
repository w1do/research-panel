# Tasks

## 1. Бэкенд

- [x] 1.1 Миграция `0008_provider_spend` (`backend/alembic/versions/0008_provider_spend.py`): таблица `provider_spend`, уникальность `(provider, period_start)`, поля `warning_sent_at`, `blocked_at`; обратима (`downgrade` удаляет колонки настроек).
- [x] 1.2 `AppSettings`: поля `provider_spend_limits`, `provider_spend_rates` (JSONB) и `provider_spend_warn_percent`; значения по умолчанию в `models/app_settings.py`.
- [x] 1.3 `SpendService` и `SpendMeter` в `services/spend.py`: проверка лимита (`check`), списание (`charge`) с блокировкой строки `_locked_row` и `on_conflict_do_nothing` при создании строки периода.
- [x] 1.4 Учёт в `HttpTransport.request` (`providers/http.py`). Отдельного класса `MeteredProvider` нет и не будет: `ConfiguredProviderFactory.build` (`providers/registry.py`) передаёт `SpendMeter` в транспорт каждого адаптера.
- [x] 1.5 Признак кэша: учёт выполняется только при внешнем запросе в `HttpTransport`; попадание в кэш не списывает и не проверяет лимит (`providers/cache.py`).
- [x] 1.6 `SpendLimitExceeded` с кодом `spend_limit_exceeded` (`core/exceptions.py`); маппинг в API и MCP через `domain_errors`.
- [x] 1.7 Событие `spend.threshold_reached` не реализовано. Вместо него однократная запись аудита `spend.warning` (флаг `warning_sent_at`).
- [x] 1.8 Аудит `spend.warning` и `spend.blocked` через `services/audit.py`. `spend.settings_update` не реализован: изменения настроек пишутся существующими средствами настроек приложения.

## 2. API

- [x] 2.1 `GET /api/spend` с параметром `period` (`api/spend.py`). Фильтров `provider` и `project_id` нет: ответ содержит все провайдеры.
- [x] 2.2 Эндпоинт `POST /api/spend/periods/{period}/close` не реализован и вне scope; закрытие периода не предусмотрено (см. design, «Вне scope»).
- [x] 2.3 Изменение лимитов, ставок и порога через существующий `PATCH /api/settings/app` (`services/settings.py`).

## 3. MCP

- [x] 3.1 Инструмент `get_spend_summary(period?)` в `mcp-server/research_panel_mcp/tools/spend.py`. Фильтров `provider`/`project_id` нет.
- [x] 3.2 Описание в `docs/mcp.md`: инструмент `get_spend_summary`, форма ответа и ошибка `spend_limit_exceeded`.

## 4. Фронтенд

- [x] 4.1 Раздел настроек: `frontend/src/components/settings/provider-spend-card.tsx`.
- [x] 4.2 Блок расхода с полосой прогресса, маркером порога предупреждения и состоянием «Близко к лимиту» / «Лимит исчерпан» (`provider-spend-card.tsx`, строки 119–153; тесты `provider-spend-card.test.tsx`).

## 5. Тесты

- [x] 5.1 Чистый подсчёт: кредиты по ставке, разбивка по операциям (`backend/tests/test_spend.py`, `test_spend_accumulates_breakdowns`).
- [x] 5.2 Кэш не считается (`test_cache_hit_does_not_charge_or_check`).
- [x] 5.3 Порог срабатывает один раз за период (`test_warning_is_sent_once`).
- [x] 5.4 Блокировка при 100%: вызов не выполняется, ошибка `spend_limit_exceeded`, аудит (`test_block_is_raised_and_audited_once`, `test_blocked_meter_prevents_http_request`).
- [x] 5.5 Лимиты по провайдеру и проекту раздельно (`test_project_limit_is_independent`).
- ~~5.6 Тест на отсутствие прямых вызовов провайдеров в обход транспорта.~~ Снято с объёма: вне scope (см. proposal, «Вне scope»).

## 6. Документация и отчёт

- [x] 6.1 `docs/operations.md`: раздел «Расходы провайдеров и лимиты» (также `docs/mcp.md` и `docs/providers.md`).
- [ ] 6.2 Сверка ставок по умолчанию с тарифами провайдеров (вне кода, нужны данные биллинга).
- [x] 6.3 Связь с #13: точки вызовов автоподбора (`services/competitor_discovery.py`) попадают под учёт через `HttpTransport`; подтвердить тестом или прогоном.
