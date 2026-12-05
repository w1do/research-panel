# Tasks

## 1. CI

- [x] 1.1 `.github/workflows/ci.yml`, job `backend`: `uv run mypy research_panel tests`.
- [x] 1.2 `.github/workflows/ci.yml`, job `mcp`: `uv run mypy research_panel_mcp tests`.

## 2. Backend tests

- [x] 2.1 `tests/conftest.py`, `tests/test_config.py`, `tests/test_settings_service.py`: секретные настройки через `SecretStr`; фикстуры собираются через helper `_settings()` из `dict[str, Any]` с `_env_file`.
- [x] 2.2 `tests/fakes.py`: добавлен `ScenarioProviders` с `as_provider_set()`; `FakeFactory` принимает `ProviderSet | ScenarioProviders`; `FakeLlm` реализует `check_connection()`.
- [x] 2.3 `tests/test_research_pipeline.py`: сужение `SemrushProviderProtocol | None`; `provider_set()` и `run_research()` в `scenario.py` обновлены.
- [x] 2.4 Остальные ошибки backend: sync-генераторы фикстур аннотированы `Iterator`; `mock_client` принимает sync и async обработчики; пул в `compute_missed` строится из `DemandItem`; `cast(Spec, op)` в контрактном тесте Keys.so; `bodies: list[dict[str, Any]]` в LLM-тесте; неиспользуемые `type: ignore` удалены.
- [x] 2.5 `mypy research_panel tests` — 0 ошибок в 175 файлах (было 109 в 18 файлах).

Продакшен-правка: `providers/cache.py`, `MemoryCache.set(ttl: float)` — исправлена аннотация (дробный TTL уже использовался тестами), поведение не изменено.

## 3. MCP tests

- [x] 3.1 `mcp-server/tests`: секретные настройки через `SecretStr`; `FakeLlm.check_connection()` добавлен. Было 7 ошибок `arg-type` в 3 файлах.
- [x] 3.2 `mypy research_panel_mcp tests` — 0 ошибок в 41 файле.

## 4. Допустимые ignore

- [x] 4.1 Существующие `type: ignore` в `tests/` содержат код ошибки; голых `# type: ignore` нет.
- [x] 4.2 Новых blanket-ignore не добавлено; ignore на собственном коде отсутствуют.

## 5. Проверка

- [x] 5.1 `pyproject.toml` не ослаблен: секция mypy не изменена.
- [x] 5.2 Лимит времени job `backend` и `mcp` в CI не изменён: 10 минут.
- [x] 5.3 Тесты: backend — 530 passed, mcp-server — 136 passed.
