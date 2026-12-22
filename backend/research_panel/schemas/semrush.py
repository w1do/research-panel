from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SemrushSource = Literal["semrush", "stored"]


class KeywordMetricsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_ids: list[int] | None = Field(
        default=None,
        max_length=200,
        description="Идентификаторы запросов проекта; null — взять все запросы или переданные keywords.",
        examples=[[1, 2]],
    )
    keywords: list[str] | None = Field(
        default=None,
        max_length=200,
        description="Явный список ключей; null — только запросы проекта.",
        examples=[["пластиковые окна", "монтаж окон"]],
    )
    month: str | None = Field(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Месяц в формате YYYY-MM; null — текущий месяц UTC.",
        examples=["2026-12"],
    )
    refresh: bool = Field(
        default=False,
        description="true — обойти сохранённые данные и запросить SemRush заново.",
        examples=[False],
    )
    dry_run: bool = Field(
        default=False,
        description="true — оценить число запросов и units без обращения к SemRush.",
        examples=[False],
    )


class KeywordMetricRead(BaseModel):
    keyword: str = Field(description="Ключевая фраза.", examples=["пластиковые окна"])
    month: str | None = Field(
        default=None,
        description="Месяц данных в формате YYYY-MM; null — не указан.",
        examples=["2026-12"],
    )
    search_volume: int | None = Field(
        default=None,
        description="Частотность в месяц; null — данных нет.",
        examples=[18100],
    )
    cpc: float | None = Field(
        default=None,
        description="Оценка стоимости клика в долларах США; null — данных нет.",
        examples=[0.87],
    )
    keyword_difficulty: int | None = Field(
        default=None,
        description="Сложность продвижения 0–100; null — данных нет.",
        examples=[47],
    )
    competitive_density: float | None = Field(
        default=None,
        description="Плотность рекламной конкуренции от 0 до 1; null — данных нет.",
        examples=[0.97],
    )
    intents: list[str] = Field(
        default_factory=list,
        description="Интенты ключа в нижнем регистре; пустой список — данных нет.",
        examples=[["commercial", "informational"]],
    )
    trends: list[int] = Field(
        default_factory=list,
        description="Динамика спроса за 12 месяцев по шкале 0–100.",
        examples=[[82, 78, 85, 90, 88, 92, 95, 100, 96, 91, 87, 84]],
    )
    serp_features: list[str] = Field(
        default_factory=list,
        description="Коды SERP-фич ключа в нижнем регистре; пустой список — данных нет.",
        examples=[["sitelinks", "people_also_ask", "ai_overview"]],
    )


class KeywordMetricsRead(BaseModel):
    items: list[KeywordMetricRead] = Field(
        default_factory=list,
        description="Метрики ключей; в dry_run список пуст.",
    )
    missing: list[str] = Field(
        default_factory=list,
        description="Запрошенные ключи, по которым метрик нет.",
        examples=[["редкий запрос"]],
    )
    requests: int = Field(
        description="Число запросов к SemRush (в dry_run — планируемое).",
        examples=[2],
    )
    dry_run: bool = Field(description="true — провайдер не вызывался.", examples=[False])
    estimated_units: float = Field(
        description="Оценка расхода units по ставке операции и числу запросов.",
        examples=[40.0],
    )
    fetched_at: datetime | None = Field(
        default=None,
        description="Момент получения данных в UTC; null — данных не было.",
    )
    source: SemrushSource = Field(
        description="Откуда данные: `semrush` — запрос к провайдеру, `stored` — сохранённые строки.",
        examples=["semrush"],
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Предупреждения частичного выполнения.",
        examples=[[]],
    )
    total: int | None = Field(
        default=None,
        description="Общее число запрошенных ключей.",
        examples=[2],
    )


class DomainMetricRead(BaseModel):
    month: str = Field(description="Месяц в формате YYYY-MM.", examples=["2026-12"])
    rank: int | None = Field(default=None, description="Рейтинг домена; null — данных нет.", examples=[12])
    organic_positions: int | None = Field(
        default=None,
        description="Число органических позиций домена; null — данных нет.",
        examples=[4500],
    )
    organic_traffic: int | None = Field(
        default=None,
        description="Органический трафик домена; null — данных нет.",
        examples=[120000],
    )
    positions_top3: int | None = Field(
        default=None,
        description="Число ключей в позициях 1–3; null — данных нет.",
        examples=[120],
    )
    positions_top4_10: int | None = Field(
        default=None,
        description="Число ключей в позициях 4–10; null — данных нет.",
        examples=[450],
    )
    positions_top11_20: int | None = Field(
        default=None,
        description="Число ключей в позициях 11–20; null — данных нет.",
        examples=[600],
    )
    new_keywords: int | None = Field(
        default=None,
        description="Число новых ключей за месяц; null — данных нет.",
        examples=[80],
    )
    lost_keywords: int | None = Field(
        default=None,
        description="Число потерянных ключей за месяц; null — данных нет.",
        examples=[30],
    )
    branded_traffic: int | None = Field(
        default=None,
        description="Брендовый органический трафик; null — данных нет.",
        examples=[15000],
    )


class DomainOverviewRead(BaseModel):
    domain: str = Field(description="Нормализованный домен.", examples=["competitor.ru"])
    latest: DomainMetricRead | None = Field(
        default=None,
        description="Последняя доступная месячная метрика; null — данных нет.",
    )
    history: list[DomainMetricRead] = Field(
        default_factory=list,
        description="Месячные метрики по возрастанию месяца.",
    )
    fetched_at: datetime | None = Field(
        default=None,
        description="Момент получения данных в UTC; null — данных не было.",
    )
    source: SemrushSource = Field(
        description="Откуда данные: `semrush` — запрос к провайдеру, `stored` — сохранённые строки.",
        examples=["stored"],
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Предупреждения частичного выполнения.",
        examples=[[]],
    )
    total: int | None = Field(
        default=None,
        description="Общее число строк по метаданным провайдера; null — метаданных нет.",
        examples=[None],
    )


class DomainBacklinksRead(BaseModel):
    domain: str = Field(description="Нормализованный домен.", examples=["competitor.ru"])
    score: float | None = Field(
        default=None,
        description="Авторитет домена 0–100; null — данных нет.",
        examples=[42.5],
    )
    backlinks_count: int | None = Field(
        default=None,
        description="Число обратных ссылок; null — данных нет.",
        examples=[1200],
    )
    domains_count: int | None = Field(
        default=None,
        description="Число ссылающихся доменов; null — данных нет.",
        examples=[150],
    )
    follows: int | None = Field(
        default=None,
        description="Число ссылок с follow; null — данных нет.",
        examples=[900],
    )
    nofollows: int | None = Field(
        default=None,
        description="Число ссылок с nofollow; null — данных нет.",
        examples=[300],
    )
    new_backlinks: int | None = Field(
        default=None,
        description="Число новых ссылок; null — данных нет.",
        examples=[45],
    )
    lost_backlinks: int | None = Field(
        default=None,
        description="Число потерянных ссылок; null — данных нет.",
        examples=[10],
    )
    fetched_at: datetime | None = Field(
        default=None,
        description="Момент получения данных в UTC; null — данных не было.",
    )
    source: SemrushSource = Field(
        description="Откуда данные: `semrush` — запрос к провайдеру, `stored` — сохранённые строки.",
        examples=["semrush"],
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Предупреждения частичного выполнения.",
        examples=[[]],
    )


class SerpResultRead(BaseModel):
    position: int = Field(description="Позиция в выдаче.", examples=[1])
    domain: str = Field(description="Домен результата.", examples=["competitor.ru"])
    url: str | None = Field(
        default=None,
        description="URL результата; null — неизвестен.",
        examples=["https://competitor.ru/okna"],
    )
    traffic: int | None = Field(
        default=None,
        description="Оценка трафика результата; null — данных нет.",
        examples=[2500],
    )
    keyword_serp_features: list[str] = Field(
        default_factory=list,
        description="SERP-фичи ключа в нижнем регистре.",
        examples=[["people_also_ask"]],
    )
    serp_feature: str | None = Field(
        default=None,
        description="Код SERP-фичи самой строки; null — строка не фича.",
        examples=[None],
    )


class SerpFeaturesRead(BaseModel):
    keyword: str = Field(description="Ключевая фраза.", examples=["пластиковые окна"])
    month: str | None = Field(
        default=None,
        description="Месяц данных в формате YYYY-MM; null — не указан.",
        examples=["2026-12"],
    )
    results: list[SerpResultRead] = Field(
        default_factory=list,
        description="Органические результаты выдачи по возрастанию позиции.",
    )
    paa_present: bool = Field(
        description="Есть ли PAA среди SERP-фич ключа.",
        examples=[True],
    )
    ai_overview_present: bool = Field(
        description="Есть ли AI Overview среди SERP-фич ключа.",
        examples=[False],
    )
    fetched_at: datetime | None = Field(
        default=None,
        description="Момент получения данных в UTC; null — данных не было.",
    )
    source: SemrushSource = Field(
        description="Откуда данные: `semrush` — запрос к провайдеру, `stored` — сохранённые строки.",
        examples=["semrush"],
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Предупреждения частичного выполнения.",
        examples=[[]],
    )
    total: int | None = Field(
        default=None,
        description="Общее число строк по метаданным провайдера; null — метаданных нет.",
        examples=[None],
    )
