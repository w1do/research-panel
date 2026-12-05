# Деплой research-panel в Dokploy

Деплой выполняется как сервис типа Compose из `infra/dokploy/docker-compose.yml`. Файл лежит в `infra/dokploy/`, поэтому контексты сборки указаны как `../..` (корень репозитория) и `../../frontend`.

## Состав сервисов

| Сервис | Образ / команда | Порт (внутри сети) | Зависимости |
|---|---|---|---|
| `postgres` | `postgres:17-alpine` | 5432 | — |
| `redis` | `redis:7-alpine`, `appendonly yes` | 6379 | — |
| `migrations` | backend-образ, `alembic upgrade head` | — | postgres (healthy); завершается, `restart: "no"` |
| `backend` | backend-образ, uvicorn | 8090 | migrations (completed), redis (healthy) |
| `worker` | backend-образ, `celery worker` | — | migrations, redis |
| `beat` | backend-образ, `celery beat` | — | migrations, redis |
| `mcp-server` | `research-panel-mcp` | 8091 | migrations, redis; сети `internal` и `dokploy-network` |
| `frontend` | `frontend/Dockerfile` | 8080 | backend (healthy); сети `internal` и `dokploy-network` |

Внутренняя сеть `internal` (bridge) изолирует сервисы. Внешняя `dokploy-network` нужна только `mcp-server` и `frontend`: через неё Traefik маршрутизирует домены. Host-порты не публикуются.

Образы `backend`, `worker`, `beat` и `migrations` собираются из одного `backend/Dockerfile` (тег `research-panel-backend:local`). `mcp-server` собирается из `mcp-server/Dockerfile`, `frontend` — из `frontend/Dockerfile`.

## Переменные окружения

Задаются во вкладке **Environment** сервиса Dokploy. Файл `.env` в деплое не используется.

Обязательные (compose падает с понятным сообщением, если переменной нет):

| Переменная | Назначение |
|---|---|
| `ADMIN_EMAIL` | Email администратора панели |
| `ADMIN_PASSWORD` | Пароль администратора (минимум 8 символов) |
| `MCP_TOKEN` | Bearer-токен MCP-клиентов (минимум 16 символов) |
| `SECRET_KEY` | Ключ шифрования ключей сервисов в БД (минимум 32 символа). После первого запуска не менять |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Параметры PostgreSQL. Пароль — URL-safe (`A-Z a-z 0-9 - . _ ~`), так как из него собирается `DATABASE_URL` |
| `CORS_ORIGINS` | Домен фронтенда, например `https://panel.example.com` |
| `MCP_ALLOWED_HOSTS` | Домен MCP, например `mcp.example.com`. Без него MCP-сервер отклонит запросы по проверке `Host` |

Необязательные (значения по умолчанию из compose):

| Переменная | По умолчанию |
|---|---|
| `TZ` | `Europe/Moscow` |
| `LOG_LEVEL` | `INFO` |
| `RESEARCH_MAX_DOMAINS` | `30` |
| `KEYWORDS_PER_DOMAIN` | `100` |
| `PROVIDER_CACHE_TTL_SECONDS` | `21600` |
| `CELERY_CONCURRENCY` | `2` (сервис `worker`) |
| `CELERY_BEAT_LOG_LEVEL` | `INFO` (сервис `beat`) |
| `STALE_RUNNING_MINUTES` | `30` |
| `STALE_PENDING_MINUTES` | `60` |

Фиксированные значения, которые compose задаёт сам и менять через Environment нельзя: `TASK_MODE=celery`, `REDIS_URL=redis://redis:6379/0`, `DATABASE_URL` (собирается из `POSTGRES_*` и хоста `postgres`), `MCP_HOST=0.0.0.0`, `MCP_PORT=8091`.

Ключи SerpAPI, Keys.so, SemRush и LLM в Environment не задаются. Они вводятся в интерфейсе или через MCP и хранятся в БД в зашифрованном виде.

Полный список и описания — в `.env.example`.

## Домены и Traefik

Домены и сертификаты настраиваются в UI Dokploy, не в compose:

- `frontend`, порт **8080** — домен панели; значение совпадает с `CORS_ORIGINS`.
- `mcp-server`, порт **8091** — домен MCP; значение совпадает с `MCP_ALLOWED_HOSTS`.

Остальные сервисы наружу не публикуются.

## Первый деплой

1. В Dokploy создайте сервис типа Compose, укажите репозиторий и путь к compose-файлу `infra/dokploy/docker-compose.yml`.
2. Заполните переменные из таблицы выше во вкладке Environment.
3. Назначьте домены `frontend` (8080) и `mcp-server` (8091).
4. Запустите деплой. Порядок: `postgres` и `redis` становятся healthy, затем `migrations` применяет миграции и завершается с кодом 0, после чего стартуют `backend`, `worker`, `beat`, `mcp-server` и `frontend`.
5. Проверьте работоспособность (см. ниже).

## Проверка после деплоя

```bash
# Backend (через внешний домен фронтенда, Traefik проксирует /api):
curl -s https://panel.example.com/api/health

# MCP (health без токена):
curl -s https://mcp.example.com/health
# {"status":"ok"}
```

Без токена MCP-путь `/mcp` отвечает `401`; с токеном — см. `docs/mcp.md`.

Статус миграций: в логах сервиса `migrations` должна быть строка `alembic upgrade head` без ошибок и код выхода 0.

## Сборка и CI

Job `docker` в GitHub Actions (`.github/workflows/ci.yml`) собирает образы backend, mcp-server и frontend через `docker/build-push-action`. Compose в Dokploy собирает образы локально по `build:`; тег `research-panel-*:local` задан в compose-файле.

## Проверка compose-файла

Job `docker` в CI создаёт `.env.ci` с тестовыми значениями и проверяет оба compose-файла. Локально то же самое:

```bash
printf '%s\n' \
  'POSTGRES_USER=research_panel' \
  'POSTGRES_PASSWORD=testpassword' \
  'POSTGRES_DB=research_panel' \
  'ADMIN_EMAIL=admin@example.com' \
  'ADMIN_PASSWORD=testadminpassword' \
  'MCP_TOKEN=testmcptoken0123456789' \
  'SECRET_KEY=testsecretkey0123456789abcdef0123456789' \
  'CORS_ORIGINS=http://localhost:5180' \
  'MCP_ALLOWED_HOSTS=localhost,127.0.0.1,mcp-server' \
  > .env.ci
docker compose --env-file .env.ci -f infra/dokploy/docker-compose.yml config -q
```

Команда возвращает код 0, если переменные заданы и файл валиден. Не коммитьте `.env.ci` с реальными значениями.

## Связанные документы

- MCP-сервер и подключение клиентов: `docs/mcp.md`.
- Переменные окружения: `.env.example`.
