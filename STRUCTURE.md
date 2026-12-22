# Структура репозитория

Короткое дерево каталогов и назначение каждого. Файлы и точки входа по фичам — в [MAP.md](MAP.md), устройство — в [ARCHITECTURE.md](ARCHITECTURE.md).

```text
research-panel/
├── README.md                  Входной документ: стек, быстрый старт, MCP, тесты, ссылки на docs/
├── ARCHITECTURE.md            Сервисы, слои, потоки данных, БД, окружение, деплой
├── STRUCTURE.md               Это дерево
├── MAP.md                     Фича → модуль → файлы, эндпоинты, MCP-инструменты
├── docker-compose.yml         Локальный стек: postgres, redis, migrations, backend, worker, beat, mcp-server, frontend
├── .env.example               Шаблон переменных окружения (без ключей провайдеров)
├── backend/                   Python 3.12 / uv: FastAPI-приложение и Celery
│   ├── research_panel/
│   │   ├── main.py            ASGI-точка входа для uvicorn
│   │   ├── app.py             Сборка FastAPI: роутеры, CORS, обработчики ошибок
│   │   ├── api/               HTTP-эндпоинты (/api/*)
│   │   ├── schemas/           Pydantic-контракты запросов и ответов
│   │   ├── modules/           Манифесты модулей провайдеров и ModuleService
│   │   ├── services/          Бизнес-логика: ресерч, рекомендации, брифы, автопоиск, анализ, настройки, расходы
│   │   │   └── keyword_analysis/  Детерминированный анализ ключей
│   │   ├── providers/         Адаптеры SerpAPI, Keys.so, SemRush (v3-фасад и v4-клиент), LLM; HTTP-транспорт, кэш, cooldown, реестр
│   │   ├── repositories/      Запросы к БД
│   │   ├── models/            SQLAlchemy-модели и enum'ы
│   │   ├── tasks/             Celery-приложение и фоновые задачи
│   │   └── core/              Настройки, БД, шифрование, логирование, исключения
│   ├── alembic/               Миграции (0001–0010) и alembic.ini в backend/
│   ├── tests/                 pytest: API, сервисы, провайдеры, миграции, модули
│   ├── Dockerfile             Образ для backend, worker, beat и migrations
│   └── pyproject.toml         Зависимости, pytest/ruff/mypy
├── mcp-server/                Python / uv: MCP-сервер streamable HTTP
│   ├── research_panel_mcp/
│   │   ├── server.py, main.py Транспорт /mcp, /health, точка входа research-panel-mcp
│   │   ├── config.py, auth.py Настройки и Bearer-авторизация
│   │   ├── runtime.py, db.py  Доступ к БД и сервисам backend-пакета
│   │   ├── calls.py           Логирование вызовов инструментов
│   │   └── tools/             Инструменты MCP по областям (projects, queries, competitors, discovery, modules, research, runs, reports, analysis, briefs, recommendations, monitoring, regions, settings, spend)
│   ├── tests/                 pytest MCP-инструментов и протокола
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                  React 19 + Vite + TypeScript SPA
│   ├── src/
│   │   ├── pages/             Страницы маршрутов: workspace (/), competitors, research, monitoring, modules, settings, login, 404
│   │   ├── components/        UI: layout (рейл/шапка), modules, competitors, research, monitoring, projects, settings, common, ui
│   │   ├── api/               HTTP-клиент, хуки React Query, типы
│   │   ├── lib/               Маршруты, константы, форматирование, ошибки
│   │   └── providers/, hooks/, test/
│   ├── nginx/                 Шаблон nginx: статика и прокси /api на backend
│   ├── Dockerfile, package.json, vite.config.ts, tailwind.config.ts
├── docs/                      Тематическая документация: mcp.md, providers.md, modules.md, operations.md, analysis.md, deploy-dokploy.md, roadmap.md, reference/
├── openspec/                  Спецификации изменений: proposal/design/tasks по каждой задаче (#8, #11, #13, #16, #17, #18, #99)
├── infra/                     Деплой: infra/dokploy/docker-compose.yml для Dokploy
└── .github/workflows/ci.yml   CI: линтеры, тесты, сборка образов, валидация compose
```
