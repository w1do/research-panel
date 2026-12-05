# Design: mypy на тестах в CI (#16)

Статус: **открыто.** Решения ниже — план реализации.

## 1. Команды CI

В `.github/workflows/ci.yml` два шага меняются:

- job `backend`: `uv run mypy research_panel` → `uv run mypy research_panel tests`;
- job `mcp`: `uv run mypy research_panel_mcp` → `uv run mypy research_panel_mcp tests`.

Конфигурация `[tool.mypy]` (`packages`, `strict`, `warn_unreachable`) не меняется. `tests` передаётся явным аргументом, так как `packages` в конфиге указывает только пакет приложения.

## 2. Порядок исправления

1. `backend/tests/conftest.py` и `test_config.py` / `test_settings_service.py`: фикстуры и конструкторы `Settings` (`SecretStr`). Это устраняет ~35 ошибок `arg-type`.
2. Протоколы фейков: `FakeLlm` и другие тестовые провайдеры явно реализуют `LlmClientProtocol` и смежные протоколы. Недостающие члены (например `check_connection`) добавляются в фейк.
3. `tests/test_research_pipeline.py`: `SemrushProviderProtocol | None` сужается через фикстуру, которая возвращает не-`None`, либо `assert` в тесте. Это закрывает большую часть 46 ошибок `union-attr`.
4. Остаток (`attr-defined`, `call-arg`, `misc`, `no-redef`, `operator`, `list-item`, `type-arg`, `no-any-return`, `unused-ignore`) разбирается по одному. `unused-ignore` (1) — удалить лишний комментарий.
5. `mcp-server/tests`: 7 ошибок `arg-type`, исправляются по тому же принципу.

## 3. Допустимые ignore

`# type: ignore[code]` разрешён только когда проблема в стабе сторонней библиотеки без типов. Требования:

- код ошибки указан явно (`[import-untyped]`, `[no-untyped-call]` и т. п.);
- в той же строке комментарий с причиной, например `# type: ignore[import-untyped]  # stub gap: <пакет> без py.typed`;
- голый `# type: ignore` запрещён.

Ignore на собственном коде не допускается — там правится тип.

## 4. Время

Два job имеют `timeout-minutes: 10`. Проверка на текущем объёме тестов измеряется локально до включения в CI. Если mypy на тестах занимает заметную долю лимита, в шаг добавляется кэш `.mypy_cache` (ключ по `uv.lock`).

## 5. Проверка

- Локально: `uv run mypy research_panel tests` и `uv run mypy research_panel_mcp tests` — выход 0.
- В CI: оба job зелёные, `timeout` не превышен.
