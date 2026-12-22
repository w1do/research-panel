# research-panel

SEO-панель для ресерча: проекты, ключевые запросы, конкуренты, прогоны по SerpAPI, Keys.so и SemRush, LLM-рекомендации, мониторинг и MCP-сервер для внешних агентов.

**Права на использование:** код и документация проекта защищены авторским правом; использовать, копировать, изменять, развёртывать или распространять их без письменного разрешения правообладателя нельзя. Подробности — в [LICENSE](LICENSE).

Устройство: [ARCHITECTURE.md](ARCHITECTURE.md) (сервисы, слои, потоки данных, БД, окружение), [STRUCTURE.md](STRUCTURE.md) (дерево каталогов), [MAP.md](MAP.md) (фича → файлы, эндпоинты, MCP-инструменты). Подробности по MCP: [docs/mcp.md](docs/mcp.md). Провайдеры: [docs/providers.md](docs/providers.md). Модули провайдеров и настройки: [docs/modules.md](docs/modules.md). Архитектурные решения изменения #8: `openspec/changes/seo-panel-resercha-workspace-konkurenty-poisk-monitoring-mcp-8/design.md`.

## Состав стека

| Сервис | Образ / путь | Порт на хосте |
|---|---|---|
| `postgres` | `postgres:17-alpine` | 5433 |
| `redis` | `redis:7-alpine` | 6380 |
| `migrations` | backend, `alembic upgrade head` | — |
| `backend` | `backend/Dockerfile` | 8090 |
| `worker`, `beat` | backend, Celery | — |
| `mcp-server` | `mcp-server/Dockerfile` | 8091 |
| `frontend` | `frontend/Dockerfile` | 5180 |

Описание сервисов: `docker-compose.yml`.

## Локальный запуск

Требуется Docker с Compose.

```bash
cp .env.example .env
# заполнить секреты: openssl rand -hex 32
docker compose up -d --build
```

Обязательные переменные (без них Compose откажется стартовать, см. `docker-compose.yml`): `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `MCP_TOKEN`, `SECRET_KEY`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`.

Ограничения из `.env.example`:
- `ADMIN_PASSWORD` — минимум 8 символов.
- `MCP_TOKEN` — минимум 16 символов.
- `SECRET_KEY` — минимум 32 символа; после первого запуска менять нельзя, иначе ключи сервисов в БД перестанут расшифровываться.
- `POSTGRES_PASSWORD` — URL-safe (A-Z a-z 0-9 `- . _ ~`), потому что из него собирается `DATABASE_URL`.

Ключи SerpAPI, Keys.so, SemRush и LLM в `.env` не задаются: они вводятся в интерфейсе и хранятся в БД в зашифрованном виде.

Проверка:

```bash
curl -s http://localhost:8090/api/health   # backend
curl -s http://localhost:8091/health   # MCP, ответ {"status":"ok"}
```

Фронтенд: `http://localhost:5180`. Адрес фронтенда для CORS задаётся `CORS_ORIGINS`. Ключи и подключения провайдеров задаются в разделе «Модули» (`/modules`); старые вкладки `/settings?tab=…` перенаправляют туда.

## MCP-сервер

Сервер использует streamable HTTP и путь `/mcp`, авторизация — `Authorization: Bearer <MCP_TOKEN>`. `/health` открыт без токена.

Подключение MCP-клиента:

```json
{
  "mcpServers": {
    "research-panel": {
      "url": "http://localhost:8091/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_TOKEN>"
      }
    }
  }
}
```

Переменные транспорта: `MCP_HOST` (по умолчанию `0.0.0.0`), `MCP_PORT` (по умолчанию `8091`), `MCP_ALLOWED_HOSTS` (по умолчанию `localhost,127.0.0.1,mcp-server`). В продакшене в `MCP_ALLOWED_HOSTS` нужно добавить домен MCP.

Локальный запуск без контейнера: консольная команда `research-panel-mcp` (точка входа `research_panel_mcp.main:main`, `mcp-server/pyproject.toml`). Нужны доступная PostgreSQL и `DATABASE_URL`.

Инструменты MCP сгруппированы по модулям в `mcp-server/research_panel_mcp/tools/`: projects, queries, competitors, discovery, modules, monitoring, research, runs, recommendations, reports, regions, settings, analysis, briefs, spend. Полный список, аргументы и коды ошибок — в [docs/mcp.md](docs/mcp.md).

## Типовой сценарий через MCP

1. `list_modules` или `list_service_settings`, `test_module`/`test_service_connection` — готовность источников и включённых модулей; `update_module` меняет `enabled` и настройки.
2. `list_projects` → `create_project`, если проекта нет.
3. `add_queries`, `add_competitors` (рекомендуется 10–30, не более 30 валидных) либо `discover_competitors(project_id, wait=true)` для автопоиска и авто-ключей.
4. `research_keyword(project_id, query)` либо `start_research` + `wait_run`.
5. `get_research_report(run_id)`.
6. `get_recommendation(run_id)` или `regenerate_recommendation`.
7. Контент-брифы: `generate_content_brief(run_id, cluster_id?)`, затем `get_content_brief(brief_id, format="markdown")` после перехода статуса из `pending`.
8. Мониторинг: `set_monitoring`, `run_monitoring`, `get_monitoring_series`, `get_monitoring_diff`.

## Тесты

Бэкенд и MCP-сервер используют pytest (`pytest>=8.3`, `pytest-asyncio`; настройки в `[tool.pytest.ini_options]`):

```bash
cd backend && pytest          # testpaths = tests, asyncio_mode = auto
cd mcp-server && pytest       # testpaths = tests, asyncio_mode = auto
```

Фронтенд (`frontend/package.json`):

```bash
cd frontend
pnpm run dev      # vite
pnpm run build    # tsc --noEmit && vite build
pnpm test         # vitest
```

## Документация

- [ARCHITECTURE.md](ARCHITECTURE.md) — сервисы, слои, потоки данных, БД, миграции, окружение, деплой.
- [STRUCTURE.md](STRUCTURE.md) — дерево репозитория и назначение каталогов.
- [MAP.md](MAP.md) — фича → модуль → файлы, REST-эндпоинты и MCP-инструменты.
- [docs/modules.md](docs/modules.md) — реестр модулей провайдеров, манифест, capabilities, состояния, API и MCP.
- [docs/mcp.md](docs/mcp.md) — MCP-сервер: транспорт, конфигурация, ошибки, инструменты (включая `modules_*` и автопоиск).
- [docs/analysis.md](docs/analysis.md) — анализ ключей: релевантность, интент, приоритет, разрывы, кластеры, исключённые ключи.
- [docs/providers.md](docs/providers.md) — провайдеры SerpAPI, Keys.so, SemRush и LLM: настройки, проверка, коды ошибок.
- [docs/operations.md](docs/operations.md) — эксплуатация: ретраи, rate limiting, хранение снимков, расписание Celery beat.
- [docs/deploy-dokploy.md](docs/deploy-dokploy.md) — деплой через Dokploy.
- [docs/roadmap.md](docs/roadmap.md) — что реализовано и что запланировано (статус, без описания поведения).
- `docs/reference/keysso-openapi.json` — OpenAPI-справочник Keys.so.
- `.env.example` — все переменные окружения.
- `openspec/changes/…/` — спецификация и задачи изменения.

## Лицензия

Собственническая лицензия, все права защищены. Любое использование, копирование, изменение, развёртывание и распространение без предварительного письменного разрешения правообладателя запрещены. Разрешение запрашивается у правообладателя `w1do` через https://github.com/w1do. Полный текст — [LICENSE](LICENSE).
