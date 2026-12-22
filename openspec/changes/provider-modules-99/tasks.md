# Tasks: управляемые модули, автопоиск SemRush и редизайн дашборда (#99)

Статус: **в работе.** Этапы 1–3, документация и основная часть фронтенда выполнены; обновление панели автопоиска на `/competitors` и проверки этапа 6 — в работе.

## 1. Реестр модулей и capability-роутинг

- [x] 1.1 Пакет `backend/research_panel/modules/`: `ModuleManifest`, `SettingField`, `SettingType`, `Capability`, встроенные манифесты (`manifest.py`) и `ModuleService` (`service.py`); приоритет `priority` задаёт порядок фолбэка.
- [x] 1.2 Manifest-поля четырёх модулей (`serpapi`, `keysso`, `semrush`, `llm`): capabilities (`serp`, `demand`, `related`, `questions`, `keywords`, `competitors`, `llm`), схема настроек (`secret`/`url`/`text`/`select`/`number`/`boolean`, дефолты, `required`, `write_only`); дефолты `DEFAULT_BASE_URLS` и модели LLM перенесены из `services/service_config.py` в manifest.
- [x] 1.3 Миграция `0009_provider_modules`: `competitor_discoveries.mode` (`combined`); `service_settings` не меняется; проверка, что существующие строки, ключи, `enabled` и `extra` читаются без изменений.
- [x] 1.4 `ModuleService` и `ServiceConfigService` на manifest: действующие значения, дефолты, состояния `ok`/`paused`/`unconfigured`/`error`, `enabled`/`configured`, маски секретов, cooldown; сигнатуры старых сервисов сохранены.
- [x] 1.5 Capability-маршруты: `serp`, `demand`, `related`, `questions`, `keywords`, `competitors`, `llm`; порядок по `priority` и `id` (`manifests_for_capability`); стратегии `single` и `combine`; маршрут фильтрует модули по `enabled`/`configured`; тест соответствия capabilities manifest и маршрутов.
- [x] 1.6 `ConfiguredProviderFactory` создаёт адаптеры только активных модулей; `ProviderSet` получает `active_modules` и `routes`; `research.py` (`_stage_demand`, `_stage_serp`, `_stage_competitors`, `_recommend`) работает через маршруты; `recommendation.py` и `brief.py` получают LLM через capability `llm`.
- [x] 1.7 Выключенный модуль не участвует: ни адаптера, ни стадии, ни ожидания таймаута, ни чтения/записи cooldown; статус `disabled` с `duration_ms = null`; `ensure_sources_configured` проверяет активные модули; `_run_status` и `degradation.py` учитывают `disabled` без ошибки.
- [x] 1.8 Старые `/api/settings/services*` и MCP-инструменты настроек сервисов делегируют в `ModuleService` и сохраняют контракт.
- [x] 1.9 Тесты: дефолты, статусы, маршруты и фолбэк, отсутствие capability, выключенный SemRush в прогоне (статус не хуже, без запросов, без cooldown), выключенный модуль не запускает прогон, совместимость старых настроек, миграция.

## 2. API и MCP `modules_*`

- [x] 2.1 `schemas/modules.py` и `api/modules.py`: `GET /api/modules` (`items`), `GET /api/modules/{id}`, `PATCH /api/modules/{id}` (`enabled`, `settings`, `null` сбрасывает значение), `POST /api/modules/{id}/test`; маскирование секретов, `404 not_found`, `422 validation_failed`.
- [x] 2.2 Аудит `settings.service.update` и `settings.service.test` с `actor` и `triggered_by`; проверка соединения по сохранённым настройкам, в том числе для выключенного модуля.
- [x] 2.3 MCP `mcp-server/research_panel_mcp/tools/modules.py`: `list_modules`, `get_module`, `update_module`, `test_module`; регистрация, описания, `actor=mcp`, `triggered_by=mcp`; ошибки домена в общем формате.
- [x] 2.4 Тесты API и MCP: список (`items`), обновление, сброс секрета через `null`, неизвестный ключ, проверка выключенного модуля, секрет не возвращается, аудит.
- [x] 2.5 Проверка совместимости: старые эндпоинты и MCP-инструменты настроек возвращают те же поля после изменений.

## 3. Автопоиск SemRush и авто-ключи

- [x] 3.1 SemRush-адаптер: `phrase_organic` (тип `phrase_organic`, колонки `Po`, `Ur`, `Dn`), ставка расхода в `DEFAULT_PROVIDER_SPEND_RATES`, кэш 6 часов; тест разбора CSV и ошибок.
- [x] 3.2 Автопоиск: режимы `combined` и `semrush`; сигнал `semrush_query` (capability `competitors`) по главному или переданному ВЧ-запросу (до `competitor_serp_keywords` ключей в combined), исключения, до 50 доменов, существующий `score_candidate` с перераспределением весов, `signals` и `reason`.
- [x] 3.3 Автодобавление: порог `competitor_autoadd_threshold`, в `combined` — `competitor_min_sources`, в `semrush` — попадание в топ-10 и порог; лимит `MAX_COMPETITORS` (30), `source=auto`, защита `manual`, остальные — `pending`; `mode=semrush` при выключенном SemRush — `422 module_not_available`.
- [x] 3.4 Авто-ключи: стадия после конкурентов при `include_keywords=true`; `domain_organic` по маршруту `keywords` для валидных конкурентов (до 30), сортировка по суммарной частотности, нормализация, case-insensitive дедуп, `remaining = 200 − существующие`, запись через `QueryService.add_queries`, защита уникальным индексом и блокировкой проекта; `skipped` при лимите 200; ошибка стадии → `partial`.
- [x] 3.5 Статистика запуска: `mode`, `stats.keywords`, `source_statuses.semrush_query` и `keywords`; счётчики дублей и пропусков; обновление `CompetitorDiscoveryRead`.
- [x] 3.6 API `POST /api/projects/{id}/competitors/discover` принимает `mode`, `query`, `include_keywords`; MCP `discover_competitors` получает те же параметры; `409` и idempotency сохранены.
- [x] 3.7 Тесты: сигнал по запросу, скоринг и причина, порог и лимит 30, повторный автопоиск без дублей, отклонённые не предлагаются, ручные не меняются, `semrush` off → частичный результат, авто-ключи, дедуп без учёта регистра, лимит 200 не превышается, стадия пропущена при 200, ошибка SemRush по ключам → `partial`, расход и кэш.

## 4. Фронтенд

- [x] 4.1 Токены в `frontend/src/index.css` и `tailwind.config.ts`: поверхности `#080808`/`#111113`/`#18191B`, рамка `#242426`, контролы `#161618` и `#2A2A2C`, подписи `#7D7D7E`/`#9A9A9B`, акценты `#68A0F8`/`#48C880`/`#FF812E`/`#F0C020`/`#B898F8`, ошибки `#FF4040`, Inter, радиус 16.
- [x] 4.2 Базовые компоненты: карточка без теней, кнопки/контролы пилюлями и кругами, выбранное — белая заливка, поля форм, переключатель, таблицы, состояния загрузки/пусто/ошибка, тосты.
- [x] 4.3 Layout: рейл 57 px только с иконками lucide, белая плитка активного пункта, `aria-current`, подписи для скринридера; компактная шапка; нижняя иконко-панель меньше 768 px; `sidebar.tsx` заменён; skip-link.
- [x] 4.4 Раздел «Модули» (`/modules`): список модулей, статусы, переключатель, форма из manifest (react-hook-form + zod), секретные поля, «Сохранить», «Проверить»; у выключенного модуля полей нет; `/settings?tab=` перенаправляется на `/modules?module=`.
- [x] 4.5 Страница «Конкуренты»: кнопка «Найти конкурентов и ключи», выбор режима (`combined`/`semrush`), поле ВЧ-запроса, статусы сигналов, счётчики найденных/добавленных/предложенных и ключей (добавлено, дублей, пропущено по лимиту), ошибки `409`/`422`.
- [x] 4.6 Пересборка страниц: Overview с данными только из существующих эндпоинтов, «Конкуренты», «Поиск», «Мониторинг», «Настройки», «Вход», 404; графики recharts на акцентах с подписями.
- [ ] 4.7 Адаптив 360/768/1024/1440 и доступность WCAG 2.2 AA: контраст, focus-visible, клавиатура, 44×44 цели, `prefers-reduced-motion`; проверка на реальных данных.
- [x] 4.8 Тесты vitest: форма модулей из manifest, выключенный модуль без настроек, активный пункт рейла и `aria-current`, отображение статистики автопоиска и ключей, ошибка `module_not_available`.

## 5. Документация

- [x] 5.1 Корневые `ARCHITECTURE.md` (сервисы, потоки данных, модули и маршруты), `STRUCTURE.md` (дерево каталогов), `MAP.md` (точки входа и ссылки на каждый файл `docs/`).
- [x] 5.2 `docs/modules.md`: реестр и manifest, список модулей и их настройки, capability-маршруты и фолбэк, выключенные модули, API и MCP, порядок добавления модуля.
- [x] 5.3 Обновления `docs/providers.md` (маршруты, SemRush `phrase_organic`, cooldown, деградация), `docs/mcp.md` (`modules_*`, параметры `discover_competitors`), `docs/operations.md` (миграция, аудит `settings.service.update` и `settings.service.test`, настройки модулей), `docs/roadmap.md` (#99), `README.md` (ссылки на корневые документы).
- [x] 5.4 Сверка документов с реализацией после кода: только текущее поведение, без плановых описаний.

## 6. Проверки и приёмка

- [ ] 6.1 Backend: `ruff check`, `mypy` (strict), `pytest` — модули, маршруты, автопоиск, авто-ключи, миграция, старые API, аудит.
- [ ] 6.2 MCP: `tools/call` для `list_modules`, `get_module`, `update_module`, `test_module`, `discover_competitors` на тестовом проекте; проверить `actor=mcp` в аудите.
- [ ] 6.3 Frontend: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build`; ручная проверка 360/768/1024/1440, клавиатуры, focus-visible, контраста, отсутствия теней/градиентов/эмодзи.
- [ ] 6.4 Миграция: `alembic upgrade head` и downgrade на копии БД; существующие проекты и настройки сервисов читаются, старые прогоны и автопоиск работают.
- [ ] 6.5 Приёмка: SemRush отключён → прогон идёт и даёт статус не хуже; выключенный модуль не тормозит прогон; повторный автопоиск не создаёт дублей; лимит 200 ключей не превышается; вкладка «Модули» показывает настройки только включённого модуля.
