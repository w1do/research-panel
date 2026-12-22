# Proposal

## Why

Панель собрана как один плоский слой. Маршруты перечислены вручную в `frontend/src/app.tsx`, меню продублировано в `frontend/src/components/layout/sidebar.tsx` (`MAIN_ITEMS`, `SETTINGS_ITEM`), заголовки — в `frontend/src/components/layout/topbar.tsx` (`PAGE_TITLES`), разделы глобального поиска — в `frontend/src/components/layout/global-search.tsx` (`PAGES`). Список защищённых роутеров также статичен: `backend/research_panel/api/router.py` подключает `api/projects.py`, `api/research.py`, `api/runs.py`, `api/monitoring.py`, `api/briefs.py`, `api/settings.py`, `api/modules.py`, `api/spend.py`, `api/meta.py`. MCP-сервер регистрирует инструменты фиксированным кортежем `REGISTRARS` в `mcp-server/research_panel_mcp/tools/__init__.py`.

Из-за этого новый раздел требует правок в четырёх-пяти файлах оболочки, а новое направление (Копирайт, Social) невозможно добавить, не меняя ядро. Уже существующий реестр `backend/research_panel/modules/manifest.py` описывает только модули провайдеров (SerpAPI, Keys.so, SemRush, LLM) и не покрывает страницы, маршруты и MCP-инструменты. Общие проекты, запросы, прогоны, снимки, анализ и брифы — единое ядро, но навигационной модели «направление → модуль → раздел» нет.

## What Changes

- Терминология: **Направление** (`seo`, `copyright`, `social`) — верхняя ось переключателя; **Проект** (клиент/сайт из `projects`, `?project=`) — общая сущность для всех направлений; **Модуль направления** — подключаемая единица внутри направления; **Раздел** — пункт меню и страница, объявляемый модулем; **Реестр** — единственное место сборки маршрутов, меню, заголовков, поиска, API-роутеров и MCP. Модуль провайдера (`backend/research_panel/modules/`, `/api/modules`, страница «Модули») остаётся отдельным понятием.
- Контракт манифестов: направление (`slug`, `title`, `description`, `icon`, `basePath`, `order`, `enabled`, `modules`), модуль (`slug`, `title`, `order`, `enabled`, `sections`, backend-роутер, MCP-регистратор), раздел (`key`, `route`, `title`, `icon`, `order`, `enabled`, `placement`).
- Frontend: пакеты `frontend/src/directions/<slug>/` (`manifest.ts`, `routes.ts`, `pages/`, `components/`, `api/`), реестр `frontend/src/directions/registry.ts`, автодискавери манифестов через `import.meta.glob`, lazy-страницы, переключатель направлений (`SegmentedControl`) рядом с `ProjectSwitcher`, единый источник меню/заголовков/поиска, сохранение проекта и последнего раздела направления, URL `/` для SEO, `/copyright/*`, `/social/*`, скрытие выключенных направлений и модулей, 404 для них.
- Backend: пакеты `backend/research_panel/directions/<slug>/` (`manifest.py`, модули с `router.py`, `schemas.py`, `service.py`, `models.py`, миграции по мере появления артефактов), реестр `backend/research_panel/directions/registry.py`, автоматическое подключение роутеров включённых направлений в `api/router.py` (сборка роутера в `create_app`), отсутствие импортов между направлениями, доступ к общему ядру через сервисный контракт по `project_id`, `run_id`, `cluster_id`, `target_keyword`, собственные таблицы с префиксом направления, флаги включённости в `Settings` (env).
- API `GET /api/directions`: включённые направления, их модули и разделы (сортировка, без секретов и путей реализации), под администраторской авторизацией, формат ошибок `{error:{code,message,details}}` сохраняется.
- MCP: регистрация инструментов из реестра направлений, префикс `<direction>_` для новых инструментов, замороженные имена существующих SEO-инструментов, инструмент `list_directions`, тесты `tools/call`, требования `confirm`, `idempotency_key` и `audit_log` для инструментов направлений, строка в `docs/mcp.md` для каждого инструмента.
- Целевая раскладка: SEO переносит текущие экраны и функциональность (workspace, конкуренты, ресерч, мониторинг, модули провайдеров, настройки) без изменения поведения и адресов; Копирайт — каркас модулей `cards`, `generation`, `templates`, `export` с разделами и пустыми состояниями; Social — каркас модулей `plan`, `posts`, `calendar`, `channels` с разделами и пустыми состояниями. Бизнес-логика карточек и публикаций — отдельные задачи.
- Документация: обновление `README.md`, `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`, `docs/mcp.md`, `docs/modules.md`; новый `docs/directions.md` с правилами добавления направления, модуля и раздела.

## Capabilities

### New Capabilities

- `direction-registry`: реестр направлений, модулей и разделов, сборка навигации, маршрутов, заголовков и поиска, переключатель направлений, сохранение проекта и последнего раздела, флаги включённости, добавление направления без правки ядра.
- `direction-modules`: контракт модуля (frontend и backend), независимость направлений, общее ядро по сервисному контракту, собственные таблицы и миграции, API `GET /api/directions`, изоляция выключенного и сломанного модуля.
- `seo-direction`: SEO-функционал перенесён в направление `seo` модулями, старые URL, API и MCP-имена работают, поведение не изменилось.
- `copyright-direction`: направление Копирайт — каркас модулей `cards`, `generation`, `templates`, `export`, разделы, пустые состояния, данные research-panel только через контракт ядра.
- `social-direction`: направление Social — каркас модулей `plan`, `posts`, `calendar`, `channels`, разделы, пустые состояния, данные research-panel только через контракт ядра.
- `direction-mcp`: регистрация MCP-инструментов из реестра направлений, префикс по slug направления, тесты `tools/call`, `confirm`, `idempotency_key`, аудит и документация.

### Modified Capabilities

- Нет. Существующие контракты проектов, прогонов, анализа, брифов, настроек и инструментов провайдеров сохраняются; их маршруты и имена не меняются.

## Impact

- Frontend: `frontend/src/app.tsx`, `frontend/src/components/layout/app-shell.tsx`, `sidebar.tsx`, `topbar.tsx`, `global-search.tsx`, новый `direction-switcher.tsx`; `frontend/src/lib/routes.ts` (обобщение `routeTo`, перенос констант SEO в направление), новый `frontend/src/lib/direction-storage.ts`; перенос `frontend/src/pages/*` в `frontend/src/directions/seo/pages/*`; новые пакеты `frontend/src/directions/copyright/` и `frontend/src/directions/social/`, реестр `frontend/src/directions/registry.ts` и контекст `frontend/src/directions/context.tsx`.
- Backend: новые `backend/research_panel/directions/base.py`, `registry.py`, пакеты `directions/seo/`, `directions/copyright/`, `directions/social/`; `backend/research_panel/api/router.py` собирает роутер из реестра; `backend/research_panel/app.py` строит реестр на старте; `backend/research_panel/api/projects.py` делится на ядро (проекты, запросы) и роутер конкурентов SEO; `api/research.py`, `api/runs.py`, `api/monitoring.py` разделяются на ядро (чтение прогонов, анализ, брифы) и SEO-роутеры; `backend/research_panel/core/config.py` получает флаги направлений; новый `backend/research_panel/api/directions.py` и `schemas/directions.py`.
- MCP: новый `mcp-server/research_panel_mcp/directions/registry.py` и пакеты направлений; `tools/__init__.py` строит регистрацию из реестра; новый `tools/directions.py` (`list_directions`); существующие файлы `tools/*.py` подключаются как MCP-регистраторы SEO-модулей без переименования инструментов.
- Данные: таблицы существующих сущностей не меняются, миграций в этом изменении нет. Для будущих модулей Копирайта и Social закреплены префиксы таблиц `copyright_` и `social_` и независимые ревизии Alembic.
- Документация: обновления корневых документов и `docs/`, новый `docs/directions.md`.

## Out of Scope

- Полная бизнес-логика карточек Копирайта, генерации, шаблонов, экспорта, контент-плана и публикаций Social.
- Мультитенантность, RBAC сверх текущей админ-авторизации, права на отдельные разделы.
- Смена модели Project, прогонов, снимков и анализа; переименование существующих MCP-инструментов и REST-путей.
- Установка направлений и модулей без релиза (реестр в коде, не плагины).
