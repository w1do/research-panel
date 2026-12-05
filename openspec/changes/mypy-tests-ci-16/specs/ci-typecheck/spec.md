# Spec: проверка типов в CI

## ADDED Requirements

### Requirement: Тесты входят в проверку типов

Система SHALL проверять mypy пакет приложения вместе с каталогом `tests` в каждом из двух Python-сервисов: `backend` (`research_panel`, `tests`) и `mcp-server` (`research_panel_mcp`, `tests`). Проверка MUST выполняться в job CI с конфигурацией `[tool.mypy]` из соответствующего `pyproject.toml` без ослабления.

#### Scenario: Ошибка типа в тесте
- **WHEN** в `backend/tests` появляется ошибка mypy
- **THEN** job `backend` в CI завершается с ненулевым кодом

#### Scenario: Чистая проверка
- **WHEN** `mypy research_panel tests` выполняется в `backend`
- **THEN** команда завершается с кодом 0

### Requirement: Ограниченное использование type: ignore

`# type: ignore` в тестах MUST содержать код ошибки в квадратных скобках и причину в той же строке. Использование допускается только для пробелов в стабах сторонних библиотек. Ignore на собственном коде SHALL NOT использоваться.

#### Scenario: Голый ignore
- **WHEN** в тесте есть `# type: ignore` без кода и причины
- **THEN** проверка типов не принимается при ревью

#### Scenario: Ignore для стаба
- **WHEN** сторонняя библиотека не имеет типов
- **THEN** допустим `# type: ignore[import-untyped]  # stub gap: <пакет>`

### Requirement: Лимит времени job

Каждый job CI, в котором запускается mypy по тестам, MUST завершаться в пределах `timeout-minutes: 10`.

#### Scenario: Превышение лимита
- **WHEN** проверка типов по тестам занимает более 10 минут
- **THEN** job прерывается по таймауту; для исправления используется кэш mypy
