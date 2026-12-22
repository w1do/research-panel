"""Contracts of the deterministic keyword and competitor analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["commercial", "transactional", "informational", "navigational"]
ExcludedReason = Literal[
    "off_topic",
    "navigational_brand",
    "single_competitor_noise",
    "ambiguous_stem",
]
TopicFit = Literal["core", "adjacent", "off"]
Priority = Literal["high", "medium", "low"]
GapType = Literal["missing", "weak", "strong"]
PageType = Literal["landing", "service", "category", "article", "faq"]
GapSource = Literal["snapshot", "semrush_gap"]


class AnalysisKeyword(BaseModel):
    """Ключ с интентом, покрытием конкурентами и оценкой приоритета."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["пластиковые окна цена"],
    )
    volume: int | None = Field(
        description="Частотность фразы по данным источников; null — источника нет.",
        examples=[12000],
    )
    difficulty: int | None = Field(
        description="Сложность продвижения 0–100 из пула спроса; null — источника нет. "
        "При 70 и выше снижает приоритет, при 30 и ниже повышает.",
        examples=[62],
    )
    cpc: float | None = Field(
        description="Оценка стоимости клика в валюте базы SemRush; null — источника нет.",
        examples=[1.84],
    )
    competition: float | None = Field(
        description="Уровень рекламной конкуренции от 0 до 1 из пула спроса; null — источника нет.",
        examples=[0.42],
    )
    sources: list[str] = Field(
        description="Источники ключа: `semrush_fullsearch`, `semrush_related`, `semrush_questions`, "
        "`keysso_similar`, `serp_suggest`, `serp_related`, `serp_paa`, `keysso_competitor`, "
        "`semrush_competitor`.",
        examples=[["semrush_fullsearch", "keysso_competitor"]],
    )
    intent: Intent = Field(
        description="Интент запроса: `commercial` — коммерческий, `transactional` — готов купить, "
        "`informational` — информационный, `navigational` — поиск конкретного сайта или бренда.",
        examples=["commercial"],
    )
    is_long_tail: bool = Field(
        description="Длинный хвост: четыре слова и больше или частотность ниже порога.",
        examples=[True],
    )
    competitors_count: int = Field(
        description="Сколько доменов конкурентов покрывают фразу.",
        examples=[4],
    )
    coverage: dict[str, int | None] = Field(
        description="Позиции конкурентов по фразе: домен → позиция или null, если позиция неизвестна.",
        examples=[{"site1.ru": 3, "site2.ru": None}],
    )
    own_position: int | None = Field(
        description="Позиция своего сайта по фразе; null — сайт не ранжируется.",
        examples=[12],
    )
    relevance: float = Field(
        description="Близость ключа к теме проекта от 0 до 1: пересечение с запросом проекта, "
        "заголовками топа выдачи и ключами, которые покрывают несколько конкурентов.",
        examples=[0.72],
    )
    is_relevant: bool = Field(
        description="Ядро темы проекта; у смежных ключей false, и они не входят в разрывы и кластеры.",
        examples=[True],
    )
    topic_fit: TopicFit = Field(
        description="Отношение к теме: `core` — ядро темы, участвует в разрывах и кластерах; "
        "`adjacent` — смежная тема (боты, ассистенты, автоматизация), остаётся в списке для контента, "
        "но без кластеров и разрывов; `off` — отсеян и попал в excluded_keywords.",
        examples=["core"],
    )
    priority_score: float = Field(
        description="Оценка приоритета от 0 до 100: спрос, разрыв с конкурентами, покрытие и сложность.",
        examples=[74.5],
    )
    priority: Priority = Field(
        description="Группа приоритета: `high` от 70 баллов, `medium` от 45, `low` ниже.",
        examples=["high"],
    )
    reason: str = Field(
        description="Короткое объяснение приоритета на русском.",
        examples=["Высокий приоритет: спрос 12 000, сайта нет в выдаче, лидер конкурентов на 3-м месте."],
    )
    intents: list[str] = Field(
        default_factory=list,
        description="Интенты ключа из данных SemRush v4; пустой список — источник их не отдал.",
        examples=[["commercial", "informational"]],
    )
    position_previous: int | None = Field(
        default=None,
        description="Прошлая позиция ключа; null — данных нет.",
        examples=[12],
    )
    traffic: int | None = Field(
        default=None,
        description="Оценка органического трафика по ключу; null — данных нет.",
        examples=[1250],
    )
    serp_features: list[str] = Field(
        default_factory=list,
        description="SERP-фичи ключа из SemRush v4; пустой список — источник их не отдал.",
        examples=[["sitelinks", "people_also_ask"]],
    )
    trends: list[int] = Field(
        default_factory=list,
        description="Динамика спроса за 12 месяцев по шкале 0–100; пустой список — данных нет.",
        examples=[[45, 52, 60, 68, 70, 75, 80, 85, 88, 92, 95, 100]],
    )


class AnalysisExcludedKeyword(BaseModel):
    """Ключ, отсеянный как нерелевантный теме проекта."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["алиса аи"],
    )
    volume: int | None = Field(
        description="Частотность фразы; null — источника нет.",
        examples=[660109],
    )
    relevance: float = Field(
        description="Оценка близости к теме проекта от 0 до 1; у отсеянных ниже порога.",
        examples=[0.0],
    )
    reason: ExcludedReason = Field(
        description="Причина отсева: `off_topic` — нет пересечения с темой, "
        "`navigational_brand` — бренд или навигация чужого продукта, "
        "`single_competitor_noise` — встречается только у одного конкурента и слабо связан с темой, "
        "`ambiguous_stem` — совпадение с темой только по неоднозначному слову.",
        examples=["navigational_brand"],
    )
    detail: str = Field(
        description="Пояснение причины отсева на русском.",
        examples=["Бренд или навигационный запрос чужого продукта, а не тема проекта."],
    )


class AnalysisGap(BaseModel):
    """Ключ, где конкуренты ранжируются, а свой сайт отстаёт или отсутствует."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["монтаж пластиковых окон"],
    )
    volume: int | None = Field(
        description="Частотность фразы; null — источника нет.",
        examples=[5400],
    )
    gap_type: GapType = Field(
        description="Тип разрыва: `missing` — сайта нет в выдаче, `weak` — сайт ниже топ-10, "
        "`strong` — сайт в топ-10, но ниже лидера конкурентов.",
        examples=["missing"],
    )
    priority_score: float = Field(
        description="Оценка приоритета от 0 до 100, как в блоке ключей.",
        examples=[81.2],
    )
    priority: Priority = Field(
        description="Группа приоритета разрыва.",
        examples=["high"],
    )
    own_position: int | None = Field(
        description="Позиция своего сайта; null — сайт не ранжируется.",
    )
    best_competitor_position: int | None = Field(
        description="Лучшая позиция конкурента по фразе.",
        examples=[2],
    )
    competitors_in_top: int = Field(
        description="Сколько конкурентов держат фразу в пределах глубины разрыва.",
        examples=[3],
    )
    covered_by: list[str] = Field(
        description="Домены конкурентов, покрывающие фразу.",
        examples=[["site1.ru", "site2.ru"]],
    )
    reason: str = Field(
        description="Короткое объяснение разрыва на русском.",
        examples=["Сайта нет в выдаче, а 3 конкурентов держат ключ в топ-20 (лидер — 2)."],
    )
    own_url: str | None = Field(
        default=None,
        description="URL своего сайта по ключу; null — данных нет.",
        examples=["https://example.ru/okna"],
    )
    competitor_url: str | None = Field(
        default=None,
        description="URL конкурента по ключу; null — данных нет.",
        examples=["https://site1.ru/okna"],
    )
    keyword_difficulty: int | None = Field(
        default=None,
        description="Сложность ключа 0–100 из данных разрыва; null — данных нет.",
        examples=[62],
    )
    intents: list[str] = Field(
        default_factory=list,
        description="Интенты ключа из данных разрыва; пустой список — источник их не отдал.",
        examples=[["commercial"]],
    )
    source: GapSource = Field(
        default="snapshot",
        description="Источник разрыва: `snapshot` — анализ снимка, `semrush_gap` — данные Keyword Gap.",
        examples=["snapshot"],
    )


class AnalysisClusterKeyword(BaseModel):
    """Ключ внутри кластера."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["пластиковые окна под ключ"],
    )
    volume: int | None = Field(
        description="Частотность фразы; null — источника нет.",
        examples=[3200],
    )
    is_long_tail: bool = Field(
        description="Признак длинного хвоста.",
        examples=[True],
    )


class AnalysisTargetPage(BaseModel):
    """Существующая страница домена, сопоставленная кластеру."""

    url: str = Field(
        description="Адрес страницы.",
        examples=["https://example.ru/okna"],
    )
    organic_traffic: int | None = Field(
        default=None,
        description="Оценка органического трафика страницы; null — данных нет.",
        examples=[1500],
    )
    traffic_percent: float | None = Field(
        default=None,
        description="Доля трафика страницы в трафике домена, 0–100; null — данных нет.",
        examples=[12.5],
    )
    intent_breakdown: dict[str, int] = Field(
        default_factory=dict,
        description="Распределение ключей страницы по интентам.",
        examples=[{"commercial": 3}],
    )


class AnalysisCannibalization(BaseModel):
    """Возможная каннибализация кластера существующим URL."""

    url: str = Field(
        description="Адрес страницы, ключи которой пересекаются с кластером.",
        examples=["https://own.ru/okna"],
    )
    keywords: list[str] = Field(
        default_factory=list,
        description="Пересекающиеся ключи страницы и кластера.",
        examples=[["пластиковые окна"]],
    )


class AnalysisCluster(BaseModel):
    """Кластер ключей под одну страницу."""

    id: str = Field(
        description="Идентификатор кластера внутри анализа, стабильный для одного снимка.",
        examples=["cluster-1"],
    )
    name: str = Field(
        description="Название кластера — главный ключ.",
        examples=["Пластиковые окна"],
    )
    main_keyword: str = Field(
        description="Главный ключ кластера с наибольшим спросом.",
        examples=["пластиковые окна"],
    )
    keywords: list[AnalysisClusterKeyword] = Field(
        description="Ключи кластера по убыванию частотности.",
    )
    total_volume: int = Field(
        description="Суммарная частотность кластера.",
        examples=[45200],
    )
    dominant_intent: Intent = Field(
        description="Преобладающий интент кластера.",
        examples=["commercial"],
    )
    avg_priority: float = Field(
        description="Средний приоритет ключей кластера от 0 до 100.",
        examples=[68.4],
    )
    page_type: PageType = Field(
        description="Рекомендуемый тип страницы: `landing` — лендинг, `service` — услуга, "
        "`category` — категория, `article` — статья, `faq` — страница вопросов.",
        examples=["service"],
    )
    competitors_covering: list[str] = Field(
        description="Домены конкурентов, покрывающие хотя бы один ключ кластера.",
        examples=[["site1.ru", "site2.ru"]],
    )
    long_tail_keywords: list[str] = Field(
        description="Ключи кластера, отнесённые к длинному хвосту.",
        examples=[["пластиковые окна под ключ"]],
    )
    target_pages: list[AnalysisTargetPage] = Field(
        default_factory=list,
        description="Целевые страницы домена для кластера; пустой список — данных нет.",
    )
    cannibalization: list[AnalysisCannibalization] = Field(
        default_factory=list,
        description="Признаки возможной каннибализации с существующими URL кластера; "
        "пустой список — данных нет.",
    )


class AnalysisCoverageRow(BaseModel):
    """Позиции доменов по одному ключу матрицы покрытия."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["пластиковые окна"],
    )
    positions: dict[str, int | None] = Field(
        description="Домен → позиция или null, если домен не ранжируется по фразе.",
        examples=[{"site1.ru": 3, "site2.ru": None}],
    )


class AnalysisCoverageMatrix(BaseModel):
    """Матрица покрытия «топ ключей × конкуренты»."""

    keywords: list[str] = Field(
        description="Ключи в порядке строк матрицы.",
        examples=[["пластиковые окна", "монтаж окон"]],
    )
    domains: list[str] = Field(
        description="Домены в порядке колонок: конкуренты, покрывающие больше ключей.",
        examples=[["site1.ru", "site2.ru"]],
    )
    own_domain: str | None = Field(
        description="Домен своего сайта; null — сайт в проекте не задан.",
        examples=["example.ru"],
    )
    rows: list[AnalysisCoverageRow] = Field(
        description="Строки матрицы по ключам.",
    )


class AnalysisTitleTerm(BaseModel):
    """Частотное слово или биграмма в заголовках выдачи."""

    term: str = Field(
        description="Слово или биграмма после нормализации.",
        examples=["пластиковые окна"],
    )
    count: int = Field(
        description="В скольких заголовках топ-10 встречается термин.",
        examples=[6],
    )


class AnalysisSerpPatterns(BaseModel):
    """Закономерности топ-10 органической выдачи снимка."""

    top_size: int = Field(
        description="Сколько результатов выдачи попало в расчёт.",
        examples=[10],
    )
    avg_title_length: float | None = Field(
        description="Средняя длина title в символах; null — заголовков нет.",
        examples=[54.3],
    )
    median_title_length: float | None = Field(
        description="Медианная длина title в символах; null — заголовков нет.",
        examples=[55.0],
    )
    avg_description_length: float | None = Field(
        description="Средняя длина description в символах; null — описаний нет.",
        examples=[148.2],
    )
    median_description_length: float | None = Field(
        description="Медианная длина description в символах; null — описаний нет.",
        examples=[150.0],
    )
    frequent_title_terms: list[AnalysisTitleTerm] = Field(
        description="Самые частые слова и биграммы в title топа.",
    )
    commercial_share: float = Field(
        description="Доля коммерческих и транзакционных результатов в топе, от 0 до 1.",
        examples=[0.7],
    )
    informational_share: float = Field(
        description="Доля информационных результатов в топе, от 0 до 1.",
        examples=[0.3],
    )
    page_types: dict[str, int] = Field(
        description="Типы страниц топа по URL: `main`, `service`, `category`, `article`.",
        examples=[{"main": 4, "service": 5, "article": 1}],
    )
    keyword_in_title_share: float = Field(
        description="Доля заголовков топа, содержащих запрос проекта, от 0 до 1.",
        examples=[0.6],
    )
    repeated_domains: list[str] = Field(
        description="Домены, занявшие в топе больше одной позиции.",
        examples=[["site1.ru"]],
    )
    questions: list[str] = Field(
        description="Вопросы из блока «Люди также спрашивают».",
        examples=[["сколько стоит окно"]],
    )
    related_searches: list[str] = Field(
        description="Похожие запросы из выдачи.",
        examples=[["окна цена"]],
    )
    serp_features: list[str] = Field(
        default_factory=list,
        description="Агрегированные SERP-фичи запросов снимка; пустой список — данных нет.",
        examples=[["sitelinks", "people_also_ask"]],
    )
    paa_present: bool | None = Field(
        default=None,
        description="Есть ли PAA в SERP-фичах снимка; null — данных нет.",
        examples=[True],
    )
    ai_overview_present: bool | None = Field(
        default=None,
        description="Есть ли AI Overview в SERP-фичах снимка; null — данных нет.",
        examples=[False],
    )


class AnalysisSummary(BaseModel):
    """Сводные числа и выводы по снимку."""

    total_keywords: int = Field(
        description="Сколько ключей попало в анализ.",
        examples=[128],
    )
    gaps_count: int = Field(
        description="Сколько ключей отнесено к разрывам.",
        examples=[34],
    )
    clusters_count: int = Field(
        description="Сколько кластеров построено.",
        examples=[12],
    )
    high_priority_count: int = Field(
        description="Сколько ключей получили высокий приоритет.",
        examples=[21],
    )
    competitors_count: int = Field(
        description="Сколько доменов конкурентов участвовало в анализе.",
        examples=[7],
    )
    excluded_count: int = Field(
        description="Сколько ключей отсеяно как нерелевантные теме проекта.",
        examples=[342],
    )
    excluded_by_reason: dict[ExcludedReason, int] = Field(
        description="Полный разбор отсева по причинам: сколько ключей отсеяно каждой причиной "
        "по всему набору, а не только в срезе `excluded_keywords`.",
        examples=[
            {
                "off_topic": 219,
                "navigational_brand": 188,
                "single_competitor_noise": 832,
                "ambiguous_stem": 121,
            }
        ],
    )
    adjacent_count: int = Field(
        description="Сколько ключей признаны смежными теме и не вошли в кластеры и разрывы.",
        examples=[27],
    )
    untapped_count: int = Field(
        description="Сколько запросов со спросом не покрыто ни конкурентами, ни выдачей.",
        examples=[12],
    )
    insights: list[str] = Field(
        description="От трёх до семи готовых выводов на русском для карточки запуска.",
        examples=[["В снимке 128 ключей по 7 конкурентам, суммарный спрос — 452 000 показов в месяц."]],
    )


class AnalysisOpportunity(BaseModel):
    """Запрос со спросом, который не закрыт ни конкурентами, ни собранной выдачей."""

    keyword: str = Field(
        description="Текст ключевой фразы со свободным спросом.",
        examples=["ии агенты для маркетплейсов"],
    )
    volume: int | None = Field(
        description="Частотность фразы в месяц; null — источника нет.",
        examples=[1200],
    )
    difficulty: int | None = Field(
        description="Сложность продвижения 0–100 из пула спроса; null — источника нет.",
        examples=[24],
    )
    cpc: float | None = Field(
        description="Оценка стоимости клика в валюте базы SemRush; null — источника нет.",
        examples=[0.65],
    )
    competition: float | None = Field(
        description="Уровень рекламной конкуренции от 0 до 1 из пула спроса; null — источника нет.",
        examples=[0.18],
    )
    relevance: float = Field(
        description="Близость к теме проекта от 0 до 1 по тем же правилам, что у ключей.",
        examples=[0.68],
    )
    intent: Intent = Field(
        description="Интент запроса по маркерам и подсказке выдачи.",
        examples=["commercial"],
    )
    priority: Priority = Field(
        description="Уровень приоритета запроса под контент-план.",
        examples=["high"],
    )
    priority_score: float = Field(
        description="Числовой приоритет от 0 до 100.",
        examples=[31.5],
    )
    sources: list[str] = Field(
        description="Источники спроса: `semrush_fullsearch`, `semrush_related`, "
        "`semrush_questions`, `keysso_similar`, `serp_suggest`, `serp_related`, `serp_paa`.",
        examples=[["semrush_fullsearch"]],
    )
    reason: str = Field(
        description="Почему запрос считается свободным спросом.",
        examples=["Спрос 1200 в месяц, никто из конкурентов не покрывает, сайта нет в выдаче."],
    )


class AnalysisPipelineStage(BaseModel):
    """Этап пайплайна сбора снимка."""

    name: str = Field(
        description="Имя этапа: `demand`, `serp`, `competitors`, `final`.",
        examples=["demand"],
    )
    source: str = Field(
        description="Источники этапа: `semrush`, `semrush+keysso`, `serpapi`, `keysso+semrush`, `internal`.",
        examples=["semrush+keysso"],
    )
    status: str = Field(
        description="Итог этапа: `success`, `empty`, `error`.",
        examples=["success"],
    )
    items: int = Field(
        description="Сколько записей этап принёс в снимок.",
        examples=[412],
    )
    duration_ms: int = Field(
        description="Длительность этапа в миллисекундах.",
        examples=[1840],
    )
    notes: str | None = Field(
        description="Пояснение этапа: использованные сиды, запросы, домены.",
        examples=["сиды: ии агенты для бизнеса, ии агенты"],
    )


class AnalysisDegradedSource(BaseModel):
    """Источник, данных которого в снимке нет или не хватает."""

    source: str = Field(
        description="Источник: `serpapi`, `keysso` или `semrush`.",
        examples=["semrush"],
    )
    status: str = Field(
        description="Итог источника: `error`, `partial` или `disabled`.",
        examples=["error"],
    )
    code: str | None = Field(
        default=None,
        description="Код причины: `auth_failed`, `quota_exceeded`, `spend_limit`, `cooldown`.",
        examples=["auth_failed"],
    )
    error: str | None = Field(
        default=None,
        description="Текст ошибки источника; null, если источник просто не настроен.",
        examples=["semrush: ключ отклонён"],
    )
    lost_metrics: list[str] = Field(
        description="Метрики, которых в снимке нет из-за этого источника.",
        examples=[["kd", "traffic", "google_volume", "questions"]],
    )


class AnalysisDegradation(BaseModel):
    """Деградация снимка: каких источников не хватает и что вместе с ними потеряно."""

    degraded: bool = Field(
        default=False,
        description="true — хотя бы один источник не дал данных; анализ неполный.",
        examples=[True],
    )
    sources: list[AnalysisDegradedSource] = Field(
        default_factory=list,
        description="Недоступные источники с причинами и потерянными метриками.",
    )
    lost_metrics: list[str] = Field(
        default_factory=list,
        description="Объединённый список потерянных метрик: kd, traffic, google_volume, "
        "questions, serp, suggestions, paa, related_searches, dashboard и другие.",
        examples=[["kd", "traffic", "questions"]],
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Готовые пояснения для человека: что именно недоступно и почему.",
        examples=[["SemRush: источник вернул ошибку — потеряны метрики: сложность Kd"]],
    )


class AnalysisQuickWin(BaseModel):
    """Ключ с шансом быстрого роста позиций 8–20."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["монтаж пластиковых окон"],
    )
    position: int | None = Field(
        default=None,
        description="Текущая позиция ключа; null — неизвестно.",
        examples=[14],
    )
    position_previous: int | None = Field(
        default=None,
        description="Прошлая позиция ключа; null — ключ новый или данных нет.",
        examples=[18],
    )
    url: str | None = Field(
        default=None,
        description="URL страницы, ранжирующейся по ключу; null — данных нет.",
        examples=["https://example.ru/okna"],
    )
    volume: int | None = Field(
        default=None,
        description="Частотность ключа; null — данных нет.",
        examples=[1200],
    )
    source: str = Field(
        default="semrush",
        description="Источник данных быстрой победы.",
        examples=["semrush"],
    )


class RunAnalysis(BaseModel):
    """Детерминированный анализ ключей и конкурентов по снимку запуска."""

    query: str | None = Field(
        description="Запрос проекта, вокруг которого построен анализ; null — запрос не сохранён.",
        examples=["пластиковые окна"],
    )
    degradation: AnalysisDegradation = Field(
        default_factory=AnalysisDegradation,
        description="Каких источников не хватает в снимке и какие метрики потеряны вместе с ними.",
    )
    own_domain: str | None = Field(
        description="Домен своего сайта; null — сайт в проекте не задан.",
        examples=["example.ru"],
    )
    own_position: int | None = Field(
        description="Позиция своего сайта по запросу проекта; null — сайта нет в выдаче.",
        examples=[14],
    )
    competitors: list[str] = Field(
        description="Домены конкурентов, участвовавшие в анализе.",
        examples=[["site1.ru", "site2.ru"]],
    )
    keywords: list[AnalysisKeyword] = Field(
        description="Релевантные ключи с интентом, покрытием и приоритетом, по убыванию приоритета.",
    )
    excluded_keywords: list[AnalysisExcludedKeyword] = Field(
        description="Отсеянные нерелевантные ключи с причиной, отсортированы по частотности.",
    )
    opportunities: list[AnalysisOpportunity] = Field(
        description="Свободный спрос: ключи с объёмом, которых нет ни у конкурентов, "
        "ни в собранной выдаче, ни у своего сайта.",
    )
    pipeline: list[AnalysisPipelineStage] = Field(
        description="Этапы сбора снимка с источниками и числом найденных записей.",
    )
    gaps: list[AnalysisGap] = Field(
        description="Разрывы с конкурентами, по убыванию приоритета.",
    )
    clusters: list[AnalysisCluster] = Field(
        description="Кластеры ключей под отдельные страницы, по убыванию спроса.",
    )
    coverage_matrix: AnalysisCoverageMatrix = Field(
        description="Матрица покрытия топовых ключей конкурентами.",
    )
    serp_patterns: AnalysisSerpPatterns = Field(
        description="Закономерности топ-10 выдачи.",
    )
    summary: AnalysisSummary = Field(
        description="Сводные числа и выводы.",
    )
    quick_wins: list[AnalysisQuickWin] = Field(
        default_factory=list,
        description="Быстрые победы 8–20 по сохранённым изменениям позиций; пустой список — данных нет.",
    )
