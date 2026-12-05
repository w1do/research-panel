# Design: данные собственного сайта и ROI (проект 11)

Статус: **план, не реализовано.** В коде на момент написания нет ни одной интеграции из этого документа. Проверено по коду: `ServiceName` (`backend/research_panel/models/enums.py`, строки 118–127) содержит `serpapi`, `keysso`, `semrush`, `llm`. Всё, что помечено «уточнить», не подтверждено официальной документацией и должно быть проверено до реализации.

## 1. Context / Goals / Non-Goals

### Context

Панель (#8) строит рекомендации на внешних данных: SerpAPI, Keys.so, SemRush (`backend/research_panel/providers/`), детерминированном анализе (`services/keyword_analysis.py`) и брифах (`services/brief.py`). Данных о собственном сайте — позициях, показах, кликах, индексации, поведении на страницах — в панели нет. Проект 11 добавляет эти данные и связывает их с кластерами, брифами и приоритетами.

Проверено по коду:
- Шифрование ключей: Fernet, ключ = SHA-256 от `SECRET_KEY` (`backend/research_panel/core/security.py`, класс `SecretCipher`); зашифрованные значения хранятся в `service_settings.api_key_encrypted` (`models/service_setting.py`) и в `app_settings.pages_proxy_url_encrypted`.
- Срок хранения: `app_settings.retention_days` (по умолчанию 365, CHECK `> 0`, `models/app_settings.py`); ежедневная задача `research_panel.purge_expired` → `services/maintenance.py::purge_expired(now)`.

Проверено по официальной документации (`web_fetch`):
- Яндекс Вебмастер: REST `https://api.webmaster.yandex.net/`, версия API 4.1, JSON по умолчанию, XML через `Accept: application/xml`, нужен OAuth и `user_id` (ресурс `user`) (`https://yandex.ru/dev/webmaster/doc/ru/`).
- Яндекс Метрика: API делится на «управления», «импорта данных», «отчётов» и «Logs»; нужен OAuth-токен (`https://yandex.ru/dev/metrika/ru/`).
- Google Search Console: `searchanalytics.query` (требует авторизации, сортировка по кликам, пагинация `startRow` с шагом 25 000); `urlInspection.index:inspect` (только статус индекса Google, не индексируемость); методы `sitemaps` (list/get/submit/delete) и `sites` (list/get/add/delete) (`https://developers.google.com/webmaster-tools/v1/api_reference_index?hl=ru`).

Числовые квоты и задержки Вебмастера и Метрики не подтверждены — «уточнить».

### Goals

**Goals**
- Импорт данных Вебмастера, Метрики и GSC по сайту проекта фоновыми задачами Celery.
- Сопоставление кластеров со страницами: «дорабатывать» или «новая страница», каннибализация.
- Оценка черновика против брифа и топ-10 (детерминированно).
- ROI-приоритизация и план публикаций по неделям.
- Коммерческие факторы, частотность Wordstat, разрыв по ссылкам, перелинковка, видимость в нейросетях.
- Измерение результата: бриф → опубликованный URL → динамика позиций и кликов.

**Non-Goals**
- Автоматическая публикация на сайт.
- Персональная аналитика посетителей: из Метрики берутся только агрегаты по страницам, без идентификаторов пользователей.
- Замена Keys.so/SemRush: они остаются источниками спроса, сложности и конкурентов.

## 2. Внешние API

| API | Базовый URL / точка входа | Авторизация и scope | Ключевые методы (для проекта) | Квоты | Задержка данных | Глубина истории |
|---|---|---|---|---|---|---|
| Яндекс Вебмастер v4.1 | `https://api.webmaster.yandex.net/` | OAuth; `user_id` через ресурс `user`; scope — уточнить | `user`, список сайтов (hosts), статистика индексирования, поисковые запросы и позиции, ошибки сайта | уточнить | уточнить | уточнить |
| Яндекс Метрика — отчёты | OAuth-токен; отчёты через API отчётов | OAuth; scope — уточнить | агрегаты по страницам входа: визиты, отказы, глубина, конверсии | уточнить | уточнить | уточнить |
| Яндекс Метрика — управление | API управления (счётчики, цели) | OAuth | список счётчиков и целей для привязки конверсий | уточнить | — | — |
| Google Search Console — Search Analytics | `POST https://searchconsole.googleapis.com/webmasters/v3/sites/{siteUrl}/searchAnalytics/query` (метод `searchanalytics.query`) | OAuth 2.0, scope `webmasters.readonly` — уточнить | запросы, страницы, позиции, показы, клики, CTR; пагинация `startRow` с шагом 25 000 | уточнить | 2–3 дня | уточнить |
| Google Search Console — URL Inspection | `POST https://searchconsole.googleapis.com/v1/urlInspection/index:inspect` | OAuth 2.0 | статус индекса Google для URL (не индексируемость) | уточнить | — | — |
| Google Search Console — Sitemaps | `sitemaps.list/get/submit/delete` | OAuth 2.0 | список и состояние sitemap сайта | уточнить | — | — |
| Wordstat | Официального API Яндекс Wordstat в проекте нет. Доступ — через Keys.so: `/wordstat/list`, `/wordstat/create-project`, `/wordstat/get-project-status`, `/wordstat/report` в `docs/reference/keysso-openapi.json` | API-ключ Keys.so (хранится в `service_settings`) | создание проекта частотности, статус, отчёт | по тарифу Keys.so — уточнить | уточнить | уточнить |
| SemRush Backlinks | Semrush API (бэклинки) | API-ключ Semrush | доноры ссылок для разрыва по ссылкам | units — уточнить | уточнить | уточнить |
| SerpAPI — AI Overview | SerpAPI, параметры поиска AI Overview | API-ключ SerpAPI | ответ AI Overview по запросу | уточнить | реальное время | — |
| LLM (OpenCode Go) | LLM-шлюз, `ServiceName.LLM` | API-ключ шлюза | генерация брифов и проверка видимости в нейросетях | по модели — уточнить | — | — |

Правило: любой факт без подтверждения в документации помечен «уточнить» и не используется в коде до проверки.

## 3. Модель данных

Все новые таблицы получают `id` (PK), `created_at`, `updated_at`. Внешние ключи: `project_id → projects`, `run_id → runs`, `cluster_id → clusters`, `brief_id → content_briefs`. Имена таблиц и колонок — план; финальные типы уточнить по миграциям при реализации.

**Общие сущности**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `site_sources` | `project_id`, `service` (enum: yandex_webmaster, yandex_metrika, gsc), `status` (ok, auth, rate_limit, error, idle), `last_synced_at`, `last_error` | int, varchar, varchar, timestamptz, text | (`project_id`, `service`) | (`project_id`, `status`) | `project_id → projects` |
| `site_sync_runs` | `source_id`, `started_at`, `finished_at`, `status`, `rows_written`, `error` | int, timestamptz, timestamptz, varchar, int, text | — | (`source_id`, `started_at`) | `source_id → site_sources` |

**Пункт 1. Интеграции и OAuth**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `service_settings` (расширение) | новые значения `service` (`yandex_webmaster`, `yandex_metrika`, `gsc`); `api_key_encrypted` хранит зашифрованный токен | enum (StrEnum), text | (`service`) | — | — |
| `oauth_tokens` | `project_id`, `service`, `access_token_encrypted`, `refresh_token_encrypted`, `expires_at`, `scope` | int, varchar, text, text, timestamptz, text | (`project_id`, `service`) | (`expires_at`) | `project_id → projects` |

Примечание: в текущем коде токены хранятся в `service_settings` (одна запись на сервис, глобально). Для GSC/Метрики/Вебмастера, которые привязаны к сайту проекта, предлагается отдельная таблица `oauth_tokens`. Решение — открытый вопрос (раздел 9).

**Пункт 2. Страницы сайта и кластеры**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `site_pages` | `project_id`, `url`, `source` (sitemap, crawl), `http_status`, `title`, `h1`, `last_seen_at` | int, text, varchar, smallint, text, text, timestamptz | (`project_id`, `url`) | (`project_id`, `source`) | `project_id → projects` |
| `page_cluster_links` | `page_id`, `cluster_id`, `decision` (improve, new_page), `score`, `computed_at` | int, int, varchar, numeric(5,2), timestamptz | (`page_id`, `cluster_id`) | (`cluster_id`, `decision`) | `page_id → site_pages`, `cluster_id → clusters` |
| `cannibalization_flags` | `project_id`, `keyword`, `urls` (jsonb), `top_pos`, `computed_at` | int, text, jsonb, smallint, timestamptz | (`project_id`, `keyword`) | (`project_id`) | `project_id → projects` |

**Пункт 3. Данные по запросам и страницам (Вебмастер, GSC)**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `site_queries` | `source_id`, `project_id`, `query`, `page_url`, `date`, `impressions`, `clicks`, `ctr`, `position` | int, int, text, text, date, int, int, numeric(6,4), numeric(6,2) | (`source_id`, `query`, `page_url`, `date`) | (`project_id`, `query`), (`page_url`, `date`) | `source_id → site_sources`, `project_id → projects` |
| `site_indexing` | `source_id`, `url`, `date`, `status`, `error_code`, `checked_at` | int, text, date, varchar, varchar, timestamptz | (`source_id`, `url`, `date`) | (`source_id`, `status`) | `source_id → site_sources` |

**Пункт 4. Метрика: поведение на страницах**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `site_page_metrics` | `project_id`, `url`, `date`, `visits`, `bounce_rate`, `depth`, `conversions` | int, text, date, int, numeric(5,4), numeric(5,2), int | (`project_id`, `url`, `date`) | (`project_id`, `date`) | `project_id → projects` |

Персональные данные не хранятся: только агрегаты по страницам и дням.

**Пункт 5. ROI-приоритизация**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `ctr_curves` | `project_id` (nullable — глобальная кривая), `position`, `ctr`, `is_estimate` (bool, всегда true по умолчанию) | int, int, smallint, numeric(5,4), bool | (`project_id`, `position`) | — | `project_id → projects` |
| `roi_scores` | `cluster_id`, `demand`, `ctr_at_pos`, `value`, `difficulty`, `priority`, `week`, `computed_at` | int, int, int, numeric, numeric, numeric(5,2), numeric, date, timestamptz | (`cluster_id`, `computed_at`) | (`priority`) | `cluster_id → clusters` |

**Пункт 6. Оценка черновика**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `draft_evaluations` | `draft_id`, `brief_id`, `score` (0–100), `coverage` (jsonb), `missing` (jsonb), `evaluated_at` | int, int, smallint, jsonb, jsonb, timestamptz | (`draft_id`, `evaluated_at`) | (`brief_id`) | `brief_id → content_briefs` |

Поле `draft_id` ссылается на черновик, который хранится в существующей модели брифов (уточнить: отдельная таблица черновиков или поле в `content_briefs`).

**Пункт 7. Измерение результата брифа**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `brief_publications` | `brief_id`, `url`, `published_at`, `window_start`, `window_end` | int, int, text, date, date, date | (`brief_id`, `url`) | (`brief_id`) | `brief_id → content_briefs` |

**Пункт 8. Коммерческие факторы и частотность Wordstat**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `commercial_factors` | `project_id`, `competitor_url`, `factor` (enum: price, cta, form, guarantee, reviews, delivery, фактор — уточнить), `present` (bool), `checked_at` | int, text, varchar, bool, timestamptz | (`project_id`, `competitor_url`, `factor`) | (`project_id`) | `project_id → projects` |
| `wordstat_frequencies` | `project_id`, `query`, `frequency`, `source` (keysso), `fetched_at` | int, text, int, varchar, timestamptz | (`project_id`, `query`, `source`) | (`project_id`) | `project_id → projects` |

**Пункт 9. Разрыв по ссылкам**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `link_gap_donors` | `project_id`, `donor_domain`, `competitor_domain`, `has_own_link` (bool), `dr` (уточнить), `fetched_at` | int, text, text, bool, int, timestamptz | (`project_id`, `donor_domain`) | (`project_id`, `has_own_link`) | `project_id → projects` |

**Пункт 10. Перелинковка и видимость в нейросетях**

| Таблица | Поля | Типы | Уникальный ключ | Индексы | FK |
|---|---|---|---|---|---|
| `internal_link_suggestions` | `project_id`, `donor_page_id`, `acceptor_page_id`, `anchor`, `status` (suggested, applied), `created_at` | int, int, int, text, varchar, timestamptz | (`donor_page_id`, `acceptor_page_id`) | (`project_id`, `status`) | `donor_page_id → site_pages`, `acceptor_page_id → site_pages` |
| `ai_visibility_checks` | `project_id`, `cluster_id`, `engine` (alisa, ai_overview, chatgpt), `prompt`, `mentioned` (bool), `cited_urls` (jsonb), `run_id`, `checked_at` | int, int, varchar, text, bool, jsonb, int, timestamptz | — | (`cluster_id`, `engine`) | `cluster_id → clusters`, `run_id → runs` |

## 4. REST API

Формат ошибок — общий для панели: `{"error": {"code": "<код>", "message": "<текст>", "details": {...}}}`.

| Метод | Путь | Назначение | Ответ | Коды ошибок |
|---|---|---|---|---|
| GET | `/api/projects/{project_id}/site-sources` | Статус подключённых источников | `200`: список `site_sources` | `404 project_not_found` |
| GET | `/api/site-sources/{service}/oauth/start` | Начало OAuth (redirect на провайдера) | `302` на страницу авторизации | `400 unknown_service`, `409 already_connected` |
| GET | `/api/site-sources/{service}/oauth/callback?code=…&state=…` | Приём кода, обмен на токен, шифрование | `302` на «Настройки» | `400 invalid_state`, `502 oauth_exchange_failed` |
| POST | `/api/projects/{project_id}/site-sources/{service}/sync` | Ручной запуск синхронизации (ставит Celery-задачу) | `202`: `{run_id}` | `404`, `409 sync_in_progress`, `422 not_connected` |
| GET | `/api/projects/{project_id}/site-sources/{service}/status` | Статус и последний запуск | `200`: `site_sources` + `site_sync_runs` | `404` |
| GET | `/api/projects/{project_id}/pages` | Страницы сайта и решения по кластерам | `200`: список `site_pages` + `page_cluster_links` | `404` |
| POST | `/api/projects/{project_id}/pages/crawl` | Краулинг страниц вне sitemap | `202`: `{run_id}` | `404`, `409 crawl_in_progress` |
| GET | `/api/projects/{project_id}/clusters/{cluster_id}/decision` | Решение «дорабатывать / новая страница» | `200`: решение, страница, позиция | `404` |
| GET | `/api/projects/{project_id}/cannibalization` | Флаги каннибализации | `200`: список `cannibalization_flags` | `404` |
| POST | `/api/briefs/{brief_id}/drafts/evaluate` | Оценка черновика (балл, покрытие, недостающее) | `200`: `draft_evaluations` | `404 brief_not_found`, `422 draft_empty` |
| GET | `/api/projects/{project_id}/roi` | Приоритеты и план по неделям | `200`: список `roi_scores` | `404` |
| GET | `/api/projects/{project_id}/quick-wins` | Быстрые победы, позиции 8–20 | `200`: список запросов | `404` |
| GET | `/api/projects/{project_id}/ctr-curve` | Кривая CTR (оценка) | `200`: `ctr_curves` | `404` |
| PUT | `/api/projects/{project_id}/ctr-curve` | Изменение кривой CTR | `200` | `404`, `422 invalid_curve` |
| POST | `/api/briefs/{brief_id}/publications` | Привязка опубликованного URL | `201`: `brief_publications` | `404`, `409 url_already_linked`, `422 invalid_url` |
| GET | `/api/briefs/{brief_id}/dynamics` | Динамика позиций и кликов после публикации | `200`: серии по дням | `404`, `422 window_not_ready` |
| GET | `/api/projects/{project_id}/commercial-factors` | Чек-лист коммерческих факторов | `200`: `commercial_factors` | `404` |
| POST | `/api/projects/{project_id}/commercial-factors/check` | Запуск проверки конкурентов | `202`: `{run_id}` | `404`, `422 no_competitors` |
| GET | `/api/projects/{project_id}/wordstat` | Частотность по запросам | `200`: `wordstat_frequencies` | `404` |
| POST | `/api/projects/{project_id}/wordstat/sync` | Частотность через Keys.so | `202`: `{run_id}` | `404`, `422 keysso_not_configured` |
| GET | `/api/projects/{project_id}/link-gap` | Доноры конкурентов без ссылки сайта | `200`: `link_gap_donors` | `404` |
| GET | `/api/projects/{project_id}/internal-links` | Предложения перелинковки | `200`: `internal_link_suggestions` | `404` |
| POST | `/api/projects/{project_id}/ai-visibility/check` | Проверка видимости в нейросетях | `202`: `{run_id}` | `404`, `422 no_clusters` |
| GET | `/api/projects/{project_id}/ai-visibility` | Агрегат по кластерам | `200`: `ai_visibility_checks` сгруппированные | `404` |

Ошибки внешних сервисов общие для всех эндпоинтов синхронизации: `401 token_expired` (статус `auth`), `429 quota_exceeded` (статус `rate_limit`), `403 no_site_rights` (у OAuth-пользователя нет прав на сайт).

## 5. MCP-инструменты

Сейчас в MCP-сервере 41 инструмент (`mcp-server/research_panel_mcp/tools/`, регистрация через `@mcp.tool()`). Ниже — новые инструменты проекта 11; существующие не меняются.

| Инструмент | Параметры | Ответ |
|---|---|---|
| `connect_site_source` | `project_id`, `service` | `{auth_url}` |
| `sync_site_source` | `project_id`, `service` | `{run_id}` |
| `get_site_source_status` | `project_id`, `service` | `site_sources` + последний `site_sync_runs` |
| `list_site_pages` | `project_id` | страницы и решения по кластерам |
| `get_cluster_decision` | `project_id`, `cluster_id` | решение, страница, позиция |
| `list_cannibalization` | `project_id` | флаги с URL |
| `evaluate_draft` | `brief_id`, `draft_text` | балл 0–100, покрытие, недостающее |
| `get_roi_plan` | `project_id` | приоритеты по неделям |
| `get_quick_wins` | `project_id` | запросы на позициях 8–20 |
| `link_publication` | `brief_id`, `url` | `brief_publications` |
| `get_brief_dynamics` | `brief_id` | серии позиций и кликов |
| `get_commercial_factors` | `project_id` | чек-лист по конкурентам |
| `get_wordstat_frequency` | `project_id`, `queries` | частотность (Keys.so) |
| `get_link_gap` | `project_id` | доноры без ссылки сайта |
| `get_internal_links` | `project_id` | предложения перелинковки |
| `check_ai_visibility` | `project_id`, `cluster_id` | `{run_id}` |

Для всех инструментов, которые ставят фоновые задачи, MCP возвращает `run_id` и не ждёт результата; ожидание — через существующий `wait_run`. Документирование в `docs/mcp.md` — только после реализации.

## 6. UI

Страницы и вкладки (план; проектируются по образцу интерфейса #8):

- **Настройки → Источники данных:** карточки Яндекс.Вебмастер, Яндекс.Метрика, Google Search Console. Кнопка «Подключить» запускает OAuth (`oauth/start`); статус `ok` / `auth` / `rate_limit` / `error`; кнопка «Синхронизировать». Токены в интерфейсе не показываются.
- **Проект → Страницы:** таблица страниц, решение по кластеру, флаг каннибализации.
- **Проект → Приоритеты:** вкладки «ROI-план» (по неделям), «Быстрые победы», «Кривая CTR» (с пометкой «оценка»).
- **Бриф → Черновик:** поле ввода, кнопка «Оценить», балл и список недостающего.
- **Бриф → Публикация:** поле URL, вкладка «Динамика» с графиком позиций и кликов.
- **Проект → Конкуренты:** вкладки «Коммерческие факторы», «Частотность Wordstat», «Разрыв по ссылкам».
- **Проект → Перелинковка** и **Проект → Нейросети** (видимость по кластерам).

## 7. Алгоритмы

**6.1 ROI-приоритизация**
- Формула: `priority = demand × ctr_at_pos × value / difficulty`.
- `demand` — частотность в месяц (Keys.so/Wordstat/SemRush), число.
- `ctr_at_pos` — значение из `ctr_curves` для позиции (доля, 0–1), берётся из таблицы оценочной кривой.
- `value` — коммерческий интент из `keyword_analysis` от 0 до 1; при наличии данных Метрики — нормализованная конверсия страницы (доля конверсий от визитов, пересчитанная в 0–1); иначе — CPC (нормализованный по максимуму кластера).
- `difficulty` — Kd из SemRush или Keys.so, нормализованная в диапазон 1–100 (делитель: `max(difficulty, 1)`).
- Единица приоритета: «потенциальные клики в месяц на единицу сложности», безразмерная величина, сравнимая только внутри проекта.

**6.2 Кривая CTR (оценка)**
- Позиции 1–20 — значения задаются в `ctr_curves`, по умолчанию: 1 — 0.28, 2 — 0.15, 3 — 0.10, 4 — 0.07, 5 — 0.05, 6–10 — 0.03→0.02, 11–20 — 0.01→0.005.
- Все значения помечаются `is_estimate = true`; в UI и MCP выводятся как «оценка», калибровка по данным GSC — отдельная задача (открытый вопрос).

**6.3 Быстрые победы**
- Запросы с позицией от 8 до 20 по `site_queries` (GSC и Вебмастер), с показами ≥ порога (настройка, по умолчанию 100 в месяц — уточнить). Сортировка по `impressions × (21 − position)`.

**6.4 Сопоставление кластеров и решение**
- Для каждого кластера: набор страниц, у которых в `site_queries` есть хотя бы 1 ключ кластера.
- Если есть страница с лучшей позицией ≤ 20 по ключам кластера — решение `improve` с этой страницей; иначе `new_page`.

**6.5 Каннибализация**
- Флаг, если ≥ 2 разных URL сайта имеют позицию ≤ 30 по одному `query` за последние 28 дней. В `urls` пишется список URL с позициями.

**6.6 Оценка черновика (0–100)**
- Сравнение с брифом и топ-10 по признакам: покрытие `target`/`secondary` ключей (25), сущности (20), структура H2/H3 (20), объём в словах относительно медианы топ-10 (15), FAQ (10), дубли и нулевой вес (10 — штраф за переспам).
- Балл — взвешенная сумма нормализованных признаков; весы — настройка, по умолчанию как выше — оценка.
- LLM не используется.

**6.7 Коммерческие факторы**
- Чек-лист: цена, CTA, форма заявки, гарантия, отзывы, доставка/сроки.
- Извлечение: поиск признаков в HTML страниц услуг конкурентов из топ-10 по DOM-селекторам и ключевым словам; результат — `present` true/false.

**6.8 Разрыв по ссылкам**
- Доноры: домены, ссылающиеся на ≥ 2 конкурентов из топ-10 по кластеру, и не ссылающиеся на сайт проекта. Источник — SemRush Backlinks (уточнить лимиты units).

**6.9 Перелинковка**
- Донор — страница с высоким весом по кластеру (позиция ≤ 10 или `clicks` выше медианы). Акцептор — страница того же кластера с решением `improve` или `new_page`.
- Анкор — ключевой запрос акцептора; если совпадения нет — предложение без анкора. Ограничение: не более одного предложения на пару страниц.

**6.10 Видимость в нейросетях**
- Промпты: по запросам кластера (до 5 на кластер). Движки: Алиса, AI Overviews (SerpAPI), ChatGPT (через LLM-шлюз, уточнить доступ).
- Метрика: доля проверок, где упомянут бренд или URL сайта.
- **Оговорка:** ответы нейросетей недетерминированы; один запуск не является надёжным результатом. Значения показываются с датой и числом повторов; нужна серия запусков (уточнить число).

**6.11 Цикл «бриф → URL → динамика»**
- Пользователь привязывает URL к брифу (`brief_publications`). Окно: от `published_at + 3 дня` (задержка GSC 2–3 дня) до `+28 дней`. Динамика — серии позиций и кликов по ключам брифа из `site_queries` за окно.

## 8. Риски

| Риск | Последствие | Митигация |
|---|---|---|
| Задержка данных (GSC 2–3 дня, Вебмастер и Метрика — уточнить) | Динамика появляется поздно | Окно привязано к задержке; статус «данные неполные» |
| Квоты и лимиты API (Вебмастер, Метрика, GSC, SemRush units) не подтверждены | Синхронизация остановлена | Инкрементальные запросы, кэш, задержки; статус `rate_limit`; лимиты — уточнить до реализации |
| OAuth: токены истекают, verification приложения Google | Синхронизация GSC остановлена | Обработка `401 token_expired` → статус `auth`; refresh-токен; проверка приложения Google — уточнить |
| Отзыв доступа пользователем | Потеря данных в новом запросе | Статус `auth`, без удаления уже импортированных данных |
| Персональные данные (152-ФЗ) | Юридический риск | В Метрике — только агрегаты по страницам и дням; идентификаторов нет |
| Точность CTR-кривой | Неверный приоритет | Метка «оценка»; калибровка по GSC |
| Недетерминированность нейросетей | Ложные выводы о видимости | Серия запусков, дата и число повторов в UI |
| Объём таблиц (`site_queries`, `site_page_metrics`) | Замедление | `retention_days`; при росте — партиционирование (порог — уточнить, см. `openspec/changes/seo-panel-resercha-workspace-konkurenty-poisk-monitoring-mcp-8/design.md`) |
| Стоимость units (SemRush, Keys.so) | Перерасход | Лимит на запуск; включение по настройке |

## 9. Открытые вопросы

1. Где хранить OAuth-токены: в `service_settings` (глобально) или в новой таблице `oauth_tokens` (по проекту)? Рекомендация — `oauth_tokens` по проекту.
2. Точные лимиты и квоты: Вебмастер, Метрика, GSC (quota per minute/day), SemRush units.
3. Scope OAuth для каждого сервиса и требования верификации приложения Google.
4. Официальный доступ к Wordstat: есть ли прямой API Яндекса, или только через Keys.so.
5. Структура ответа Метрики API отчётов по страницам (метрики, dimension для URL входа).
6. Калибровка CTR-кривой: по каким данным и с какой периодичностью.
7. Хранение черновиков: отдельная таблица или поле брифа.
8. Количество повторов для проверки видимости в нейросетях.
9. Доступ к ChatGPT для проверки видимости (через LLM-шлюз или отдельный ключ).
10. Порог партиционирования таблиц (см. проект #8).
