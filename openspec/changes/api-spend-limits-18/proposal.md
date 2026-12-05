# Proposal

## Why

Провайдеры SerpAPI, Keys.so, SemRush и LLM тарифицируются по запросам и токенам. Панель не знала, сколько расходует каждый провайдер за месяц, и не ограничивала вызовы. Автоподбор конкурентов (#13) и ежедневный мониторинг (#8) могли незаметно исчерпать квоту ключа. Нужны учёт, оценка в кредитах и лимиты с предупреждением.

## What Changes

- Счётчик расхода: одна строка на `(provider, period_start)` в таблице `provider_spend`. Период — календарный месяц в UTC. Хранятся число запросов, оценка в кредитах, разбивка по операциям и по проектам.
- Таблица стоимости: кредиты за вызов по операции провайдера, настраивается через `provider_spend_rates`. По умолчанию каждая операция стоит 1.0 кредит.
- Единая точка учёта в `HttpTransport.request` (`backend/research_panel/providers/http.py`): проверка лимита до запроса и списание после ответа (кроме 401/403). Ответы из кэша (`providers/cache.py`) не считаются.
- Лимиты: месячный на провайдера (`provider_spend_limits`, по умолчанию 5000) и опционально на проект (`project.extra_features["spend_limits"]`).
  - при пороге `provider_spend_warn_percent` (по умолчанию 80%): предупреждение, аудит `spend.warning`;
  - при 100%: вызовы блокируются с доменной ошибкой `spend_limit_exceeded`; блокировка пишется в `audit_log` (`spend.blocked`).
- API: `GET /api/spend?period=YYYY-MM` (`backend/research_panel/api/spend.py`).
- MCP-инструмент `get_spend_summary(period?)` повторяет API.
- Настройки: `provider_spend_limits`, `provider_spend_rates`, `provider_spend_warn_percent` через существующие настройки приложения.

## Out of Scope

- Сверка с биллингом провайдеров (dashboard SerpAPI, Keys.so, SemRush, LLM).
- Прогноз расхода на следующие месяцы.
- Закрытие периода: `POST /api/spend/periods/{period}/close` не реализован.
- Отдельный класс `MeteredProvider` (обёртка над адаптерами): не нужен, учёт выполняется в `HttpTransport.request`.
- События `spend.threshold_reached` и `spend.settings_update`: не реализованы; используются `spend.warning` и `spend.blocked`.
- Фильтры `provider` и `project_id` в `GET /api/spend` и `get_spend_summary`: не реализованы; ответ содержит все провайдеры и разбивку `by_project`.
- Тест на запрет прямых вызовов провайдеров в обход транспорта (5.6): снят с объёма.
- Учёт запросов страниц (`PageMetaProvider`, `providers/page_meta.py`): не учитывается, так как не тарифицируется кредитами.
- Сверка ставок с тарифами провайдеров (6.2) и учёт вызовов автоподбора (6.3): открыты, требуют биллинговых данных и прогона.
- Доставка уведомлений в Telegram: это #20. Здесь только аудит-запись.

## Risks

- Кредиты — условная оценка: все ставки по умолчанию равны 1.0 и не сверены с тарифами провайдеров.
- Повторы HTTP-транспорта (`providers/http.py`) списывают кредит за каждый полученный ответ сервера, включая повторы по таймауту и `202`.
- `PageMetaProvider` (`providers/page_meta.py`) в учёт не включён; это не проверено отдельно.

## Migration

Миграция `backend/alembic/versions/0008_provider_spend.py` (таблица `provider_spend`, ревизия поверх `0007`).

## Links

- Точки вызовов провайдеров автоподбора: `backend/research_panel/services/competitor_discovery.py`, `services/competitor_discovery_service.py`, запуск в `tasks/research.py`.
- Учёт: `backend/research_panel/services/spend.py`, модель `models/provider_spend.py`.
- Аудит: `services/audit.py`.
- Настройки приложения: `models/app_settings.py`.

## Status

**Статус: реализовано частично.** Бэкенд (счётчик, лимиты, аудит, API), MCP-инструмент, настройки и UI-карточка расходов (`frontend/src/components/settings/provider-spend-card.tsx`) реализованы. Открыты: сверка ставок с тарифами (6.2) и учёт вызовов автоподбора (6.3). Остальное вынесено в «Out of Scope».
