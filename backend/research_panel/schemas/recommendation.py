"""Validated LLM recommendation payload."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ContentSection(BaseModel):
    """Раздел контент-плана."""

    h2: str = Field(
        description="Заголовок второго уровня для раздела.",
        examples=["Что входит в SEO-аудит"],
    )
    points: list[str] = Field(
        default_factory=list,
        description="Тезисы раздела.",
        examples=[["Проверка технических ошибок", "Анализ семантики"]],
    )


class ContentPlan(BaseModel):
    """Контент-план, предложенный моделью."""

    h1: str = Field(
        description="Заголовок первого уровня для страницы.",
        examples=["SEO-аудит сайта: что проверяют и зачем"],
    )
    sections: list[ContentSection] = Field(
        min_length=3,
        description="Разделы контент-плана; модель обязана вернуть минимум три.",
    )
    lsi: list[str] = Field(
        default_factory=list,
        description="Слова для смыслового охвата темы.",
        examples=[["семантика", "технический аудит"]],
    )
    notes: str | None = Field(
        default=None,
        description="Произвольные замечания модели к плану.",
        examples=["Добавить блок с ценами"],
    )


class CompetitorInsight(BaseModel):
    """Вывод модели по странице конкурента."""

    domain: str = Field(
        description="Домен конкурента, к которому относится вывод.",
        examples=["competitor.ru"],
    )
    strengths: str = Field(
        description="Сильные стороны страницы конкурента.",
        examples=["Подробный разбор кейсов"],
    )
    weaknesses: str = Field(
        description="Слабые стороны страницы конкурента.",
        examples=["Нет цен и сроков"],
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
    title_suggestion: str | None = Field(
        default=None,
        description="Предлагаемый title, если модель его сформулировала.",
        examples=["SEO-аудит: этапы и стоимость"],
    )
    description_suggestion: str | None = Field(
        default=None,
        description="Предлагаемое meta description, если модель его сформулировала.",
        examples=["Разбираем этапы SEO-аудита и что в него входит."],
    )


class ExcludedKeyword(BaseModel):
    """Ключ, который не стоит таргетировать, и причина."""

    keyword: str = Field(description="Ключ.", examples=["пластиковые окна бесплатно"])
    reason: str = Field(description="Почему ключ исключён.", examples=["Нецелевой информационный запрос."])


class KeywordStrategy(BaseModel):
    """Распределение ключей по будущим страницам."""

    primary: str = Field(
        description="Главный ключ рекомендации.",
        examples=["пластиковые окна"],
    )
    secondary: list[str] = Field(
        default_factory=list,
        description="Второстепенные ключи для той же страницы.",
    )
    long_tail: list[str] = Field(
        default_factory=list,
        description="Длиннохвостые ключи для той же страницы.",
    )
    excluded: list[ExcludedKeyword] = Field(
        default_factory=list,
        description="Ключи, которые не стоит брать, с причиной.",
    )


class ClusterPlanItem(BaseModel):
    """План отдельной страницы по кластеру."""

    cluster_id: str = Field(
        description="Идентификатор кластера из детерминированного анализа.",
        examples=["cluster-1"],
    )
    page_type: str = Field(
        description="Тип страницы для кластера.",
        examples=["service"],
    )
    target_url_hint: str = Field(
        description="Подсказка по URL будущей страницы.",
        examples=["/uslugi/plastikovye-okna"],
    )
    priority: str = Field(
        description="Приоритет страницы: high, medium или low.",
        examples=["high"],
    )
    rationale: str = Field(
        description="Короткое обоснование выбора страницы.",
        examples=["Кластер покрывает 40% спроса и не имеет отдельной страницы."],
    )


class OpportunityPlanItem(BaseModel):
    """Распределение свободного спроса по страницам."""

    keyword: str = Field(
        description="Ключ из блока свободного спроса.",
        examples=["ии агенты для маркетплейсов"],
    )
    volume: int | None = Field(
        default=None,
        description="Частотность ключа; null — источники не дали.",
        examples=[1200],
    )
    difficulty: int | None = Field(
        default=None,
        description="Сложность продвижения 0–100; null — Kd неизвестен.",
        examples=[31],
    )
    action: Literal["new_page", "extend_page", "faq_block", "skip"] = Field(
        description="Что сделать: новая страница, расширить существующую, блок FAQ или пропустить.",
        examples=["new_page"],
    )
    target_cluster_id: str | None = Field(
        default=None,
        description="Существующий cluster_id анализа или null для новой страницы.",
        examples=["cluster-2"],
    )
    rationale: str = Field(
        description="Короткое обоснование решения.",
        examples=["Спрос есть, но ни один конкурент не покрывает фразу."],
    )


class RecommendationPayload(BaseModel):
    """Структурированная рекомендация, которую возвращает модель."""

    title: str = Field(
        description="Рекомендуемый title страницы.",
        examples=["SEO-аудит сайта: этапы, сроки и стоимость"],
    )
    description: str = Field(
        description="Рекомендуемое meta description страницы.",
        examples=["Пошаговый разбор SEO-аудита: что проверяем и как исправляем."],
    )
    h1: str = Field(
        description="Рекомендуемый заголовок первого уровня.",
        examples=["SEO-аудит сайта"],
    )
    summary: str = Field(
        description="Краткое резюме рекомендации для карточки.",
        examples=["Ставка на прозрачный процесс и сроки."],
    )
    content_plan: ContentPlan = Field(description="План структуры страницы.")
    competitor_insights: list[CompetitorInsight] = Field(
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
