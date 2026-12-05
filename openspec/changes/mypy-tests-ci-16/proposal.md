# Proposal

## Why

CI проверяет типы только в `research_panel` и `research_panel_mcp`. Тесты не проходят mypy: в `backend/tests` 109 ошибок, в `mcp-server/tests` 7. Строгий режим (`strict = true` в `backend/pyproject.toml` и `mcp-server/pyproject.toml`) на тестах не действует, поэтому ошибки накапливаются незаметно, а при попытке подключить тесты к CI сборка сразу падает.

## What Changes

- Тесты входят в проверку типов:
  - backend: `uv run mypy research_panel tests`;
  - mcp-server: `uv run mypy research_panel_mcp tests`.
- Все ошибки в `backend/tests` и `mcp-server/tests` исправляются:
  - тестовые фейки приводятся к протоколам (`LlmClientProtocol`, `SemrushProviderProtocol` и др.);
  - опциональные значения сужаются через `assert ... is not None` или фикстуры, возвращающие не `None`;
  - в конструкторы `Settings` передаётся `SecretStr` там, где поле объявлено как секрет.
- `type: ignore[code]` допускается только для пробелов в стабах сторонних библиотек. Каждый такой комментарий содержит причину в той же строке.
- Конфигурация mypy в `pyproject.toml` не ослабляется: новых исключений `[[tool.mypy.overrides]]` и глобального `ignore_errors` не добавляется.
- Время CI: оба job остаются в лимите `timeout-minutes: 10`.

## Cost

Изменения CI — одна строка в каждом job (`.github/workflows/ci.yml`). Дополнительных внешних вызовов нет.

## Out of Scope

- Изменение поведения продакшн-кода ради типов, кроме сужения типов без смены логики.
- Проверка типов во фронтенде.
- Переход на другой type checker.

## Risks

- Фикстуры с `SecretStr` меняют способ передачи секретов в тестах; значения остаются тестовыми.
- Часть ошибок `union-attr` (46 в backend) может указывать на реальные пути с `None`; в таких случаях сначала проверяется, какой инвариант ожидает тест.
- Лимит 10 минут: рост времени mypy на тестах оценивается в ходе реализации; при превышении — кэш mypy в CI.

## Status

**Статус: открыто.** Исходная точка на момент постановки: `backend` — 109 ошибок в 18 файлах (`union-attr` 46, `arg-type` 40, `attr-defined` 8, прочие 15); `mcp-server` — 7 ошибок в 3 файлах (`arg-type` 7). Самые крупные источники: `tests/test_research_pipeline.py` (40), `tests/test_settings_service.py` (17), `tests/test_config.py` (15).
