"""Research run contracts shared by the API and the MCP server."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from research_panel.models.enums import RecommendationStatus, RunKind, RunStatus, TriggeredBy
from research_panel.schemas.recommendation import ClusterPlanItem, KeywordStrategy, OpportunityPlanItem


class RunSummary(BaseModel):
    """Короткое представление запуска для списков и карточек."""

    id: int = Field(
        description="Идентификатор запуска.",
        examples=[42],
    )
    project_id: int = Field(
        description="Идентификатор проекта, к которому относится запуск.",
        examples=[1],
    )
    kind: RunKind = Field(
        description="Вид запуска: разовый анализ или съём мониторинга.",
        examples=["research"],
    )
    status: RunStatus = Field(
        description="Текущее состояние запуска.",
        examples=["success"],
    )
    query_id: int | None = Field(
        description="Идентификатор ключевого запроса; null, если запрос задавался текстом.",
        examples=[7],
    )
    query_text: str | None = Field(
        description="Текст запроса, по которому снималась выдача.",
        examples=["seo продвижение"],
    )
    created_at: datetime = Field(
        description="Момент постановки запуска в очередь в UTC.",
        examples=["2026-12-01T09:15:00Z"],
    )
    started_at: datetime | None = Field(
        description="Момент начала выполнения; null, пока запуск в очереди.",
        examples=["2026-12-01T09:15:03Z"],
    )
    finished_at: datetime | None = Field(
        description="Момент завершения; null, пока запуск не завершён.",
        examples=["2026-12-01T09:15:41Z"],
    )
    error: str | None = Field(
        description="Текст ошибки, если запуск завершился неуспешно; иначе null.",
        examples=["SerpAPI не ответил за отведённое время"],
    )
    parent_run_id: int | None = Field(
        description="Идентификатор исходного запуска для повторного запуска; null для первичного.",
        examples=[41],
    )
    triggered_by: TriggeredBy = Field(
        description="Кто инициировал запуск: интерфейс, MCP-сервер или планировщик.",
        examples=["ui"],
    )


class SourceStatusRead(BaseModel):
    """Итог работы одного источника данных в запуске."""

    status: Literal["success", "partial", "empty", "error", "disabled", "skipped"] = Field(
        description=(
            "Итог источника: `success` — данные получены, `empty` — источник ответил без данных, "
            "`partial` — источник отдал часть данных и ошибку, `error` — источник вернул ошибку, "
            "`disabled` — источник выключен в настройках, "
            "`skipped` — источник не вызывался на этом запуске."
        ),
        examples=["success"],
    )
    error: str | None = Field(
        default=None,
        description="Текст ошибки источника; null, если ошибки не было.",
        examples=["quota exceeded"],
    )
    message: str | None = Field(
        default=None,
        description="Пояснение состояния источника для интерфейса.",
        examples=["Получено 10 позиций"],
    )
    items: int = Field(
        default=0,
        description="Сколько записей источник вернул.",
        examples=[10],
    )
    duration_ms: int | None = Field(
        default=None,
        description="Длительность запроса к источнику в миллисекундах.",
        examples=[1240],
    )
    code: str | None = Field(
        default=None,
        description="Код причины: `spend_limit` — исчерпан лимит расходов, "
        "`cooldown` — источник на паузе после фатальной ошибки.",
        examples=["spend_limit"],
    )


class SerpRowRead(BaseModel):
    """Строка органической выдачи с отметками принадлежности."""

    position: int = Field(
        description="Позиция в выдаче, начиная с 1.",
        examples=[1],
    )
    url: str = Field(
        description="Ссылка на страницу из выдачи.",
        examples=["https://competitor.ru/seo"],
    )
    domain: str = Field(
        description="Домен страницы.",
        examples=["competitor.ru"],
    )
    title: str = Field(
        description="Заголовок страницы в выдаче.",
        examples=["SEO-аудит сайта"],
    )
    description: str = Field(
        description="Сниппет страницы в выдаче.",
        examples=["Пошаговый разбор SEO-аудита."],
    )
    is_competitor: bool = Field(
        description="Принадлежит ли домен конкуренту из реестра проекта.",
        examples=[True],
    )
    is_own: bool = Field(
        description="Принадлежит ли домен продвигаемому сайту проекта.",
        examples=[False],
    )


class DomainKeywordRead(BaseModel):
    """Ключевое слово проанализированного домена."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["seo аудит"],
    )
    position: int | None = Field(
        description="Позиция домена по этой фразе; null — домен не найден в выдаче.",
        examples=[3],
    )
    volume: int | None = Field(
        description="Частотность фразы по данным источника; null — источник не отдал значение.",
        examples=[1200],
    )
    url: str | None = Field(
        description="Страница домена в выдаче по этой фразе.",
        examples=["https://competitor.ru/seo"],
    )
    source: str = Field(
        description="Источник данных о фразе.",
        examples=["keysso"],
    )


class CompetitorAnalysisRead(BaseModel):
    """Блок анализа конкурента или собственного сайта."""

    domain: str = Field(
        description="Домен, по которому собран блок.",
        examples=["competitor.ru"],
    )
    url: str | None = Field(
        description="Проверенная страница домена; null, если страница не определена.",
        examples=["https://competitor.ru/seo"],
    )
    position: int | None = Field(
        description="Позиция домена в выдаче по основному запросу; null — домена нет в выдаче.",
        examples=[2],
    )
    in_serp: bool = Field(
        description="Найден ли домен в снятой выдаче.",
        examples=[True],
    )
    is_registry: bool = Field(
        description="Домен из реестра конкурентов проекта, а не из выдачи.",
        examples=[True],
    )
    title: str | None = Field(
        description="Title анализируемой страницы.",
        examples=["SEO-аудит сайта: этапы"],
    )
    description: str | None = Field(
        description="Meta description анализируемой страницы.",
        examples=["Разбираем этапы SEO-аудита."],
    )
    meta_title: str | None = Field(
        description="Title, прочитанный со страницы при проверке метатегов; null — не прочитан.",
        examples=["SEO-аудит сайта"],
    )
    meta_description: str | None = Field(
        description="Meta description со страницы; null — не прочитан.",
        examples=["Разбираем этапы SEO-аудита."],
    )
    h1: str | None = Field(
        description="Заголовок H1 страницы; null — не найден.",
        examples=["SEO-аудит сайта"],
    )
    meta_error: str | None = Field(
        description="Ошибка чтения метатегов страницы; null — страница прочитана успешно.",
        examples=["HTTP 403"],
    )
    title_length: int | None = Field(
        description="Длина title в символах; null — title не получен.",
        examples=[32],
    )
    description_length: int | None = Field(
        description="Длина meta description в символах; null — description не получен.",
        examples=[54],
    )
    keywords: list[DomainKeywordRead] = Field(
        description="Ключевые фразы домена с позициями и частотностью.",
    )
    keywords_count: int = Field(
        description="Сколько всего ключевых фраз найдено у домена.",
        examples=[420],
    )
    traffic: float | None = Field(
        description="Оценка поискового трафика домена; null — источник не отдал значение.",
        examples=[1530.5],
    )
    title_suggestion: str | None = Field(
        default=None,
        description="Предложение по title от модели; null — предложения нет.",
        examples=["SEO-аудит: этапы и стоимость"],
    )
    description_suggestion: str | None = Field(
        default=None,
        description="Предложение по meta description от модели; null — предложения нет.",
        examples=["Разбираем этапы SEO-аудита и что входит в работы."],
    )
    insight: str | None = Field(
        default=None,
        description="Текстовый вывод модели по конкуренту; null — вывода нет.",
        examples=["Сильная сторона — кейсы с цифрами."],
    )


class CoveredDomainRead(BaseModel):
    """Домен, который покрывает ключевую фразу, и его позиция."""

    domain: str = Field(
        description="Домен, покрывающий фразу.",
        examples=["competitor.ru"],
    )
    position: int | None = Field(
        description="Позиция домена по фразе; null — позиция неизвестна.",
        examples=[3],
    )


class KeywordUnionRead(BaseModel):
    """Строка объединения ключевых фраз по всем проанализированным конкурентам."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["seo аудит"],
    )
    volume: int | None = Field(
        description="Частотность фразы; null — источники не отдали значение.",
        examples=[1200],
    )
    competitors_count: int = Field(
        description="Сколько конкурентов покрывают фразу.",
        examples=[5],
    )
    best_position: int | None = Field(
        description="Лучшая позиция среди конкурентов; null — позиций нет.",
        examples=[2],
    )
    covered_by: list[CoveredDomainRead] = Field(
        description="Домены, покрывающие фразу, с их позициями.",
    )
    difficulty: int | None = Field(
        default=None,
        description="Сложность фразы 0–100; null — источника нет.",
        examples=[48],
    )
    cpc: float | None = Field(
        default=None,
        description="Оценка стоимости клика; null — источника нет.",
        examples=[1.2],
    )
    competition: float | None = Field(
        default=None,
        description="Рекламная конкуренция от 0 до 1; null — источника нет.",
        examples=[0.42],
    )
    results: int | None = Field(
        default=None,
        description="Число результатов выдачи по фразе; null — источника нет.",
        examples=[125000000],
    )
    serp_intent: str | None = Field(
        default=None,
        description="Интент из SERP-подсказки провайдера; null — данных нет.",
        examples=["commercial"],
    )
    intents: list[str] = Field(
        default_factory=list,
        description="Интенты фразы из SemRush v4; пустой список — данных нет.",
        examples=[["commercial"]],
    )
    position_previous: int | None = Field(
        default=None,
        description="Прошлая позиция по фразе; null — данных нет.",
        examples=[9],
    )
    position_change: int | None = Field(
        default=None,
        description="Изменение позиции из данных провайдера; null — данных нет.",
        examples=[-2],
    )
    serp_features: list[str] = Field(
        default_factory=list,
        description="SERP-фичи фразы из SemRush v4; пустой список — данных нет.",
        examples=[["people_also_ask"]],
    )
    trends: list[int] = Field(
        default_factory=list,
        description="Динамика спроса за 12 месяцев по шкале 0–100.",
        examples=[[10, 20, 30]],
    )
    traffic: float | None = Field(
        default=None,
        description="Оценка органического трафика по фразе; null — данных нет.",
        examples=[150.0],
    )
    paa: bool | None = Field(
        default=None,
        description="Есть ли PAA среди SERP-фич фразы; null — данных нет.",
        examples=[True],
    )
    ai_overview: bool | None = Field(
        default=None,
        description="Есть ли AI Overview среди SERP-фич фразы; null — данных нет.",
        examples=[False],
    )


class MissedKeywordRead(BaseModel):
    """Пропущенная, хвостовая или разрывная ключевая фраза."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["seo аудит цена"],
    )
    volume: int | None = Field(
        description="Частотность фразы; null — источники не отдали значение.",
        examples=[320],
    )
    source: str = Field(
        description="Источник, из которого получена фраза.",
        examples=["keysso"],
    )
    covered_by: list[str] = Field(
        description="Домены, которые уже покрывают фразу нашими конкурентами.",
        examples=[["competitor.ru"]],
    )
    kind: Literal["missed", "tail", "gap"] = Field(
        description=(
            "Природа фразы: `missed` — есть у конкурентов, но не у нас, "
            "`tail` — хвостовая фраза из подсказок, `gap` — общая фраза без нашего покрытия."
        ),
        examples=["missed"],
    )
    difficulty: int | None = Field(
        default=None,
        description="Сложность фразы 0–100; null — источника нет.",
        examples=[48],
    )
    cpc: float | None = Field(
        default=None,
        description="Оценка стоимости клика; null — источника нет.",
        examples=[1.2],
    )
    competition: float | None = Field(
        default=None,
        description="Рекламная конкуренция от 0 до 1; null — источника нет.",
        examples=[0.42],
    )
    results: int | None = Field(
        default=None,
        description="Число результатов выдачи по фразе; null — источника нет.",
        examples=[125000000],
    )
    serp_intent: str | None = Field(
        default=None,
        description="Интент из SERP-подсказки провайдера; null — данных нет.",
        examples=["commercial"],
    )
    intents: list[str] = Field(
        default_factory=list,
        description="Интенты фразы из SemRush v4; пустой список — данных нет.",
        examples=[["commercial"]],
    )
    position_previous: int | None = Field(
        default=None,
        description="Прошлая позиция по фразе; null — данных нет.",
        examples=[9],
    )
    position_change: int | None = Field(
        default=None,
        description="Изменение позиции из данных провайдера; null — данных нет.",
        examples=[-2],
    )
    serp_features: list[str] = Field(
        default_factory=list,
        description="SERP-фичи фразы из SemRush v4; пустой список — данных нет.",
        examples=[["people_also_ask"]],
    )
    trends: list[int] = Field(
        default_factory=list,
        description="Динамика спроса за 12 месяцев по шкале 0–100.",
        examples=[[10, 20, 30]],
    )
    traffic: float | None = Field(
        default=None,
        description="Оценка органического трафика по фразе; null — данных нет.",
        examples=[150.0],
    )
    paa: bool | None = Field(
        default=None,
        description="Есть ли PAA среди SERP-фич фразы; null — данных нет.",
        examples=[True],
    )
    ai_overview: bool | None = Field(
        default=None,
        description="Есть ли AI Overview среди SERP-фич фразы; null — данных нет.",
        examples=[False],
    )


class RelatedRead(BaseModel):
    """Сопутствующий поисковый спрос, собранный из всех источников."""

    questions: list[str] = Field(
        default_factory=list,
        description="Вопросы из блоков «Люди также спрашивают» и question-фраз.",
        examples=[["сколько стоит seo аудит"]],
    )
    searches: list[str] = Field(
        default_factory=list,
        description="Похожие запросы из блока связанных поисков.",
        examples=[["seo аудит бесплатно"]],
    )
    suggestions: list[str] = Field(
        default_factory=list,
        description="Подсказки автодополнения поиска.",
        examples=[["seo аудит сайта"]],
    )
    questions_source: str | None = Field(
        default=None,
        description="Откуда взяты вопросы: `semrush` — отчёт SemRush, "
        "`keysso` — вопросные фразы из похожих запросов Keys.so; null — вопросов нет.",
        examples=["keysso"],
    )


class DegradedSourceRead(BaseModel):
    """Источник, данных которого в снимке нет."""

    source: str = Field(description="Источник данных.", examples=["semrush"])
    status: str = Field(description="Итог источника: `error`, `partial` или `disabled`.", examples=["error"])
    code: str | None = Field(
        default=None,
        description="Код причины: `auth_failed`, `quota_exceeded`, `spend_limit`, `cooldown`.",
        examples=["auth_failed"],
    )
    error: str | None = Field(default=None, description="Текст ошибки источника.")
    lost_metrics: list[str] = Field(
        default_factory=list,
        description="Метрики, которых не хватает из-за этого источника.",
        examples=[["kd", "traffic", "questions"]],
    )


class DegradationRead(BaseModel):
    """Деградация снимка: недоступные источники и потерянные метрики."""

    degraded: bool = Field(default=False, description="true — анализ построен на неполных данных.")
    sources: list[DegradedSourceRead] = Field(
        default_factory=list,
        description="Недоступные источники с причинами и потерянными метриками.",
    )
    lost_metrics: list[str] = Field(
        default_factory=list,
        description="Объединённый список потерянных метрик.",
        examples=[["kd", "traffic", "questions"]],
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Пояснения для человека: что именно недоступно и почему.",
    )


class CompetitorInsightRead(BaseModel):
    """Сохранённый вывод модели по одному конкуренту."""

    domain: str = Field(
        description="Домен конкурента.",
        examples=["competitor.ru"],
    )
    take: str | None = Field(
        default=None,
        description="Что взять у конкурента; null — модель не указала.",
        examples=["Структура кейсов с цифрами"],
    )
    avoid: str | None = Field(
        default=None,
        description="Чего избегать, повторяя конкурента; null — модель не указала.",
        examples=["Перегруженное меню"],
    )
    strengths: str = Field(
        description="Сильные стороны страницы конкурента.",
        examples=["Подробные кейсы"],
    )
    weaknesses: str = Field(
        description="Слабые стороны страницы конкурента.",
        examples=["Нет цен"],
    )
    title_suggestion: str | None = Field(
        default=None,
        description="Предложение по title от модели; null — предложения нет.",
        examples=["SEO-аудит: этапы и стоимость"],
    )
    description_suggestion: str | None = Field(
        default=None,
        description="Предложение по meta description от модели; null — предложения нет.",
        examples=["Разбираем этапы SEO-аудита."],
    )


class RecommendationRead(BaseModel):
    """Сохранённая рекомендация модели."""

    id: int = Field(
        description="Идентификатор рекомендации.",
        examples=[15],
    )
    status: RecommendationStatus = Field(
        description="Итог запроса рекомендации: успех или ошибка.",
        examples=["success"],
    )
    model: str = Field(
        description="Идентификатор модели, сгенерировавшей рекомендацию.",
        examples=["deepseek-v4.1-flash"],
    )
    error: str | None = Field(
        description="Текст ошибки, если рекомендацию не удалось получить; иначе null.",
        examples=["unavailable HTTP 529: OpenCode Go недоступен (HTTP 529)"],
    )
    error_code: str | None = Field(
        default=None,
        description="Код ошибки рекомендации: auth_failed, forbidden, quota_exceeded, unavailable, "
        "invalid_response, model_not_found, not_configured; null — успех или старые записи.",
        examples=["model_not_found"],
    )
    title: str | None = Field(
        default=None,
        description="Рекомендуемый title страницы; null — рекомендации нет.",
        examples=["SEO-аудит сайта: этапы и стоимость"],
    )
    description: str | None = Field(
        default=None,
        description="Рекомендуемое meta description страницы; null — рекомендации нет.",
        examples=["Пошаговый разбор SEO-аудита."],
    )
    h1: str | None = Field(
        default=None,
        description="Рекомендуемый заголовок H1; null — рекомендации нет.",
        examples=["SEO-аудит сайта"],
    )
    summary: str | None = Field(
        default=None,
        description="Краткое резюме рекомендации; null — резюме нет.",
        examples=["Ставка на прозрачный процесс и сроки."],
    )
    content_plan: dict[str, Any] | None = Field(
        default=None,
        description="Контент-план страницы: заголовок, разделы и слова для охвата темы.",
        examples=[{"h1": "SEO-аудит сайта", "sections": [{"h2": "Этапы", "points": ["Аудит"]}]}],
    )
    competitor_insights: list[CompetitorInsightRead] = Field(
        default_factory=list,
        description="Выводы по конкурентам, на которых опирается рекомендация.",
    )
    keyword_strategy: KeywordStrategy | None = Field(
        default=None,
        description="Ключевая стратегия по данным анализа; null — модель её не вернула.",
    )
    cluster_plan: list[ClusterPlanItem] = Field(
        default_factory=list,
        description="План страниц по кластерам анализа.",
    )
    quick_wins: list[str] = Field(
        default_factory=list,
        description="Быстрые улучшения, которые можно внести первыми.",
    )
    opportunity_plan: list[OpportunityPlanItem] = Field(
        default_factory=list,
        description="Распределение свободного спроса по кластерам или новым страницам.",
    )
    created_at: datetime = Field(
        description="Момент создания рекомендации в UTC.",
        examples=["2026-12-01T09:16:00Z"],
    )


class RetryRunRequest(BaseModel):
    """Необязательные параметры повторного запуска."""

    force_refresh: bool | None = Field(
        default=None,
        description="Игнорировать сохранённые данные источников при повторе; null — как в исходном запуске.",
        examples=[True],
    )


class RunDetail(RunSummary):
    """Полный результат запуска со снимком и последней рекомендацией."""

    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Параметры съёма: поисковик, регион, устройство, язык и текст запроса.",
        examples=[{"engine": "google", "device": "desktop", "language": "ru", "query": "seo аудит"}],
    )
    source_statuses: dict[str, SourceStatusRead] = Field(
        default_factory=dict,
        description="Итоги по источникам данных с ключами `serpapi`, `keysso`, `semrush`, `llm`.",
    )
    degradation: DegradationRead = Field(
        default_factory=DegradationRead,
        description="Каких источников не хватает в снимке и какие метрики потеряны вместе с ними.",
    )
    serp: list[SerpRowRead] = Field(
        default_factory=list,
        description="Снятая органическая выдача по запросу.",
    )
    competitors_analysis: list[CompetitorAnalysisRead] = Field(
        default_factory=list,
        description="Анализ страниц конкурентов проекта.",
    )
    keywords: list[KeywordUnionRead] = Field(
        default_factory=list,
        description="Объединение ключевых фраз по всем проанализированным доменам.",
    )
    missed_keywords: list[MissedKeywordRead] = Field(
        default_factory=list,
        description="Пропущенные и хвостовые фразы, которых нет у продвигаемого сайта.",
    )
    related: RelatedRead = Field(
        default_factory=RelatedRead,
        description="Сопутствующий поисковый спрос: вопросы, похожие запросы, подсказки.",
    )
    own: CompetitorAnalysisRead | None = Field(
        default=None,
        description="Анализ продвигаемого сайта; null — домен не задан или не найден в выдаче.",
    )
    recommendation: RecommendationRead | None = Field(
        default=None,
        description="Последняя рекомендация по запуску; null — рекомендация ещё не собрана.",
    )
    recommendations_count: int = Field(
        default=0,
        description="Сколько рекомендаций собрано по этому запуску.",
        examples=[1],
    )
