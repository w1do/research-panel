# Анализ ключевых запросов

Анализ строится по снимку прогона (`GET /api/runs/{id}/analysis`, MCP `get_run_analysis`) и не вызывает LLM. Все пороги ниже — из пакета `backend/research_panel/services/keyword_analysis/` (константы — в `constants.py`); при изменении кода сверяйте значения с ними.

## Структура пакета

`services/keyword_analysis.py` преобразован в пакет `services/keyword_analysis/`. Публичный API реэкспортируется из `__init__.py` (`build_analysis`, `to_analysis_payload`, `build_clusters`, `build_gaps`, `build_coverage_matrix`, `build_serp_patterns`, `detect_intent`, `keyword_priority`, `EXCLUDED_LIMIT` и др.), импортируйте из пакета.

| Модуль | Назначение |
|---|---|
| `constants.py` | Все пороги, лимиты и типы (`ExcludedReason`, `Priority`, `TopicFit` и др.) |
| `markers.py` | Словари маркеров интента, стоп-слов, суффиксов и причин исключения |
| `text.py` | Стемминг, токенизация, `is_long_tail`, нормализация чисел |
| `snapshot.py` | Чтение входного снимка прогона (приведение типов, домены конкурентов, запрос) |
| `models.py` | Датаклассы результата (`AnalysisKeyword`, `ExcludedKeyword`, `AnalysisResult` и др.) |
| `scoring.py` | Приоритет ключа (`keyword_priority`) и текст причины приоритета |
| `intent.py` | Определение интента, группы интента, бренды и тип страницы |
| `topic.py` | Лексикон темы: сильные и неоднозначные стемы, релевантность, `topic_fit` |
| `selection.py` | Отбор строк спроса и объединение источников (`_select_rows`) |
| `gaps.py` | Разрывы с собственным сайтом (`build_gaps`) |
| `clusters.py` | Кластеры ключей (`build_clusters`) |
| `coverage.py` | Матрица покрытия доменов и паттерны выдачи (`build_coverage_matrix`, `build_serp_patterns`) |
| `opportunities.py` | Свободный спрос без известной частотности (`_build_opportunities`) |
| `excluded.py` | Причины исключения и выборка исключённых (`_sample_excluded`) |
| `summary.py` | Сводка и инсайты (`_build_summary`) |
| `semrush.py` | Слияние сохранённых SemRush-инсайтов: gap, страницы кластеров, каннибализация, быстрые победы |
| `build.py` | Оркестрация: `build_analysis` собирает всё вместе из снимка |

`build_analysis` не обращается к базе и внешним сервисам: вход — словарь снимка прогона.
`RunService.get_analysis` читает сохранённые `semrush_insights` и строки `keyword_metrics` репозиторием и передаёт их в `build_analysis` параметрами `keyword_metrics` и `semrush`. Без сохранённых инсайтов результат прежний.

## Что система делает

1. **Собирает ключи** из выдачи конкурентов и ключевых запросов прогона. Спрос берётся из строк SemRush/Keys.so; пул спроса (`DEMAND_SOURCES`) резервируется первым и ограничен `DEMAND_ROWS_LIMIT = 1200`, общий объём набора — `ANALYSIS_KEYWORD_LIMIT = 1500` (`services/keyword_analysis/selection.py`, `_select_rows`). Остальные строки добираются по покрытию и объёму уже после резерва спроса.

### Источники ключей (`UnionKeyword.sources`)

Каждый ключ помечается источниками, которые его дали. Метки конкурентов — `COMPETITOR_SOURCE_LABELS` (`services/keyword_analysis/constants.py`): `keysso_competitor` (выдача конкурента по Keys.so) и `semrush_competitor` (выдача конкурента по SemRush). Остальные метки относятся к спросу (SemRush/Keys.so) и собственной выдаче.

### Сильные стемы темы и неоднозначные стемы

- **Сильные стемы** (`_strong_stems`, `services/keyword_analysis/topic.py`) — отличительные основы темы прогона, которые берутся из запросов проекта и `query`. Общие и стоп-слова отбрасываются. Эквиваленты расширяются через `services/topic_lexicon.py` (`equivalents`, `TOPIC_SYNONYMS`) и пользовательские добавки `research_topic_synonyms_extra`.
- **Неоднозначные стемы** (`_ambiguous_stems`) — сильный стем, который в пуле спроса почти всегда встречается без остальных слов темы. Порог: `AMBIGUOUS_STEM_SHARE = 0.4` — стем считается неоднозначным, если доля строк спроса, где он единственный сильный стем, больше 0.4 от всего пула. Неоднозначные стемы не используются как признак принадлежности теме; при `strong_stems < 2` список пуст.
- Причина исключения для таких ключей — `ambiguous_stem` (текст причины — `services/keyword_analysis/markers.py`; схема — `schemas/analysis.py`).

### Синонимы для спроса

- Seed-запросы расширения спроса: `research_demand_synonym_seed_count` (по умолчанию 2, диапазон 0–3) добавляет синонимы к головным запросам (`research_demand_head_count`, по умолчанию 2) — `backend/research_panel/services/research.py`, `_synonym_seeds`.
- Лимит полного поиска по расширению спроса: `research_demand_expansion_fullsearch_limit` (по умолчанию 100, диапазон 1–500) — `core/config.py`; в SemRush такие запросы идут как `broad match` (`DEMAND_SOURCE_FULLSEARCH`, `services/research.py`).
- Добавки к лексикону: `research_topic_synonyms_extra` (`core/config.py`) — словарь «токен → список формулировок», передаётся в анализ как `topic_synonyms` (`services/research.py`).

### Свободный спрос без известной частотности

`_build_opportunities` (`services/keyword_analysis/opportunities.py`) принимает ключ без частотности, если он подтверждён спросом (`DEMAND_SOURCES`). Ключ с частотностью ниже `UNTAPPED_MIN_VOLUME = 50` отбрасывается. Ключ без `volume` попадает в список с `volume = null`; его причина — текст ветки `volume is None` в `_opportunity_reason(volume)`, сортировка — после ключей с частотностью.
2. **Оценивает релевантность** каждого ключа теме проекта.
3. **Отбрасывает** нерелевантные и помещает их в список исключённых (`excluded_keywords`, до `EXCLUDED_LIMIT = 100` строк). Выборка держит минимум `min(количество, EXCLUDED_PER_REASON_MIN = 10)` строк на каждую причину (`services/keyword_analysis/excluded.py`, `_sample_excluded`), остаток заполняется по объёму. В `summary.excluded_by_reason` — количество исключённых по каждой причине по всему набору, а не только по выборке.
4. **Определяет интент** и группу интента.
5. **Считает приоритет** и тип разрыва с вашим сайтом.
6. **Группирует ключи в кластеры** — одна будущая страница на кластер.

## Релевантность

Оценка `relevance` (0–1) строится из пересечения ключа с ключами темы (стемы, кластер «тема», число конкурентов, которые его покрывают).

- `RELEVANCE_THRESHOLD = 0.40` — порог «ядра» темы.
- `ADJACENT_RELEVANCE_FLOOR = 0.30` — нижняя граница «смежных» ключей.
- `topic_fit` принимает значения:
  - `core` — релевантность ≥ 0.40;
  - `adjacent` — 0.30–0.40 при наличии концептов темы (`_TOPIC_CONCEPTS`: ai, агент, бот, ассистент, помощник, автоматизация), либо ключ с маркерами ПО (`SOFTWARE_MARKERS`: «скачать», «приложение», «софт») и релевантностью ≥ 0.30;
  - `off` — всё остальное.
- Брендовые запросы конкурентов (`_is_brand_navigation`) сразу получают `off`; `BRAND_RELEVANCE_KEEP = 0.50` задаёт, когда бренд всё же сохраняется.

### Причины исключения

Исключённые ключи (`topic_fit = off`) получают одну из причин (`ExcludedReason`):

| Причина | Значение |
|---|---|
| `off_topic` | Ключ не относится к теме проекта. |
| `navigational_brand` | Навигационный запрос на бренд конкурента. |
| `single_competitor_noise` | Ключ встречается только у одного конкурента и не набирает релевантности — вероятный шум. |

Список исключённых можно посмотреть в анализе, чтобы проверить, что система не выбросила нужное.

## Интент

Интент — одно из `commercial`, `transactional`, `informational`, `navigational`. Определяется по маркерам в тексте ключа в таком порядке: вопросительное слово в начале ключа (`_QUESTION_PREFIXES`) → `informational`; `TRANSACTIONAL_MARKERS`, `PRICE_MARKERS`, `COMMERCIAL_MARKERS` → `commercial`/`transactional`; маркеры самостоятельного создания (`DIY_MARKERS`: «создать», «сделать», «собрать») → `informational`; `INFORMATIONAL_MARKERS` → `informational`. Если маркеров нет, интент — `informational` (`DEFAULT_INTENT`).

- Выдача SERP может уточнить интент: если ключ без маркеров, ему присваивается `commercial`, когда доля коммерческих результатов в топе ≥ `SERP_COMMERCIAL_SHARE = 0.5` (расчёт в `_topic_context`, подсказки — в `_serp_intent_hint`), иначе `DEFAULT_INTENT`. Ключи с маркерами выдача не переопределяет.
- **Группа интента** (`commercial`, `informational`, `navigational`) — граница кластера: ключи разных групп не объединяются в один кластер. `transactional` входит в группу `commercial`.

## Приоритет

Приоритет (0–100) — взвешенная сумма четырёх факторов:

- объём (`VOLUME_SCORE_SCALE = 3000`);
- конкуренция (`OPPORTUNITY_COMPETITION_WEIGHT = 0.35`);
- релевантность теме (`OPPORTUNITY_TOPIC_WEIGHT = 0.20`);
- разрыв с вашим сайтом (`OWN_GAP_SPAN = 30`; множитель `GAP_FACTOR_BASE = 0.7` + `GAP_FACTOR_WEIGHT = 0.3` × нормированный разрыв).

Группы:

- `high` — приоритет ≥ `PRIORITY_HIGH = 30`;
- `medium` — ≥ `PRIORITY_MEDIUM = 18`;
- `low` — остальное.

`_priority_reason` объясняет, из чего складывается оценка, — смотрите поле причины в ключе.

## Поля SemRush v4 и SERP-паттерны

- `AnalysisKeyword` дополнен полями `intents`, `position_previous`, `traffic`, `serp_features`, `trends`; при отсутствии данных — пустой список или `null`, это не деградация. Значения берутся из строк снимка `demand`, `own.keywords`, `keywords_union` и `missed`, а также из сохранённых `keyword_metrics`, которые подставляют `volume`, `difficulty`, `cpc`, `intents`, `serp_features`, `trends`, если в снимке их нет.
- `AnalysisSerpPatterns` дополнен `serp_features`, `paa_present`, `ai_overview_present`. Агрегат собирается из `snapshot.data["semrush"]`, строк `demand`/`keywords_union`/`missed`, сохранённых `serp_results` (их `results`), `serp.organic`, `competitors[].keywords` и `own.keywords`. Коды нормализуются в нижний регистр; PAA распознаётся по `paa`/`people_also_ask`/`people-also-ask`, AI Overview — по `ai_overview`/`ai-overview`. Если данных нет, `serp_features` пуст, а признаки равны `null`.
- `UnionKeyword` (`keywords_union`) и `MissedItem` (`missed`) сохраняют v4-поля провайдеров: `difficulty`, `cpc`, `competition`, `results`, `serp_intent`, `intents`, `position_previous`, `position_change`, `serp_features`, `trends`, `traffic`, `paa`, `ai_overview`. `build_keywords_union` агрегирует их по конкурентам (числовые — максимум, списки — объединение, прошлое изменение и тренды — первое непустое), `compute_missed` переносит их из элемента спроса и дополняет данными покрывающих конкурентов; поэтому ключ из одного только объединения конкурентов или пропущенного спроса доходит до `AnalysisKeyword` с теми же полями.
- `RunService.get_analysis` читает сохранённые `semrush_insights` и `keyword_metrics` репозиторием и передаёт их в `build_analysis`; сетевых вызовов и LLM в анализе нет. В `RunAnalysis` нет поля `fetched_at`: время данных хранится в таблицах и отдаётся в ответах SemRush-инсайтов (`fetched_at`, `source`). В анализе источник виден по `AnalysisGap.source` (`snapshot`/`semrush_gap`) и `AnalysisQuickWin.source` (`semrush`), а происхождение ключа — по `AnalysisKeyword.sources`. Контекст конкурентов (`backlinks_score`, `domain_rank`, `organic_traffic` и др.) добавляется в `snapshot.data["competitors"]` из БД при прогоне, брифе и рекомендации (`attach_competitor_context`), а не в `RunService.get_analysis`.

## Тип разрыва (gap)

Сравнение позиции вашего сайта с лидером (`_gap_type`):

- `missing` — сайта нет в выдаче по ключу;
- `weak` — сайт ниже топ-10;
- `strong` — сайт в топ-10, но ниже лидера.

Если конкурент не найден, оценка разрыва — `GAP_SCORE_NO_COMPETITOR = 0.6`.

### Слияние Keyword Gap

- Сохранённый `gap`-инсайт SemRush v4 (типы `missing`, `weak`, `strong`; `common` не является разрывом и в `gaps` не попадает) обогащает существующие разрывы полями `own_url`, `competitor_url`, `keyword_difficulty`, `intents` и `source="semrush_gap"`; тип существующего разрыва и приоритет не пересчитываются.
- Отсутствующие в снимке ключи из gap добавляются в анализ только если ключ уже прошёл оценку как `topic_fit = core` (то есть есть в релевантных ключах анализа) и лучшая позиция конкурента известна и не хуже `GAP_DEPTH = 20` (если в строке gap позиции нет, берётся лучшая позиция из покрытия анализа); приоритет и причина считаются той же формулой (`scoring.py`), `reason` дополняется URL и позициями. Разрывы снимка без инсайтов остаются с `source="snapshot"`.
- Ключи из gap с `common` и нерелевантные (`topic_fit` не `core`) в `gaps` не попадают; старые снимки без сохранённых инсайтов дают прежний результат.

### Быстрые победы 8–20

`RunAnalysis.quick_wins` строится из сохранённых изменений ключей (`changes_keywords`): позиция 8–20 и `change` `rise` или `new`, до 20 строк. Дубликаты по ключу схлопываются с приоритетом большего `volume`; `volume` берётся из релевантных ключей анализа, затем из `keyword_metrics` (`search_volume`/`volume`), затем из самой строки изменения. Сортировка — по `volume` по убыванию (строки без объёма в конце), поле `source = "semrush"`. Изменения страниц (`changes_pages`) в `quick_wins` не участвуют. Без сохранённых изменений список пуст; секция `quick_wins` отдаётся `GET /api/runs/{run_id}/analysis` и MCP `get_run_analysis`.

## Кластеры

- Ключи объединяются по общему «голове» (`_cluster_head`); головной ключ даёт название кластера.
- Варианты написания канонизируются: `ии`, `ai`, `искусственный интеллект`, `нейросеть` приводятся к одной форме `ai`, поэтому «нейросети для …» и «ai для …» попадают в один кластер.
- Кластер больше `MAX_CLUSTER_KEYWORDS = 25` делится (`_split_oversized`) по самому частому специфичному стему, пока не станет меньше порога; если такого стема нет — режется по 25 ключей.
- Коммерческие кластеры (группа `commercial`) дополнительно делятся по сервисному модификатору (`SERVICE_MODIFIERS`, `_split_by_service_modifier`): только если кластер содержит не меньше `SERVICE_SPLIT_MIN_CLUSTER = 8` ключей и в нём не меньше `SERVICE_SPLIT_MIN_GROUP = 3` ключей с модификатором.
- Для оценки релевантности ключ считается «консенсусным», если его покрывают не меньше `CONSENSUS_MIN_COMPETITORS = 2` конкурентов (`consensus` в `keyword_relevance`); эти ключи и их стемы также входят в опорные стемы темы.
- Всего кластеров не больше `MAX_CLUSTERS = 100`.
- Каждый кластер получает `page_type` — тип страницы (`landing`, `service`, `category`, `article`, `faq`), по которому выбирается формат брифа.

### Существующие страницы и каннибализация

- Сохранённые страницы домена (`semrush_insights` kind `pages`) сопоставляются кластеру по стемам пути URL (`content_stems` по `unquote(urlsplit(url).path)`): все значимые стемы главного ключа кластера встречаются в пути или совпадает не меньше двух стемов ключей кластера. Берутся до трёх страниц (`TARGET_PAGE_LIMIT`) по убыванию `organic_traffic` — они попадают в `AnalysisCluster.target_pages` (`url`, `organic_traffic`, `traffic_percent`, `intent_breakdown`) и в промпт брифа блоком «Существующие страницы кластера».
- Сохранённые ключи URL (`url_keywords`) того же хоста, что свой домен, пересекаются с ключами кластера по `keyword_norm`: при совпадении в `AnalysisCluster.cannibalization` появляется запись `url` и `keywords` с пересекающимися ключами, а в промпте брифа — блок «Возможная каннибализация».
- Ограничения: учитывается только путь URL (без query и хоста), совпадение идёт по стемам без транслитерации — латинский путь не сопоставится с кириллическим ключом; используются только уже сохранённые в БД `pages`/`url_keywords` (анализ сам SemRush не вызывает); страницы чужого домена отфильтровываются по `payload.domain`, если он указан. Устаревшие сохранённые строки не мешают анализу, но и не обновляются без `refresh` в соответствующем инструменте.

## Как читать вкладку «Анализ»

Вкладка (`frontend/src/components/research/analysis-tab.tsx`) показывает те же данные, что API, в разделах:

1. **Сводка** (`summary`) — число ключей, покрытие, число разрывов.
2. **Gaps** — сначала `high`, затем `missing`: ключи, по которым конкуренты есть, а вашего сайта нет. В таблице видны `own_url`, `competitor_url`, Kd, интенты и источник (`snapshot`/`semrush_gap`).
3. **Свободный спрос** — ключи без покрытия выдачей.
4. **Ключи** — метрики SemRush v4: Kd, CPC, интенты, тренды, трафик, прошлая позиция, бейджи SERP-фич (PAA, AI Overview).
5. **Кластеры** — кандидаты на страницы; у кластера показываются целевые страницы (`target_pages`) и признак каннибализации. Бриф строится по кластеру (см. `docs/mcp.md`, раздел «Контент-брифы»).
6. **Матрица** (`coverage_matrix`) — ключи × домены; ограничена `COVERAGE_MATRIX_LIMIT = 20` ключами и `MATRIX_DOMAIN_LIMIT = 10` доменами.
7. **SERP** — паттерны выдачи и агрегат SERP-фич (`serp_features`, PAA/AI Overview).
8. **Быстрые победы** — `quick_wins` 8–20 из сохранённых изменений позиций.
9. **URL-ключи** — панель запроса ключей URL через `GET /api/projects/{project_id}/semrush/url-keywords` с вводом URL, позициями, Kd и трафиком.
10. **Отсеяно** — проверьте, если пропали нужные ключи.

Ключи с `topic_fit = core` — основа; `adjacent` стоит проверить вручную.

## Свободный спрос (opportunities)

Свободный спрос — ключи с частотностью, которые не закрыты выдачей: ни вашим сайтом, ни конкурентами в собранных SERP. Блок строится детерминированно, без LLM.

- `opportunities` — список `AnalysisOpportunity`: `keyword`, `volume`, `difficulty`, `cpc`, `competition`, `relevance`, источники (`sources`).
- `summary.untapped_count` — число свободных ключей в сводке (`backend/research_panel/schemas/analysis.py`, поле `AnalysisSummary.untapped_count`).
- `pipeline` — список `AnalysisPipelineStage` с этапами, из которых собран результат, и их статусом.
- Сложность `difficulty` (Kd, SemRush) учитывается в приоритете: сложность ≥ 70 понижает фактор на 0.25, сложность ≤ 30 повышает на 0.15 (`DIFFICULTY_HARD_THRESHOLD`, `DIFFICULTY_EASY_THRESHOLD`, `DIFFICULTY_HARD_PENALTY`, `DIFFICULTY_EASY_BONUS` в `services/keyword_analysis/constants.py`).
- Если Kd неизвестен, `difficulty` и `cpc` равны `null`. Поле не заменяется нулём.

Эндпоинт и MCP:

- MCP: `get_run_opportunities(run_id, limit=30, min_volume=0, intent=None)` (`mcp-server/research_panel_mcp/tools/analysis.py`). `limit` — 1..200 (сколько запросов вернуть); `min_volume` ≥ 0 отбрасывает ключи с частотностью ниже порога; `intent` — `commercial`, `transactional`, `informational`, `navigational`. Сортировка — по `priority_score`; `total` — сколько запросов прошло фильтры до обрезки по `limit`.
- `get_run_analysis(run_id, sections=...)` возвращает `opportunities`, `pipeline` и `quick_wins` в составе результата; параметр `sections` выбирает разделы из `keywords`, `gaps`, `clusters`, `opportunities`, `pipeline`, `coverage_matrix`, `serp_patterns`, `summary`, `quick_wins` (`ANALYSIS_SECTIONS`, `mcp-server/research_panel_mcp/tools/analysis.py`); неизвестное имя даёт ошибку, по умолчанию возвращаются все разделы.

## От конкурентов к контенту

Сквозной путь от данных до текста страницы:

1. **Анализ** (`snapshot.data["analysis"]`) — разрывы относительно `site_url` (`missing`, `weak`, `strong`) и кластеры с `page_type`.
2. **Свободный спрос** (`opportunities`) — ключи, которые не закрыты выдачей; для них задаётся `OpportunityPlanItem`.
3. **Рекомендация** — LLM получает анализ и формирует `RecommendationPayload` (`backend/research_panel/schemas/recommendation.py`):
   - `keyword_strategy`, `competitor_insights`, `cluster_plan`, `quick_wins`;
   - `opportunity_plan` — для каждого ключа свободного спроса: `action` (`new_page`, `extend_page`, `faq_block`, `skip`), `target_cluster_id` (или `null` для новой страницы), `rationale`.
4. **Бриф** — по кластеру или ключу (`POST /api/runs/{run_id}/briefs`). Без настроенного LLM-ключа ошибка проявляется двумя способами:
   - синхронно, при создании брифа — API отвечает **422** с кодом `llm_not_configured` (`services/brief.py`);
   - в фоновой задаче генерации — запись брифа получает статус `error` и `error_code="not_configured"` (`services/brief.py`, `generate`). Этот код читается через `GET /api/briefs/{id}`. Состав — `BriefPayload` (`backend/research_panel/schemas/brief.py`): `target_keyword`, `outline` с объёмом, `faq`, `competitor_analysis`, `checklist`.
   Промпт брифа (`services/brief.py`) дополнительно получает SERP-фичи запроса, метрики ключей кластера (Kd, CPC, интенты, тренды, SERP-фичи), существующие страницы кластера (`target_pages`), признаки каннибализации, контекст конкурентов (авторитет, трафик, рейтинг домена из БД) и при переданном `target_url` — сохранённые ключи URL (`url_keywords`). Бриф сам SemRush не вызывает: при отсутствии сохранённых данных блоки просто отсутствуют. `ContentBriefCreate.target_url` попадает только в промпт; отдельной колонки в `content_briefs` нет.
5. **Markdown** — бриф сохраняется как структурированные данные; текст в Markdown формируется на клиенте (`frontend/src/components/research/brief-markdown.ts`).

LLM не считает ключи и не меняет их частотность: все числа берутся из анализа, а текст плана и брифа пишет модель.

## Эндпоинт и MCP

- `GET /api/runs/{run_id}/analysis` — `backend/research_panel/api/runs.py`, схемы в `backend/research_panel/schemas/analysis.py`.
- MCP: `get_run_analysis`, `get_run_opportunities`, `list_keyword_gaps`, `list_keyword_clusters` (`mcp-server/research_panel_mcp/tools/analysis.py`).

## Автопоиск конкурентов и авто-ключи

Автопоиск (`POST /api/projects/{id}/competitors/discover`, MCP `discover_competitors`) собирает домены-кандидаты: в режиме `combined` — SerpAPI, Keys.so, SemRush (`domain_organic_organic`) и запросный сигнал SemRush `phrase_organic`, в режиме `semrush` — только SemRush по ВЧ-запросу (без `query` — главный запрос проекта) и `site_url`. Кандидаты скорируются и сильные автоматически добавляются в реестр (до 30 валидных), остальные остаются `pending`.

При `include_keywords=true` после конкурентов стадия `keywords` (capability `keywords`: SemRush `domain_organic`, фолбэк — Keys.so `organic_keywords`) собирает ключи валидных конкурентов, нормализует и дедуплицирует их без учёта регистра и добавляет в запросы проекта до лимита 200, не меняя главный запрос. Добавленные ключи участвуют в следующих прогонах как ключевые запросы проекта и попадают в анализ наравне с остальными. Лимиты, статусы и ошибки — [providers.md](providers.md#автопоиск-конкурентов-semrush-по-запросу-и-авто-ключи), [operations.md](operations.md#автопоиск-конкурентов-скоринг-и-автодобавление) и [modules.md](modules.md).
