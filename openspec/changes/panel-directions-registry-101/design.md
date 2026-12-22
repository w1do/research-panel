# Design: направления панели через registry (#101)

Статус: **предложено.** Решения ниже фиксируют целевую архитектуру и контракт. Пути, помеченные как целевые, в репозитории ещё не созданы; существующие пути указаны по текущему состоянию кода. Реализация не начата.

## Context

- Frontend: React 19, TypeScript, Vite, react-router 7, TanStack Query, Radix/Tailwind, lucide-react. Маршруты статичны в `frontend/src/app.tsx`: `/login` и `/` (`RequireAuth` + `AppShell`) с детьми `index` (Workspace), `competitors`, `research`, `monitoring`, `modules`, `settings`, `*`. Меню продублировано в `frontend/src/components/layout/sidebar.tsx` (`MAIN_ITEMS`, `SETTINGS_ITEM`), заголовки — в `topbar.tsx` (`PAGE_TITLES`), разделы поиска — в `global-search.tsx` (`PAGES`). `AppShell` (`components/layout/app-shell.tsx`) содержит подписку на событие `RUN_IN_PROGRESS_EVENT` и переход на `/research?run=`.
- Оболочка знает SEO-специфику: `topbar.tsx` рендерит `NotificationsBell` через `useRuns`, `sidebar.tsx` знает константы `ROUTES`, `app-shell.tsx` знает путь ресерча. `frontend/src/lib/routes.ts` содержит фиксированный `ROUTES` и тип `AppPath`; `routeTo(path, {project, run, tab})` собирает query.
- Проект — общая сущность `Project`: `frontend/src/hooks/use-project-context.ts` читает `?project=`, дублирует в `localStorage` (`frontend/src/lib/project-storage.ts`, ключ `research-panel.project`), при смене проекта удаляет `run`. `ProjectSwitcher` (`components/layout/project-switcher.tsx`) — Select с `aria-label="Проект"`. `SegmentedControl` (`components/ui/segmented-control.tsx`) — готовый контрол с `aria-pressed` и иконками.
- Backend: Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, PostgreSQL, Redis, Celery. `backend/research_panel/api/router.py` статичен: `protected = APIRouter(dependencies=[Depends(get_current_admin)])` подключает проектные, ресерч, прогоны, мониторинг, брифы, настройки, модули провайдеров, расходы и meta; `api_router` включает `health`, `auth`, `protected`; `create_app` в `backend/research_panel/app.py` монтирует его с префиксом `/api`. Авторизация — Bearer-токен единственного администратора, все `/api`, кроме `GET /api/health` и `POST /api/auth/login`, защищены. Ошибки — `{error:{code,message,details}}` (`api/errors.py`, `core/exceptions.py`), доменные коды `not_found`, `validation_failed`, `conflict`, `unauthorized` и др.
- Backend уже имеет модульность провайдеров: `backend/research_panel/modules/manifest.py` (`Capability`, `SettingField`, `ModuleManifest`, `MANIFESTS`), `providers/registry.py`, `api/modules.py`, `services/factory.py` (`build_services` → `Services`). Это модули **провайдеров**, а не модули направлений.
- Общее ядро домена: проекты, ключевые запросы, конкуренты, прогоны, снимки (JSONB `data`), рекомендации, контент-брифы, настройки сервисов, аудит; анализ кластеров/разрывов/возможностей — `services/keyword_analysis`, `services/analysis.py`, REST `/api/runs/{id}/analysis`, `/api/runs/{id}/briefs`.
- Настройки — `backend/research_panel/core/config.py` (`Settings`, pydantic-settings, `get_settings` с `lru_cache`); флагов направлений и модулей направлений сейчас нет.
- MCP: FastMCP на `/mcp`, `mcp-server/research_panel_mcp/server.py`; инструменты лежат в `mcp-server/research_panel_mcp/tools/*.py`, регистрируются через `REGISTRARS` в `tools/__init__.py` (`register_modules`), тесты — `mcp-server/tests/test_tools.py` (`EXPECTED_TOOLS`, вызовы через `tools/call`), `test_modules.py`; мутирующие вызовы пишут `audit_log` с `Actor.MCP`, секреты не логируются (`calls.py`).
- Документация: `README.md`, `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`, `docs/analysis.md`, `docs/mcp.md`, `docs/modules.md`, `docs/providers.md`, `docs/operations.md`, `docs/roadmap.md`. Текущий head Alembic — `0010_semrush_v4`.

## Goals / Non-Goals

### Goals

- Ввести Направление как верхнюю ось панели (`seo`, `copyright`, `social`) и переключатель направлений в шапке рядом с выбором Проекта.
- Собирать маршруты, меню, заголовки, глобальный поиск, API-роутеры и MCP-инструменты из реестра манифестов; оболочка и ядро не содержат конкретных пунктов направлений.
- Сохранить SEO-функционал и его адреса, API и MCP-имена без регрессий; перенести SEO-код в пакет направления.
- Заложить рабочий каркас Копирайта и Social: манифесты, модули, разделы, пустые состояния; без бизнес-логики карточек и публикаций.
- Обеспечить независимость направлений: нет импортов между направлениями, общее ядро доступно через сервисный контракт, свои таблицы и миграции, изоляция выключенного или сломанного модуля.
- Дать API `GET /api/directions` и MCP-инструмент `list_directions` как сверяемый контракт включённых направлений, модулей и разделов.

### Non-Goals

- Полная реализация карточек, генерации, шаблонов, экспорта, контент-плана, постов, календаря и каналов.
- Изменение модели Project, прогонов, снимков, анализа и брифов; переименование существующих REST-путей и MCP-инструментов.
- RBAC и права на отдельные разделы сверх админ-авторизации; мультитенантность.
- Установка направлений и модулей без релиза; горячая загрузка плагинов.
- Новые таблицы и миграции в этом изменении.

## Decisions

### 1. Терминология и разграничение понятий

| Термин | Код | Значение | Где проявляется |
|---|---|---|---|
| Направление | `Direction`, slug `seo` \| `copyright` \| `social` | Верхняя ось панели: собственные навигация, страницы, API, MCP и данные | Переключатель в шапке, URL `/`, `/copyright/*`, `/social/*` |
| Проект | `Project` | Клиент/сайт из таблицы `projects`; общий для всех направлений | `?project=`, `ProjectSwitcher`, `useProjectContext`, `research-panel.project` |
| Модуль направления | `DirectionModule` | Подключаемая единица внутри направления: доменная логика, API, MCP, при необходимости таблицы и страницы | `modules` в манифесте направления |
| Модуль провайдера | `ModuleManifest` (существующий) | Интеграция внешнего источника: SerpAPI, Keys.so, SemRush, LLM | `backend/research_panel/modules/`, `/api/modules`, страница «Модули» |
| Раздел | `Section` | Пункт меню и страница, объявляемые модулем | `sections` в манифесте модуля |
| Реестр | `Registry` | Сборка из манифестов маршрутов, меню, заголовков, поиска, роутеров и MCP | `directions/registry.py` (backend), `directions/registry.ts` (frontend) |

Правила терминологии:

- Верхний переключатель в задаче пользователя назван «проект», но в коде, API, UI и документации это **Направление**; **Проект** — только клиент/сайт. Подпись переключателя и `aria-label` — «Направление»; `ProjectSwitcher` остаётся «Проект».
- Слово «модуль» без уточнения в документации запрещено: «модуль направления» и «модуль провайдера». В коде типы не смешиваются: `DirectionModuleManifest` (новый) и существующий `ModuleManifest` (провайдеры); `/api/modules` остаётся API модулей провайдеров, `/api/directions` — направлений; страница `/modules` остаётся разделом «Модули» модуля `providers` направления SEO.
- UI-подписи SEO не переименовываются: «Workspace», «Конкуренты», «Ресерч», «Мониторинг», «Модули», «Настройки».

### 2. Контракт манифестов

Манифест — декларативные данные без побочных эффектов и без импорта FastAPI/React-страниц (backend), без импорта страниц в модуль (frontend использует `lazy`).

**Направление** (`DirectionManifest`, backend `directions/base.py`; frontend `directions/types.ts`):

| Поле | Тип | Обязательное | Правило |
|---|---|---|---|
| `slug` | str | да | `^[a-z][a-z0-9-]*$`, уникален; `seo`, `copyright`, `social` |
| `title` | str | да | Подпись переключателя и заголовок по умолчанию |
| `description` | str | да | Для `/api/directions`, документации и поиска |
| `icon` | str | да | Имя иконки lucide в kebab-case; неизвестное имя даёт `Circle` и предупреждение в тесте |
| `base_path` | str | да | `"/"` только у SEO; иначе `"/copyright"`, `"/social"`; без завершающего слэша; уникален |
| `order` | int | да | Возрастание; при равенстве — `slug` |
| `enabled` | bool | да | Статический флаг релиза; `false` не переопределяется env |
| `modules` | tuple | да | Модули направления |

**Модуль направления** (`DirectionModuleManifest`):

| Поле | Тип | Назначение |
|---|---|---|
| `slug` | str | Уникален в направлении, `^[a-z][a-z0-9-]*$` |
| `title` | str | Подпись группы/документация |
| `order` | int | Порядок модулей и их разделов при равенстве |
| `enabled` | bool | Статический флаг; `false` не переопределяется env |
| `sections` | tuple | Разделы модуля; может быть пустым у API/MCP-only модуля |
| `router` | str \| null | Backend: `"<package>:<attribute>"`, например `"research_panel.directions.seo.modules.competitors.router:router"`; импортируется только у включённого модуля |
| `mcp_registrar` | str \| null | Backend: логический ключ регистратора MCP (например `"seo.competitors"`); backend его не импортирует, ключ разрешает MCP-реестр |
| `migrations` | str \| null | Backend: необязательный тег/префикс собственных миграций модуля (например `"copyright_cards"`); реестр миграции не импортирует и не исполняет, поле служит для принадлежности и документации. В этом изменении миграций нет |
| `component` | только frontend | Раздел получает `component: LazyExoticComponent<ComponentType>`; backend это поле не описывает |

**Раздел** (`SectionManifest`):

| Поле | Тип | Правило |
|---|---|---|
| `key` | str | `^[a-z][a-z0-9-]*$`, уникален в модуле; полный id — `<direction>.<module>.<key>` |
| `route` | str | Путь относительно `base_path`: `""` (корень направления) или сегменты `^[a-z0-9-]+(/[a-z0-9-]+)*$`; без ведущего и завершающего слэша |
| `title` | str | Заголовок раздела в меню, шапке и поиске |
| `icon` | str | Имя иконки lucide |
| `order` | int | Возрастание; при равенстве — `key` |
| `enabled` | bool | Статический флаг раздела |
| `placement` | `"main"` \| `"footer"` | По умолчанию `"main"`; SEO-настройки — `"footer"` (как нижняя иконка в рейле) |

Полный путь раздела: при `base_path = "/"` — `route == "" ? "/" : "/" + route`; иначе — `route == "" ? base_path : base_path + "/" + route`. Например, SEO `route="competitors"` → `/competitors`; Копирайт `route="cards"` → `/copyright/cards`.

Инварианты, проверяемые реестром при сборке (backend — на старте приложения, frontend — при импорте реестра в тестах и dev, ошибка в продакшене логируется и валит сборку контрактным тестом):

- уникальность slug направлений, `base_path`, полных маршрутов разделов и полных id разделов;
- у направления с разделами не менее одного включённого раздела, иначе направление не попадает в API и переключатель;
- разделы с одинаковым маршрутом в разных направлениях запрещены;
- `placement="footer"` допустим только для модуля, у которого один раздел;
- служебные поля `router`, `mcp_registrar`, `migrations` не попадают в `/api/directions` и в публичные ответы.

Включённость вычисляется как `манифест.enabled` **И** флаги окружения (решение 4). Выключенная сущность не попадает в меню, поиск, маршруты, API-роутеры и MCP; её URL даёт 404.

Обоснование: декларативные манифесты позволяют реестру строить маршруты, меню, роутеры и MCP без правок ядра; ранняя проверка инвариантов ловит дубли до запуска.

### 3. Границы ядра и направлений

**Frontend.** Ядро: `frontend/src/app.tsx`, `components/layout/*` (кроме SEO-расширений), `components/ui/*`, `components/common/*`, `providers/*`, `api/client.ts`, `api/types.ts`, `api/hooks/*` (общие), `lib/routes.ts` (только `routeTo`), `lib/project-storage.ts`, `directions/types.ts`, `directions/registry.ts`, `directions/context.tsx`, `directions/icons.ts`. Ядро импортирует реестр и типы, но не конкретные манифесты направлений и не страницы направлений. Направление импортирует ядро и UI-кит; импорт между направлениями запрещён. Проверка — тест `frontend/src/directions/architecture.test.ts` (целевой), который читает исходники и падает на импорте `@/directions/<другой>` и на импорте SEO-путей из ядра.

SEO-специфика выносится из ядра явно: `NotificationsBell` и подписка на `RUN_IN_PROGRESS_EVENT` переезжают в `frontend/src/directions/seo/components/` и подключаются через необязательные расширения манифеста направления (решение 5). `lib/routes.ts` теряет `ROUTES` и `AppPath`: `routeTo(path: string, search)` принимает любой путь; константы SEO-путей живут в `frontend/src/directions/seo/routes.ts` и используются страницами SEO.

**Backend.** Ядро — `core/`, `models/` (существующие таблицы), `repositories/`, `services/` (общие сервисы), `schemas/` (общие), `api/` (ядро), `providers/`, `modules/` (модули провайдеров). Направление импортирует ядро; ядро не импортирует направления, кроме `directions/registry.py` и `api/router.py` (которые только собирают реестр). Направления не импортируют друг друга. Проверка — тест `backend/tests/test_direction_isolation.py` (целевой) с разбором AST всех файлов `research_panel/directions/**`.

Доступ к общему ядру — только через сервисный контракт, без SQL по таблицам ядра из модулей направлений. Целевой порт `backend/research_panel/directions/contract.py` (`ResearchCoreContract`, протокол) с методами:

- `project(project_id)` — карточка проекта;
- `run(run_id)` — карточка прогона и статус;
- `run_analysis(run_id)` — результат анализа: кластеры, разрывы, свободный спрос (opportunities);
- `cluster(run_id, cluster_id)` — кластер и его ключи;
- `keywords(run_id, cluster_id=None)` — ключи с частотностью и интентом;
- `briefs(run_id)` и `brief(brief_id)` — контент-брифы;
- `resolve_target_keyword(project_id, target_keyword)` — нормализация целевого ключа проекта.

Ключи контракта: `project_id`, `run_id`, `cluster_id`, `target_keyword`. Реализация — фасад над существующими `services/` (`RunService`, `QueryService`, `BriefService`, `ProjectService`, `services/keyword_analysis`); модули направлений получают его через фабрику сервисов, не создают свои сессии к таблицам ядра.

**Данные направлений.** Свои таблицы — только под собственные артефакты направления; префикс таблиц по slug: SEO сохраняет существующие имена без переименования, Копирайт — `copyright_`, Social — `social_`. Имена моделей и таблиц не пересекаются с ядром. Модули не создают FK на таблицы других направлений; ссылки на ядро (`project_id`, `run_id`) хранятся как целые числа с индексом и проверяются сервисом. Миграции направления не изменяют таблицы ядра и других направлений, имеют собственные файлы в `backend/alembic/versions/` и линейный `down_revision`; в этом изменении ревизий нет (head `0010_semrush_v4`).

Обоснование: явные границы дают независимость направлений и переиспользование общего ядра; архитектурные тесты фиксируют запрет импортов, чтобы со временем границы не расползлись.

### 4. Backend: реестр, флаги, сборка роутера, `/api/directions`

Целевая раскладка:

```
backend/research_panel/directions/
  __init__.py
  base.py                      # DirectionManifest, DirectionModuleManifest, SectionManifest
  registry.py                  # discover/build, эффективные флаги, сборка роутера, реестр для MCP
  contract.py                  # ResearchCoreContract (порт ядра)
  seo/
    __init__.py
    manifest.py                # DIRECTION: DirectionManifest
    modules/
      workspace/__init__.py    # без router: страницы используют ядро /api/projects, queries
      competitors/router.py    # конкуренты и автопоиск (перенесено из api/projects.py)
      research/router.py       # запуск ресерча, retry, regenerate (перенесено из api/research.py, api/runs.py)
      monitoring/router.py     # мониторинг (перенесено из api/monitoring.py)
      providers/__init__.py    # без router: страница модулей провайдеров, API ядра /api/modules
      settings/__init__.py     # без router: страница настроек, API ядра /api/settings, /api/spend
  copyright/
    __init__.py
    manifest.py                # модули cards, generation, templates, export
  social/
    __init__.py
    manifest.py                # модули plan, posts, calendar, channels
```

Обязателен для пакета направления `manifest.py` с атрибутом `DIRECTION`. Целевой состав пакета направления — `manifest.py`, `router.py`, `schemas.py`, `service.py`, `models.py`, а у модуля — `modules/<slug>/` с теми же файлами по мере появления логики; каталог и файлы создаются, когда у модуля появляется соответствующий код, пустые файлы-заглушки не заводятся. В этом изменении создаются манифесты и SEO-роутеры трёх модулей; агрегирующий `router.py` направления необязателен: реестр собирает роутеры из манифестов модулей.

Реестр (`directions/registry.py`, целевой):

- `discover_directions()` — обходит пакеты в `research_panel.directions.__path__` через `pkgutil.iter_modules`, импортирует только `manifest.py` (лёгкие модули без FastAPI) и возвращает кортеж `DirectionManifest`; явная регистрация в списке не требуется.
- `build_registry(settings: Settings) -> DirectionRegistry` — применяет эффективные флаги, проверяет инварианты, строит индексы по slug, полному пути раздела, направлению/модулю. Кэшируется на процесс в `app.state.directions` (и отдельно в MCP-процессе).
- `DirectionRegistry.visible_directions()` — включённые направления, у которых есть хотя бы один включённый модуль с включённым разделом, в порядке сортировки; для `/api/directions` и frontend. В ответ попадают только модули с хотя бы одним включённым разделом; API/MCP-only модули в `/api/directions` не отдаются.
- `DirectionRegistry.api_router()` — `APIRouter` из роутеров модулей, включённых в направлении; для выключенного модуля `router` не импортируется.
- `DirectionRegistry.mcp_registrars()` — ключи `mcp_registrar` включённых модулей; для выключенных не резолвятся.

Импорт роутера модуля выполняется через `importlib.import_module` по строке `package:attribute`. Ошибка импорта или отсутствие атрибута у **включённого** модуля перехватывается: ошибка пишется в лог с `direction` и `module`, модуль исключается из роутеров, API `/api/directions`, MCP и меню; остальные модули и направления продолжают работать. Ошибка импорта выключенного модуля не возникает, потому что импорт не выполняется. Контрактный тест проверяет, что выключенный модуль не импортируется (подмена `importlib.import_module`), а сломанный включённый не ломает соседние.

**Флаги в `Settings`** (`backend/research_panel/core/config.py`, целевое):

| Поле | Env | По умолчанию | Формат |
|---|---|---|---|
| `directions_enabled` | `DIRECTIONS_ENABLED` | `["seo", "copyright", "social"]` | Список slug через запятую, `NoDecode` + валидатор; пустая строка — ни одного направления |
| `directions_modules_disabled` | `DIRECTIONS_MODULES_DISABLED` | `[]` | Список `<direction>.<module>` через запятую |

Эффективная включённость модуля: `manifest.direction.enabled` И `manifest.module.enabled` И `direction.slug in directions_enabled` И `f"{direction}.{module}" not in directions_modules_disabled`. Раздел включён, если включён его модуль И `section.enabled`. Манифестный `enabled=false` окружением не включается. Неизвестные slug в env логируются предупреждением и игнорируются; дубли дедуплицируются. Значения — только имена, не секреты.

**Сборка API.** `api/router.py` перестаёт быть статическим списком: функция `build_api_router(settings)` (целевая) или сборка в `create_app`:

- публичные роутеры: `health.router`, `auth.router` (без изменений);
- защищённое ядро под `Depends(get_current_admin)`: проекты и запросы, чтение прогонов, анализ, рекомендации, брифы, настройки сервисов, модули провайдеров, расходы, meta, `directions.router`;
- защищённые роутеры направлений: для каждого включённого модуля — `registry.api_router()` или отдельные роутеры, подключённые в `protected`.

Ядро после разделения:

| Группа API | Где | Что |
|---|---|---|
| Ядро, всегда | `api/projects.py` (часть), `api/runs.py` (часть), `api/briefs.py`, `api/settings.py`, `api/modules.py`, `api/spend.py`, `api/meta.py`, `api/auth.py`, `api/health.py`, `api/directions.py` | Проекты и запросы; чтение прогонов, анализ, рекомендации и брифы; настройки сервисов; модули провайдеров; расходы; справочники; вход; здоровье; направления |
| SEO `competitors` | `directions/seo/modules/competitors/router.py` | Список/добавление/удаление конкурентов, автопоиск, кандидаты и калибровка (из `api/projects.py`) |
| SEO `research` | `directions/seo/modules/research/router.py` | Запуск ресерча, повторный запуск и перегенерация рекомендации (из `api/research.py`, `api/runs.py`) |
| SEO `monitoring` | `directions/seo/modules/monitoring/router.py` | Мониторинг и его ряды/диффы (из `api/monitoring.py`) |
| SEO `workspace`, `providers`, `settings` | роутеров нет | Страницы работают с ядром `/api/projects`, `/api/modules`, `/api/settings`, `/api/spend` |

Пути, методы, тела, коды ответов и теги OpenAPI существующих SEO-эндпоинтов сохраняются. Контрактная проверка — сравнение таблицы `(method, path)` OpenAPI для SEO до и после переноса; ни один путь не удаляется и не добавляется кроме `/api/directions`.

**`GET /api/directions`** (`api/directions.py`, схема `schemas/directions.py`, целевые): под администраторской авторизацией, как остальные `/api`; 401 — `{error:{code:"unauthorized",...}}`. Ответ `200`:

```json
{
  "items": [
    {
      "slug": "seo",
      "title": "SEO",
      "description": "...",
      "icon": "search",
      "base_path": "/",
      "order": 10,
      "modules": [
        {
          "slug": "competitors",
          "title": "Конкуренты",
          "order": 20,
          "sections": [
            {
              "key": "competitors",
              "route": "competitors",
              "title": "Конкуренты",
              "icon": "swords",
              "order": 10,
              "placement": "main"
            }
          ]
        }
      ]
    }
  ]
}
```

Правила: только включённые направления, модули с хотя бы одним включённым разделом и включённые разделы; сортировка по `order` и slug/key; в ответе нет `router`, `mcp_registrar`, `migrations`, значений env, секретов, флагов выключенных сущностей; `enabled` в ответах не отдаётся, потому что список содержит только включённое. Для MCP `list_directions` возвращает тот же объект. Формат ошибок не меняется.

Обоснование: один реестр на backend становится источником правды для API, MCP и флагов; ленивый импорт изолирует выключенные и сломанные модули, а `/api/directions` позволяет UI сверять включённость без пересборки.

### 5. Frontend: реестр, маршруты, оболочка

Целевая раскладка:

```
frontend/src/directions/
  types.ts                      # DirectionManifest, DirectionModuleManifest, SectionManifest
  registry.ts                   # import.meta.glob, валидация, индексы
  icons.ts                      # имя lucide -> компонент, fallback Circle
  context.tsx                   # DirectionsProvider, useDirections (GET /api/directions)
  architecture.test.ts          # запрет импортов между направлениями и SEO из ядра
  seo/
    manifest.ts
    routes.ts                   # SEO_ROUTES вместо ROUTES
    pages/                      # workspace, competitors, research, monitoring, modules, settings
    components/                 # notifications-bell, run-in-progress-listener
  copyright/
    manifest.ts
    routes.ts
    pages/                      # cards, generation, templates, export
    components/
  social/
    manifest.ts
    routes.ts
    pages/                      # plan, posts, calendar, channels
    components/
```

- `registry.ts`: `import.meta.glob("./*/manifest.ts", { eager: true })` собирает манифесты (лёгкие, страницы не тянутся); `DIRECTIONS` — отсортированный кортеж; экспорт `getDirectionForPath(pathname)` (самый длинный `basePath`, совпадающий с границей сегмента; `"/"` — SEO по умолчанию), `getDirectionBySlug`, `getSections(direction)`, `getHomePath(direction)`, `resolveSectionPath(direction, section)`. Валидация дублей slug/path/id — как в решении 2; при ошибке реестр бросает исключение, тесты падают.
- `icons.ts`: закрытый словарь имён lucide (`search`, `swords`, `activity`, `blocks`, `settings`, `layout-dashboard`, `pen-line`, `share-2`, `file-text`, ...); неизвестное имя → `Circle`, тест проверяет, что все имена манифестов есть в словаре.
- Контекст направлений: `DirectionsProvider` запрашивает `GET /api/directions` через общий `api`-клиент и TanStack Query (ключ `directions`), кэширует на сессию. Пока запрос идёт, `AppShell` показывает скелетон оболочки; при ошибке используется локальная включённость манифестов (деградация без падения) и записывается ошибка в консоль; API-запросы страниц всё равно ограничены серверными роутерами. Эффективная включённость: локальная (`enabled` в манифестах) И серверная (ответ `/api/directions`). Если сервер отдал направление/модуль/раздел, они включены; отсутствие в ответе — выключено.
- `DirectionsProvider` вычисляет: `enabledDirections` (в локальном манифесте есть хотя бы один включённый раздел и направление есть в ответе), для каждой — включённые модули и разделы по ключу (`module.slug`, `section.key`). Направления без включённых разделов скрыты.
- **Маршруты** строятся в `app.tsx` из реестра: `/login` и `*` остаются ядром; внутри `/` (`RequireAuth` + `AppShell`) для каждого включённого локально раздела создаётся lazy-маршрут `{ path, element: <DirectionGate direction={slug}><Suspense>... }`. SEO-раздел с `route=""` — `index: true`. Для направления с `basePath != "/"` и без раздела `route=""` добавляется маршрут `basePath` с редиректом на домашний раздел (проект сохраняется). Домашний раздел — включённый раздел с `route=""`, иначе первый по сортировке. 404 — существующая `NotFoundPage` внутри `AppShell`.
- `DirectionGate` использует контекст: пока ответ `/api/directions` грузится — скелетон; если направление/раздел не включён сервером — рендерит `NotFoundPage` без редиректа; если включён — детей. Прямой URL выключенного направления или модуля даёт страницу 404 (SPA, HTTP 200).
- **Меню**: `Sidebar` получает пункты из `useDirections()`: активное направление → его включённые разделы в порядке `order`, `placement="main"` сверху, `placement="footer"` внизу (SEO «Настройки» остаются внизу рейла). Ссылки несут `?project=`. Иконки — `icons.ts`; активность — по полному пути раздела (`startsWith` с границей сегмента). Логотип ведёт на домашний раздел активного направления с проектом.
- **Шапка**: `Topbar` берёт заголовок из активного раздела (самый длинный совпавший маршрут среди включённых разделов), иначе из направления, иначе «Research Panel». Справа: `DirectionSwitcher` (новый `components/layout/direction-switcher.tsx` на `SegmentedControl`, options — включённые направления в порядке `order`, `aria-label="Направление"`, скрыт при одном направлении), `ProjectSwitcher`, `GlobalSearch`, `UserChip`, расширения направления (`shell.topbarActions`). Правый порядок сохраняет текущий вид SEO, кроме добавленного переключателя.
- **Переключатель направлений**: при выборе направления целевой путь — последний раздел этого направления из `localStorage` (ключ `research-panel.direction.<slug>.section`, хранится полный путь без query), если он всё ещё включён и принадлежит направлению; иначе домашний раздел. Навигация через `routeTo(target, { project: projectId })`: `?project=` сохраняется, `run` и `tab` не переносятся. Переход пишется в историю (push), `Back` возвращает предыдущий экран. При нахождении на разделе направления его полный путь записывается в `localStorage` (`frontend/src/lib/direction-storage.ts`, целевой).
- **Глобальный поиск**: `PAGES` заменяется на включённые разделы всех включённых направлений (поиск по `title`), с указанием направления в подписи; выбор раздела навигирует на его путь с проектом. Проекты остаются отдельной группой: выбор проекта меняет `?project=` и ведёт на домашний раздел текущего направления (а не на SEO workspace). Текущее поведение SEO при этом сохраняется для SEO.
- **Проект**: `useProjectContext` и `ProjectSwitcher` не меняются; переключение проекта остаётся на текущем маршруте и сохраняет направление. Переключение направления не сбрасывает проект. `routeTo` обобщается: `routeTo(path: string, { project, run, tab })`.
- **SEO-расширения**: манифест направления может объявлять `shell: { topbarActions?: LazyExoticComponent[], listeners?: LazyExoticComponent[] }` (frontend-only, в API не входит). `AppShell` рендерит `topbarActions` активного направления в шапке и `listeners` внутри оболочки. SEO объявляет `NotificationsBell` (из текущего `topbar.tsx`) и `RunInProgressListener` (из текущего `app-shell.tsx`). Ядро не импортирует `useRuns` и путь `/research`.
- **Старые адреса SEO**: `base_path="/"`, поэтому `/`, `/competitors`, `/research`, `/monitoring`, `/modules`, `/settings` сохраняются; query `?project=`, `?run=`, `?tab=` не меняются. `/seo` и `/seo/*` не вводятся (404). Внутренние ссылки SEO используют `directions/seo/routes.ts`, а не ядро.
- **Lazy**: манифесты импортируются eagerly (только метаданные), страницы — через `React.lazy` в манифестах/`routes.ts`; сборка Vite сохраняет code splitting (группы из `frontend/vite.config.ts`). Первый экран не включает код Копирайта и Social.
- **Поведение при выключенных**: выключенное направление отсутствует в переключателе, меню, поиске и маршрутах; его базовый путь и подпути дают 404. Выключенный модуль — то же для его разделов. Если все направления выключены, после входа показывается 404 (или страница входа остаётся доступной); после успешного входа ядро ведёт на домашний раздел первого включённого направления, при отсутствии таковых — на `/`.

Обоснование: реестр убирает дублирование списков в четырёх файлах; ответ `/api/directions` применяет серверные флаги без пересборки frontend, а хранение последнего раздела и проекта в URL/localStorage сохраняет контекст пользователя.

### 6. MCP: регистрация из реестра

- Целевой `mcp-server/research_panel_mcp/directions/registry.py` получает backend-реестр (`build_registry(settings)` из `research_panel.directions.registry`) и карту регистраторов `REGISTRARS_BY_MODULE` (целевой `mcp-server/research_panel_mcp/directions/registrars.py`): ключ `"<direction>.<module>"` → кортеж функций `register(mcp, runtime)`. Существующие файлы `tools/projects.py`, `queries.py`, `competitors.py`, `discovery.py`, `research.py`, `runs.py`, `waiting.py`, `reports.py`, `recommendations.py`, `analysis.py`, `briefs.py`, `monitoring.py`, `regions.py`, `settings.py`, `modules.py`, `spend.py` подключаются как регистраторы SEO-модулей; новые направления кладут инструменты в `mcp-server/research_panel_mcp/directions/<slug>/<module>.py`.
- `tools/__init__.py` (`REGISTRARS`) заменяется вызовом MCP-реестра направлений; регистрируются только регистраторы включённых модулей, выключенные не импортируются. Порядок регистрации сохраняет текущий порядок инструментов в `test_tools.py`. Ядро MCP (не направленческое) — только `list_directions` (`tools/directions.py`, целевой) с тем же ответом, что `/api/directions`.
- **Префикс**: инструмент, регистрируемый модулем направления, MUST иметь имя `^<direction_slug>_[a-z0-9_]+$`. Исключение — замороженный перечень существующих SEO-инструментов из `EXPECTED_TOOLS` `mcp-server/tests/test_tools.py`: они сохраняют имена без `seo_` для совместимости клиентов; новые SEO-инструменты получают `seo_`. Реестр проверяет имена при регистрации: нарушение префикса вне замороженного перечня и дубль имени — ошибка старта и падение теста. Замороженный перечень хранится в `mcp-server/research_panel_mcp/directions/legacy.py` (целевой).
- **Тесты**: `mcp-server/tests/test_directions.py` (целевой) — `tools/call list_directions`, фильтрация выключенных модулей через `DIRECTIONS_*`, проверка отсутствия инструментов выключенного направления, префикс на тестовом регистраторе; обновление `EXPECTED_TOOLS` и `tools/call` существующих SEO-инструментов. `docs/mcp.md` получает раздел «Направления» и строку для каждого нового инструмента; `list_directions` описан с параметрами и ответом.
- **Правила инструментов направлений** (для всех новых инструментов, включая будущие Копирайт и Social): опасные и необратимые действия (удаление, отключение, публикация, массовая перегенерация) требуют `confirm=true`, без него — ошибка `confirmation_required` и никаких изменений; создание принимает `idempotency_key` (строка до 128 знаков) и повтор с тем же ключом и теми же аргументами возвращает первый результат без дубля; мутации пишут `audit_log` с `actor=Actor.MCP`, `triggered_by=mcp` и действием `<direction>.<module>.<action>` (например `social.posts.publish`); чтение не пишет аудит, если иное не задано отдельным требованием; ошибки — доменные коды в общем формате (`not_found`, `validation_failed`, `confirmation_required`, ...); секреты и ключи провайдеров в ответы и логи не попадают. В этом изменении перечисленные правила проверяются на существующих `delete_project`/`confirm`, тестовом регистраторе и контрактных тестах хелперов; бизнес-инструменты Копирайта и Social появятся в отдельных задачах.

Обоснование: регистрация из того же реестра не даёт расхождению состава модулей между REST и MCP; префикс предотвращает коллизии имён новых направлений, а замороженный перечень сохраняет совместимость существующих клиентов.

### 7. Целевая раскладка направлений

**SEO (`seo`, `base_path="/"`, order 10).** Модули и разделы без переименования:

| Модуль | Раздел: title, маршрут, иконка, order, placement | Backend-роутер |
|---|---|---|
| `workspace` | Workspace, `""` → `/`, `layout-dashboard`, 10, main | нет (ядро `/api/projects`, запросы) |
| `competitors` | Конкуренты, `competitors` → `/competitors`, `swords`, 20, main | `directions/seo/modules/competitors/router.py` |
| `research` | Ресерч, `research` → `/research`, `search`, 30, main | `directions/seo/modules/research/router.py` |
| `monitoring` | Мониторинг, `monitoring` → `/monitoring`, `activity`, 40, main | `directions/seo/modules/monitoring/router.py` |
| `providers` | Модули, `modules` → `/modules`, `blocks`, 50, main | нет (ядро `/api/modules`) |
| `settings` | Настройки, `settings` → `/settings`, `settings`, 90, footer | нет (ядро `/api/settings`, `/api/spend`) |

Страницы `frontend/src/pages/*` переносятся в `frontend/src/directions/seo/pages/*`; тесты страниц (`modules.test.tsx`, `research.test.tsx`, `settings.test.tsx`) — туда же или рядом с сохранением импортов. Общие `api/hooks/*` и `components/common/*` остаются в ядре. Поведение страниц и их запросы к API не меняются.

**Копирайт (`copyright`, `base_path="/copyright"`, order 20).** Модули-каркасы:

| Модуль | Раздел: title, route, иконка, order | Назначение |
|---|---|---|
| `cards` | Карточки, `cards`, `file-text`, 10 | Карточки услуг/товаров из кластеров, разрывов, возможностей, брифов и ключей |
| `generation` | Генерация, `generation`, `pen-line`, 20 | Подготовка текстов по данным research-panel |
| `templates` | Шаблоны, `templates`, `layout-template`, 30 | Шаблоны карточек |
| `export` | Экспорт, `export`, `download`, 40 | Выгрузка карточек |

`/copyright` редиректит на `/copyright/cards` с сохранением `?project=`. На первом этапе каждый раздел — страница с общим `EmptyState` (`components/common/empty-state.tsx`): заголовок раздела, текст о том, что модуль ещё не наполнен и данные появятся из выбранного проекта/прогона, без фиктивных данных и без вызовов API. Модули объявляются в `backend/research_panel/directions/copyright/manifest.py` с `router=None`, `mcp_registrar=None`; собственных таблиц и миграций в этом изменении нет. Когда модуль получит логику: пакет `modules/<slug>/` с `router.py`/`schemas.py`/`service.py`/`models.py`, таблицы `copyright_*`, независимые миграции, инструменты `copyright_*`; данные — только через `ResearchCoreContract` по `project_id`, `run_id`, `cluster_id`, `target_keyword`.

**Social (`social`, `base_path="/social"`, order 30).** Модули-каркасы:

| Модуль | Раздел: title, route, иконка, order | Назначение |
|---|---|---|
| `plan` | Контент-план, `plan`, `calendar-range`, 10 | План тем на основе ключей проекта |
| `posts` | Посты, `posts`, `message-square`, 20 | Тексты постов |
| `calendar` | Календарь, `calendar`, `calendar-days`, 30 | Расписание публикаций |
| `channels` | Каналы, `channels`, `share-2`, 40 | Каналы и публикации |

`/social` редиректит на `/social/plan` с сохранением `?project=`. Разделы — `EmptyState` без API и фиктивных данных. Backend-манифест с `router=None`, `mcp_registrar=None`; будущие таблицы — `social_*`, инструменты — `social_*`, данные (ключи, проекты, прогоны) — через контракт ядра. Публикация в соцсети в этом изменении не реализуется.

Обоснование: SEO переносится без переименований и без изменения поведения, а Копирайт и Social получают рабочий контракт и навигацию сразу, не требуя бизнес-логики в этой задаче.

### 8. Каркасы и пустые состояния

- Страницы Копирайта и Social не делают запросов к несуществующим API; они не показывают нулевые метрики и не имитируют данные. `EmptyState` получает `icon` из `icons.ts`, `title` раздела и `description` вида «Раздел появится после реализации модуля; данные будут браться из анализа выбранного прогона research-panel».
- Страницы находятся под `RequireAuth` и `AppShell`, получают `?project=` через общий контекст, поэтому переключение проекта и направления работает одинаково для всех направлений.
- Модули-каркасы включены по умолчанию; их можно выключить `DIRECTIONS_MODULES_DISABLED=copyright.export` или `DIRECTIONS_ENABLED=seo,copyright`: тогда раздел исчезает из меню, поиска и даёт 404.
- Манифесты Копирайта и Social — рабочий контракт: реестр видит модули и разделы, `/api/directions` их отдаёт, тесты проверяют состав и пустые состояния. Бизнес-API, таблицы, миграции и MCP-инструменты этих направлений в изменение не входят.

Обоснование: честные пустые состояния без фиктивных данных и несуществующих API позволяют принять реестр и оболочку, не блокируя задачу на реализации карточек и публикаций.

## Migration Plan

Этапы выполняются отдельными коммитами; после каждого SEO работает, существующие тесты зелёные. Полная последовательность — в `tasks.md`.

1. **Контракт и frontend-реестр без изменения поведения.** Ввести типы, `registry.ts`, `icons.ts`, манифест SEO, перенести страницы и SEO-расширения из оболочки; `app.tsx` строит маршруты из реестра, `Sidebar`/`Topbar`/`GlobalSearch` — из манифеста; `routeTo` обобщается. Включён только SEO-манифест, Копирайт и Social ещё не добавлены. Старые URL и все тесты SEO остаются. Точка отката — возврат `app.tsx` и оболочки из предыдущего коммита.
2. **Backend-реестр и манифест SEO.** Ввести `base.py`, `registry.py`, манифест SEO с существующими роутерами, `build_api_router(settings)` в `create_app`; сначала модули SEO могут ссылаться на текущие роутеры, затем `api/projects.py`, `api/research.py`, `api/runs.py`, `api/monitoring.py` делятся на ядро и SEO-роутеры модулей. Проверка — разница таблиц `(method, path)` OpenAPI SEO пуста.
3. **Флаги и `/api/directions`.** Добавить поля `Settings`, эффективные флаги, endpoint и `list_directions`; подключить `DirectionsProvider` к ответу API; проверить скрытие выключенного направления/модуля и 404.
4. **Каркасы Копирайта и Social.** Добавить манифесты и страницы-заглушки, редиректы базовых путей; переключатель показывает три направления; `DIRECTIONS_ENABLED`/`DIRECTIONS_MODULES_DISABLED` работают для всех.
5. **MCP-реестр.** Перевести `tools/__init__.py` на MCP-реестр, подключить существующие SEO-регистраторы к SEO-модулям, добавить `list_directions`, префиксную проверку и тесты; имена SEO-инструментов не меняются.
6. **Документация и проверки.** Обновить `README.md`, `ARCHITECTURE.md`, `STRUCTURE.md`, `MAP.md`, `docs/mcp.md`, `docs/modules.md`, `docs/roadmap.md`; создать `docs/directions.md`; пройти lint/typecheck/test/build, ruff/mypy/pytest, тесты MCP; ручная проверка переключения, проекта, флагов и старых URL.

## Risks / Trade-offs

- **Дублирование метаданных frontend/backend.** Оба реестра объявляют slug, названия, порядок и включённость: frontend — для маршрутов и меню, backend — для роутеров, MCP и `/api/directions`. Рассинхрон ловится `/api/directions` (эффективная включённость и фильтрация разделов) и контрактными тестами; titles/order при расхождении приоритет у frontend-манифеста для UI, что нужно сверять в тестах. Альтернатива — общий JSON-контракт — отклонена: добавляет сборочный шаг и связывает два рантайма.
- **Server-флаги требуют запроса `/api/directions`.** До ответа UI показывает скелетон оболочки; при ошибке API используется локальная включённость (деградация), а серверные роутеры всё равно закрыты. Это не влияет на SEO-страницы после загрузки.
- **Перенос SEO-кода.** Перемещение страниц и разделение роутеров может сломать импорты и тесты; снижается этапами, обновлением импортов в том же коммите и OpenAPI-диффом. Реэкспорты-шимы не оставляем, чтобы не было двух источников.
- **Выключение SEO-модуля.** Выключение `competitors`/`research`/`monitoring` скрывает UI и их роутеры; ядро чтения прогонов, анализа и брифов остаётся, поэтому Копирайт и Social не зависят от включённости SEO-модулей. Выключение всего SEO оставляет `/` недоступным (404), а вход ведёт на первое включённое направление.
- **Провайдеры и модули направлений.** Совпадение терминов «модуль» создаёт риск путаницы в коде и документации; снижается типами `DirectionModuleManifest`/`ModuleManifest` и правилом документации.
- **MCP-совместимость.** Переименование существующих инструментов сломало бы клиентов, поэтому префикс обязателен только для новых; замороженный перечень фиксируется тестом. Новые инструменты без правильного префикса не регистрируются.
- **404 для выключенных.** Это SPA-страница 404 с HTTP 200 для direct URL; API-роутеры выключенного модуля отсутствуют и дают 404 фреймворка, как любой неизвестный путь сегодня. Если требуется единый JSON-конверт для неизвестных API-путей, это отдельное изменение.
- **Производительность.** `import.meta.glob` eager подгружает только манифесты; страницы остаются lazy. Backend импортирует только включённые роутеры, выключенные не попадают в память.
- **Последний раздел в localStorage.** Данные локальны для браузера; на другом устройстве откроется домашний раздел. Это допустимо и совпадает с хранением проекта.

## Open Questions

- Нужны ли права на уровне направлений/разделов (разные роли) или достаточно текущей админ-авторизации? В этом изменении — только админ-токен, как сейчас.
- Нужны ли вложенные разделы и динамические сегменты (например, `/copyright/cards/:id`)? Текущий контракт — статические страницы-разделы; карточка записи, если понадобится, получит отдельный маршрут модуля вне меню (расширение контракта отдельной задачей).
- Нужно ли сохранять последний раздел направления на сервере (в настройках пользователя) вместо `localStorage`? Сейчас выбран `localStorage` по аналогии с `research-panel.project`.
- Какой формат API чтения карточек и постов нужен в следующих задачах: в этом изменении API-заглушки для них не заводятся, только манифесты и пустые состояния.
- Нужен ли отдельный `/seo/*`-алиас для SEO? Сейчас нет: SEO владеет корнем `/`, старые адреса сохранены.
