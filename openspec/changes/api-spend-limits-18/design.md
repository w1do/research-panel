# Design

## Модель счётчика

Таблица `provider_spend` (миграция `backend/alembic/versions/0008_provider_spend.py`, модель `backend/research_panel/models/provider_spend.py`):

| поле | тип | описание |
|---|---|---|
| `id` | int | первичный ключ |
| `provider` | text | `serpapi`, `keysso`, `semrush`, `llm` |
| `period_start` | date | первый день календарного месяца в UTC |
| `requests` | int | число учтённых вызовов |
| `credits` | float | оценка кредитов |
| `projects` | JSONB | расход по проектам: `{project_id: {requests, credits, blocked_at?}}` |
| `operations` | JSONB | расход по операциям: `{operation: {requests, credits}}` |
| `warning_sent_at` | timestamp, nullable | момент отправки предупреждения за период |
| `blocked_at` | timestamp, nullable | момент блокировки глобального лимита за период |
| `updated_at` | timestamp | время последнего изменения строки |

Уникальность: `(provider, period_start)`. Период — календарный месяц в UTC (`services/spend.py`, `period_start()`); часовой пояс панели в учёте не используется.

Инкремент выполняется в `SpendService.charge` под блокировкой строки (`_locked_row`), поэтому параллельные задачи не теряют учёт.

Проекты в `projects` ключуются строкой id проекта; для вызовов без проекта используется ключ `"0"`.

## Таблица стоимости

Ставки хранятся в настройке `provider_spend_rates` (`AppSettings`): `{provider: {operation: credits}}`. Значения по умолчанию — `DEFAULT_PROVIDER_SPEND_RATES` в `backend/research_panel/models/app_settings.py`. Если ставки для пары `(provider, operation)` нет, `operation_rate()` возвращает 1.0. Операция определяется функцией `operation_for_path` (`providers/http.py`); для неизвестного пути она возвращает `request`, который тоже получает ставку 1.0.

Операции по умолчанию:
- SerpAPI: `search`, `autocomplete`, `account`;
- Keys.so: `organic`, `organic_concurents`, `dashboard`, `similar`, `limits`;
- SemRush: `domain_organic`, `domain_organic_organic`, `phrase_fullsearch`, `phrase_related`, `phrase_questions`, `phrase_this`, `check`;
- LLM: `chat`, `models`, `usage`.

Все значения по умолчанию — 1.0 кредит за вызов. Это условная единица, а не тариф провайдера; сверка с тарифами не выполнена (см. tasks 6.2).

## Единая точка учёта

Учёт и проверка лимита встроены в `HttpTransport.request` (`backend/research_panel/providers/http.py`). Транспорт получает `meter` (`SpendMeter` из `services/spend.py`) и на каждой попытке:

1. вызывает `meter.check(provider, operation)` до отправки запроса; при исчерпанном лимите бросается `SpendLimitExceeded`, запрос не уходит;
2. выполняет HTTP-запрос с лимитером и конкурентностью;
3. после получения ответа, если статус не `401` и не `403`, вызывает `meter.charge(provider, operation, credits=0.0)`. Стоимость берётся из ставки операции.

Ответы из кэша (`providers/cache.py`) возвращаются до блока учёта и не списываются. Повторные попытки внутри транспорта (таймаут, ошибка соединения, `202`) учитываются при каждом ответе сервера, поэтому расход по повторам возможен. Вызовы с ошибкой соединения, для которых ответа нет, не списываются.

`SpendMeter` открывает короткую сессию БД на каждое событие, чтобы учёт не зависел от сессии вызывающего кода.

## Лимиты

- Глобальный месячный лимит на провайдера: настройка `provider_spend_limits` (`{provider: limit}`), по умолчанию `DEFAULT_PROVIDER_SPEND_LIMITS` (5000 кредитов на каждого провайдера).
- Лимит проекта: `project.extra_features["spend_limits"]` (`{provider: limit}`). Проверяется вместе с глобальным; если исчерпан лимит проекта, блокируется проект (в ошибке указывается лимит проекта).
- Порог предупреждения: настройка `provider_spend_warn_percent` (диапазон 1..99, по умолчанию `DEFAULT_PROVIDER_SPEND_WARN_PERCENT` = 80).
- Блокировка наступает при достижении 100% лимита (`credits >= limit`).
- Предупреждение и блокировка записываются один раз за период: флаги `warning_sent_at`, `blocked_at` в строке и `blocked_at` внутри записи проекта.

## Ошибка

`SpendLimitExceeded` (`backend/research_panel/core/exceptions.py`) — наследник `DomainError` с кодом `spend_limit_exceeded`. Текст содержит провайдера, использованные и лимитные кредиты и период. В API и MCP возвращается как типизированная ошибка.

## API и MCP

- `GET /api/spend?period=YYYY-MM` (`backend/research_panel/api/spend.py`, роутер подключён в `api/router.py`). Некорректный период даёт `validation_failed`. Схемы: `schemas/spend.py` (`ProviderSpendRead`, `SpendRead`).
- MCP-инструмент `get_spend_summary(period?)` (`mcp-server/research_panel_mcp/tools/spend.py`) возвращает те же данные.
- Лимиты, ставки и порог меняются через настройки приложения: `provider_spend_limits`, `provider_spend_rates`, `provider_spend_warn_percent` (`backend/research_panel/schemas/settings.py`, MCP-инструмент настроек `mcp-server/research_panel_mcp/tools/settings.py`).
## Аудит

- Предупреждение: `action=spend.warning`, `entity=provider_spend`.
- Блокировка: `action=spend.blocked`, `entity=provider_spend`, `actor=system`. Payload содержит `scope` (`provider` или `project`), провайдера, период, лимит и кредиты; для проекта — `project_id`.

## Решения

- `PageMetaProvider` (`providers/page_meta.py`) не учитывается: загрузка страниц не тарифицируется кредитами провайдеров, поэтому расход не списывается.
- Единственная точка учёта — `HttpTransport.request`; адаптеры используют только его.

## Открытые вопросы

1. Значения ставок и лимитов по умолчанию (1.0 кредит и 5000) не сверены с тарифами провайдеров (task 6.2).
2. Учёт вызовов автоподбора конкурентов (task 6.3) не проверен прогоном.

## Вне scope

- `MeteredProvider` — отдельная обёртка над адаптерами. Не реализована; учёт делает `HttpTransport.request`, а `ConfiguredProviderFactory.build` (`providers/registry.py`) передаёт `SpendMeter`.
- `POST /api/spend/periods/{period}/close` — эндпоинт закрытия периода не реализован.
- События `spend.threshold_reached` и `spend.settings_update` — не реализованы; вместо них `spend.warning` и `spend.blocked`.
- Фильтры `provider` и `project_id` в `GET /api/spend` и `get_spend_summary` — не реализованы.
- Тест на запрет прямых вызовов провайдеров в обход транспорта (task 5.6) — снят с объёма.
- Сверка ставок с биллингом провайдеров (task 6.2).
