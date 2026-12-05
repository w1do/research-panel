# Proposal

## Why

Конкуренты в проекте добавляются вручную: пользователь должен сам найти домены, проверить выдачу и ввести ссылки. Для проекта с 10–30 конкурентами (минимум для полного анализа) это долго, и список часто неполный. Панель уже знает выдачу по ключам проекта (снимок прогона, SerpAPI) и сигналы Keys.so и SemRush по домену сайта. Этих данных достаточно, чтобы предлагать конкурентов автоматически.

## What Changes

- Автоматический поиск конкурентов по сайту проекта (`site_url`) и ключевым запросам. Запуск — кнопкой «Найти конкурентов» на странице «Конкуренты», через API и MCP-инструмент `discover_competitors`. Поиск выполняется фоновой задачей Celery.
- Три сигнала:
  1. Пересечение выдачи по топ-20 ключам проекта (по объёму). Сначала берётся последний снимок прогона; недостающие данные запрашиваются у SerpAPI с кэшем 6 часов.
  2. Keys.so `GET /report/simple/organic/concurents`: поля `theme`, `cnt`, `perc`, `vis`, `pagesinindex`. Для небольшого сайта `perc` близок к 0, поэтому основным полем становится `theme`.
  3. SemRush `domain_organic_organic`: колонки `Dn`, `Cr`, `Np`, `Or`, `Ot`. Ответ `ERROR 50` означает пустой результат.
- Скоринг: `0.45*serp_freq + 0.25*min(theme/50,1) + 0.15*min(Np/20,1) + 0.15*position_norm`. Веса отсутствующих источников перераспределяются пропорционально. Для каждого кандидата формируется причина на русском языке.
- Режим «предложить → принять»:
  - автоматически добавляются кандидаты с баллом ≥ `competitor_autoadd_threshold` (0.5) и не менее чем двумя источниками;
  - остальные становятся предложениями с действиями «принять» и «отклонить»;
  - отклонённые кандидаты повторно не предлагаются.
- Лимит: 30 валидных конкурентов на проект (`MAX_COMPETITORS`). Конкуренты с `source=manual` никогда не удаляются и не перезаписываются поиском.
- Исключения:
  - настраиваемый список в «Настройках»: соцсети, видео, энциклопедии, маркетплейсы, доски объявлений, каталоги и сайты отзывов, карты, поисковики, крупные медиа и UGC-площадки;
  - переопределение на уровне проекта: `extra_features.competitor_exclude_domains`;
  - собственный домен проекта и его поддомены;
  - эвристика «портал» по `pagesinindex` и `vis`.
- Хранение:
  - у конкурента добавляются поля `source` (`manual`/`serp`/`auto`), `score`, `discovered_at`, `best_url`;
  - таблица запусков поиска: статус, `source_statuses`, `stats`;
  - таблица кандидатов: статус `pending`/`accepted`/`rejected`/`auto_added`.
- API:
  - `POST /api/projects/{id}/competitors/discover` → 202, либо 409, если поиск уже идёт;
  - `GET /api/projects/{id}/competitors/discoveries/latest`;
  - `GET /api/projects/{id}/competitors/discoveries/{id}`;
  - `POST /api/projects/{id}/competitors/candidates/accept` с телом `{candidate_ids}`;
  - `POST /api/projects/{id}/competitors/candidates/reject` с телом `{candidate_ids}`;
  - список конкурентов получает новые поля.
- Аудит: `competitor.discover`, `competitor.accept`, `competitor.reject`.

## Cost per discovery

Keys.so — 1–2 запроса, SemRush — 1, SerpAPI — 0–20 (зависит от кэша и снимка). Все ответы кэшируются.

## Out of Scope

- Ответы нейросетей (`ai-concurents` Keys.so).
- Еженедельный автоматический запуск.
- Автоматический запуск при сохранении `site_url`.

## Risks

- На небольших сайтах медиа-ресурсы выигрывают по `cnt`. Это снижают исключения и требование двух источников.
- SemRush не содержит данных по небольшим доменам; для них работают два других сигнала.

## Status

**Статус: реализовано.** Миграция `0006_competitor_discovery`, сервис `services/competitor_discovery_service.py`, Celery-задача `research_panel.discover_competitors`, эндпоинты `/competitors/discover`, `/competitors/discoveries/*`, `/competitors/candidates/accept|reject`, четыре MCP-инструмента (`tools/discovery.py`) и тесты `test_competitor_discovery*.py`. UI: `frontend/src/components/competitors/competitor-discovery.tsx` (на странице «Конкуренты», кнопка «Найти конкурентов», статусы источников, кандидаты с оценкой и причиной, принятие и отклонение, список авто-добавленных) и `frontend/src/components/settings/competitor-discovery-settings.tsx` (в «Настройках»: исключаемые домены и порог авто-добавления). Поиск также доступен через API и MCP.

## Capabilities

### New Capabilities

- `competitor-discovery`: автоматический поиск конкурентов по сайту и ключам, скоринг, исключения, режим «предложить → принять».
