"""Content brief contracts built from a run analysis."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from research_panel.schemas.analysis import Intent, PageType

BriefStatus = Literal["pending", "success", "error"]


class ContentBriefCreate(BaseModel):
    """Parameters for a new content brief."""

    model_config = ConfigDict(extra="forbid")

    cluster_id: str | None = Field(
        default=None,
        max_length=64,
        description="Идентификатор кластера из анализа запуска; null — выбрать первый кластер.",
        examples=["cluster-1"],
    )
    keyword: str | None = Field(
        default=None,
        max_length=300,
        description="Целевой ключ; null — взять главный ключ кластера.",
        examples=["пластиковые окна под ключ"],
    )
    page_type: PageType | None = Field(
        default=None,
        description="Тип страницы; null — тип из кластера анализа.",
        examples=["service"],
    )
    model: str | None = Field(
        default=None,
        max_length=120,
        description="Модель LLM; null — модель из настроек LLM.",
        examples=["deepseek/deepseek-v4.1-flash-1017"],
    )
    target_url: str | None = Field(
        default=None,
        max_length=2000,
        description="Адрес существующей страницы проекта для контекста брифа; null — страница не указана.",
        examples=["https://example.ru/uslugi/plastikovye-okna"],
    )

    @field_validator("target_url")
    @classmethod
    def _normalize_target_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip()
        if not candidate:
            return None
        if len(candidate) > 2000:
            message = "URL длиннее 2000 символов"
            raise ValueError(message)
        parts = urlsplit(candidate)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            message = "Нужен абсолютный URL http(s)"
            raise ValueError(message)
        return candidate


class BriefOutlineItem(BaseModel):
    """Раздел контент-брифа."""

    h2: str = Field(description="Заголовок раздела.", examples=["Что входит в монтаж"])
    h3: list[str] = Field(default_factory=list, description="Подзаголовки раздела.")
    key_points: list[str] = Field(default_factory=list, description="Тезисы раздела.")
    keywords_to_use: list[str] = Field(default_factory=list, description="Ключи для раздела.")
    word_count: int = Field(default=0, ge=0, description="Ориентировочный объём раздела.")


class BriefFaqItem(BaseModel):
    """Вопрос и подсказка для FAQ."""

    question: str = Field(description="Вопрос пользователя.")
    answer_hint: str = Field(description="Подсказка для ответа.")


class BriefCompetitor(BaseModel):
    """Разбор страницы конкурента в брифе."""

    domain: str = Field(description="Домен конкурента.")
    position: int | None = Field(default=None, description="Позиция в выдаче; null — неизвестна.")
    covers: str = Field(default="", description="Что покрывает конкурент.")
    weaknesses: str = Field(default="", description="Слабые места конкурента.")
    improvement: str = Field(default="", description="Что сделать лучше.")


class BriefInternalLink(BaseModel):
    """Внутренняя ссылка в брифе."""

    anchor: str = Field(description="Текст анкора.")
    target_hint: str = Field(description="Куда вести ссылку.")


class BriefPayload(BaseModel):
    """Структурированный контент-бриф по кластеру."""

    target_keyword: str = Field(
        description="Главный ключ страницы.",
        examples=["пластиковые окна"],
    )
    secondary_keywords: list[str] = Field(
        default_factory=list,
        description="Второстепенные ключи той же страницы.",
        examples=[["окна пвх", "пластиковые окна цена"]],
    )
    long_tail_keywords: list[str] = Field(
        default_factory=list,
        description="Длиннохвостые ключи той же страницы.",
        examples=[["пластиковые окна под ключ"]],
    )
    search_intent: Intent = Field(
        description="Поисковый интент.",
        examples=["commercial"],
    )
    search_intent_reason: str = Field(
        description="Почему выбран такой интент.",
        examples=["Пользователь сравнивает подрядчиков и цены."],
    )
    page_type: PageType = Field(
        description="Тип страницы.",
        examples=["service"],
    )
    url_slug: str = Field(
        description="Рекомендуемый слаг URL.",
        examples=["/uslugi/plastikovye-okna"],
    )
    meta_title: str = Field(
        max_length=60,
        description="Title до 60 символов.",
        examples=["Пластиковые окна под ключ: цены и монтаж"],
    )
    meta_description: str = Field(
        max_length=160,
        description="Description до 160 символов.",
        examples=["Установка пластиковых окон под ключ: замер, монтаж и гарантия."],
    )
    h1: str = Field(
        description="Заголовок H1.",
        examples=["Пластиковые окна под ключ"],
    )
    outline: list[BriefOutlineItem] = Field(
        default_factory=list,
        description="Структура страницы по разделам.",
    )
    total_word_count: int = Field(
        ge=100,
        description="Общий объём текста.",
        examples=[1800],
    )
    total_word_count_reason: str = Field(
        description="Обоснование объёма.",
        examples=["Средняя длина страниц топа — 1700–2000 слов."],
    )
    entities_and_topics: list[str] = Field(
        default_factory=list,
        description="Сущности и темы для смыслового охвата.",
        examples=[["ПВХ", "стеклопакет", "монтаж"]],
    )
    faq: list[BriefFaqItem] = Field(
        default_factory=list,
        description="Вопросы и подсказки для блока FAQ.",
    )
    competitor_analysis: list[BriefCompetitor] = Field(
        default_factory=list,
        description="Разбор страниц конкурентов.",
    )
    differentiation: list[str] = Field(
        default_factory=list,
        description="Способы обойти топ-10.",
        examples=[["Показать калькулятор и сроки монтажа"]],
    )
    internal_links: list[BriefInternalLink] = Field(
        default_factory=list,
        description="Внутренние ссылки страницы.",
    )
    media_and_elements: list[str] = Field(
        default_factory=list,
        description="Медиа и интерактивные элементы.",
        examples=[["Таблица цен", "Калькулятор"]],
    )
    eeat_signals: list[str] = Field(
        default_factory=list,
        description="Сигналы опыта, экспертности и доверия.",
        examples=[["Сертификаты монтажников", "Примеры работ"]],
    )
    schema_markup: list[str] = Field(
        default_factory=list,
        description="Рекомендуемая разметка Schema.org.",
        examples=[["Service", "FAQPage"]],
    )
    checklist: list[str] = Field(
        default_factory=list,
        description="Чек-лист перед публикацией.",
        examples=[["Проверить title", "Добавить FAQ"]],
    )


class ContentBriefRead(BaseModel):
    """Stored content brief."""

    id: int = Field(description="Идентификатор брифа.", examples=[3])
    run_id: int = Field(description="Идентификатор запуска.", examples=[42])
    project_id: int = Field(description="Идентификатор проекта.", examples=[1])
    cluster_id: str | None = Field(
        description="Кластер анализа; null — бриф по отдельному ключу.",
        examples=["cluster-1"],
    )
    target_keyword: str = Field(description="Целевой ключ брифа.")
    page_type: PageType = Field(description="Тип страницы.")
    model: str = Field(description="Модель, сгенерировавшая бриф.")
    status: BriefStatus = Field(description="Статус: pending, success или error.")
    error: str | None = Field(default=None, description="Текст ошибки; null — успех.")
    error_code: str | None = Field(default=None, description="Код ошибки; null — успех.")
    payload: BriefPayload | None = Field(
        default=None,
        description="Payload брифа по схеме BriefPayload; null — ещё не готов или ошибка.",
    )
    created_at: datetime = Field(description="Момент создания в UTC.")
