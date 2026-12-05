"""Monitoring overview, series and diff contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from research_panel.schemas.run import RunSummary


class DiffSummary(BaseModel):
    """Счётчики изменений между двумя снимками."""

    improved: int = Field(
        default=0,
        description="Сколько позиций улучшилось.",
        examples=[3],
    )
    declined: int = Field(
        default=0,
        description="Сколько позиций ухудшилось.",
        examples=[1],
    )
    unchanged: int = Field(
        default=0,
        description="Сколько позиций не изменилось.",
        examples=[6],
    )
    entered: int = Field(
        default=0,
        description="Сколько доменов вошло в снятую выдачу.",
        examples=[2],
    )
    left: int = Field(
        default=0,
        description="Сколько доменов выпало из снятой выдачи.",
        examples=[0],
    )
    meta_changed: int = Field(
        default=0,
        description="Сколько метатегов изменилось у отслеживаемых страниц.",
        examples=[1],
    )
    new_keywords: int = Field(
        default=0,
        description="Сколько ключевых фраз появилось у домена.",
        examples=[12],
    )
    lost_keywords: int = Field(
        default=0,
        description="Сколько ключевых фраз потеряно доменом.",
        examples=[4],
    )


class PositionDiff(BaseModel):
    """Изменение позиции одного домена."""

    domain: str = Field(
        description="Домен, по которому считается изменение.",
        examples=["competitor.ru"],
    )
    url: str | None = Field(
        default=None,
        description="Страница домена в текущем снимке; null — домена нет в выдаче.",
        examples=["https://competitor.ru/seo"],
    )
    before: int | None = Field(
        default=None,
        description="Позиция в предыдущем снимке; null — домена не было в выдаче.",
        examples=[4],
    )
    after: int | None = Field(
        default=None,
        description="Позиция в текущем снимке; null — домен выпал из выдачи.",
        examples=[2],
    )
    delta: int | None = Field(
        default=None,
        description="Разница позиций: отрицательное значение — рост вверх; null — сравнить нечего.",
        examples=[-2],
    )
    is_own: bool = Field(
        default=False,
        description="Относится ли домен к продвигаемому сайту проекта.",
        examples=[False],
    )
    is_competitor: bool = Field(
        default=False,
        description="Относится ли домен к реестру конкурентов проекта.",
        examples=[True],
    )


class SerpDiffItem(BaseModel):
    """Строка выдачи, появившаяся или исчезнувшая между снимками."""

    domain: str = Field(
        description="Домен строки.",
        examples=["newcomer.ru"],
    )
    url: str | None = Field(
        default=None,
        description="Ссылка на страницу; null — ссылка неизвестна.",
        examples=["https://newcomer.ru/seo"],
    )
    position: int | None = Field(
        default=None,
        description="Позиция в снимке, где строка присутствует; null — позиция неизвестна.",
        examples=[9],
    )
    title: str | None = Field(
        default=None,
        description="Заголовок страницы в выдаче; null — заголовок не снят.",
        examples=["SEO-аудит для малого бизнеса"],
    )


class MetaChange(BaseModel):
    """Изменённый метатег отслеживаемой страницы."""

    domain: str = Field(
        description="Домен страницы.",
        examples=["competitor.ru"],
    )
    url: str | None = Field(
        default=None,
        description="Страница, у которой изменился метатег; null — страница неизвестна.",
        examples=["https://competitor.ru/seo"],
    )
    field: Literal["title", "description", "h1"] = Field(
        description="Изменившийся метатег: title, description или h1.",
        examples=["title"],
    )
    before: str | None = Field(
        default=None,
        description="Значение метатега в предыдущем снимке; null — метатега не было.",
        examples=["SEO-аудит сайта"],
    )
    after: str | None = Field(
        default=None,
        description="Значение метатега в текущем снимке; null — метатег удалён.",
        examples=["SEO-аудит сайта: этапы и стоимость"],
    )


class KeywordDiff(BaseModel):
    """Появившаяся или потерянная ключевая фраза."""

    keyword: str = Field(
        description="Текст ключевой фразы.",
        examples=["seo аудит цена"],
    )
    domain: str | None = Field(
        default=None,
        description="Домен, у которого изменилось покрытие фразы; null — домен неизвестен.",
        examples=["competitor.ru"],
    )
    volume: int | None = Field(
        default=None,
        description="Частотность фразы; null — источники не отдали значение.",
        examples=[320],
    )
    position: int | None = Field(
        default=None,
        description="Позиция домена по фразе; null — позиция неизвестна.",
        examples=[7],
    )


class MonitoringDiffPayload(BaseModel):
    """Тело диффа, которое хранится в ``snapshots.diff``."""

    baseline: bool = Field(
        default=False,
        description="Первый снимок серии: сравнивать не с чем.",
        examples=[False],
    )
    has_changes: bool = Field(
        default=False,
        description="Есть ли в диффе хотя бы одно изменение.",
        examples=[True],
    )
    summary: DiffSummary = Field(
        default_factory=DiffSummary,
        description="Счётчики изменений.",
    )
    positions: list[PositionDiff] = Field(
        default_factory=list,
        description="Изменения позиций по доменам.",
    )
    serp_entered: list[SerpDiffItem] = Field(
        default_factory=list,
        description="Строки, вошедшие в выдачу.",
    )
    serp_left: list[SerpDiffItem] = Field(
        default_factory=list,
        description="Строки, выпавшие из выдачи.",
    )
    meta_changes: list[MetaChange] = Field(
        default_factory=list,
        description="Изменения метатегов отслеживаемых страниц.",
    )
    new_keywords: list[KeywordDiff] = Field(
        default_factory=list,
        description="Появившиеся ключевые фразы.",
    )
    lost_keywords: list[KeywordDiff] = Field(
        default_factory=list,
        description="Потерянные ключевые фразы.",
    )


class MonitoringDiffRead(MonitoringDiffPayload):
    """Дифф снимков вместе с метаданными запуска."""

    run_id: int = Field(
        description="Идентификатор запуска, к которому относится текущий снимок.",
        examples=[42],
    )
    previous_run_id: int | None = Field(
        default=None,
        description="Идентификатор запуска предыдущего снимка; null — снимок первый.",
        examples=[41],
    )
    query_id: int | None = Field(
        default=None,
        description="Идентификатор ключевого запроса; null — запрос задавался текстом.",
        examples=[7],
    )
    query: str | None = Field(
        default=None,
        description="Текст запроса, по которому снята выдача.",
        examples=["seo аудит"],
    )
    created_at: datetime = Field(
        description="Момент создания текущего снимка в UTC.",
        examples=["2026-12-02T09:15:00Z"],
    )
    previous_created_at: datetime | None = Field(
        default=None,
        description="Момент создания предыдущего снимка в UTC; null — снимок первый.",
        examples=["2026-12-01T09:15:00Z"],
    )


class MonitoringQueryOverview(BaseModel):
    """Состояние мониторинга одного ключевого запроса."""

    query_id: int = Field(
        description="Идентификатор ключевого запроса.",
        examples=[7],
    )
    text: str = Field(
        description="Текст ключевого запроса.",
        examples=["seo аудит"],
    )
    is_main: bool = Field(
        description="Основной ли это запрос проекта.",
        examples=[True],
    )
    last_run: RunSummary | None = Field(
        default=None,
        description="Последний запуск по запросу; null — запусков не было.",
    )
    own_position: int | None = Field(
        default=None,
        description="Текущая позиция продвигаемого сайта по запросу; null — сайта нет в выдаче.",
        examples=[5],
    )
    own_position_delta: int | None = Field(
        default=None,
        description="Изменение позиции с прошлого снимка; null — сравнивать не с чем.",
        examples=[-1],
    )
    summary: DiffSummary | None = Field(
        default=None,
        description="Счётчики последнего диффа по запросу; null — диффа нет.",
    )


class MonitoringOverview(BaseModel):
    """Состояние мониторинга проекта."""

    project_id: int = Field(
        description="Идентификатор проекта.",
        examples=[1],
    )
    enabled: bool = Field(
        description="Включён ли плановый мониторинг проекта.",
        examples=[True],
    )
    schedule: str = Field(
        description="Расписание плановых запусков в формате cron.",
        examples=["0 6 * * *"],
    )
    timezone: str = Field(
        description="Часовой пояс расписания.",
        examples=["Europe/Moscow"],
    )
    next_run_at: datetime | None = Field(
        default=None,
        description="Момент следующего планового запуска в UTC; null — мониторинг выключен.",
        examples=["2026-12-04T03:00:00Z"],
    )
    last_run_at: datetime | None = Field(
        default=None,
        description="Момент последнего запуска мониторинга в UTC; null — запусков не было.",
        examples=["2026-12-03T03:00:00Z"],
    )
    queries: list[MonitoringQueryOverview] = Field(
        default_factory=list,
        description="Состояние мониторинга по каждому ключевому запросу проекта.",
    )


class MonitoringRunRequest(BaseModel):
    """Запрос ручного запуска мониторинга."""

    query_ids: list[int] | None = Field(
        default=None,
        description="Идентификаторы запросов для съёма; null — все запросы проекта.",
        examples=[[7, 8]],
    )
    force_refresh: bool = Field(
        default=False,
        description="Игнорировать сохранённые данные источников и запросить их заново.",
        examples=[False],
    )


class MonitoringRunSkipped(BaseModel):
    """Запрос, пропущенный потому, что по нему уже идёт запуск."""

    query_id: int = Field(
        description="Идентификатор пропущенного запроса.",
        examples=[8],
    )
    reason: Literal["run_in_progress"] = Field(
        default="run_in_progress",
        description="Причина пропуска; сейчас единственная — уже идущий запуск.",
        examples=["run_in_progress"],
    )
    run_id: int | None = Field(
        default=None,
        description="Идентификатор мешающего запуска; null — запуск неизвестен.",
        examples=[42],
    )


class MonitoringRunResult(BaseModel):
    """Созданные запуски мониторинга и пропущенные запросы."""

    runs: list[RunSummary] = Field(
        default_factory=list,
        description="Поставленные в очередь запуски.",
    )
    skipped: list[MonitoringRunSkipped] = Field(
        default_factory=list,
        description="Запросы, пропущенные из-за активного запуска.",
    )


class SeriesPoint(BaseModel):
    """Дневной агрегат по одному домену."""

    date: str = Field(
        description="Дата агрегата в формате YYYY-MM-DD.",
        examples=["2026-12-02"],
    )
    domain: str = Field(
        description="Домен, по которому посчитан агрегат.",
        examples=["competitor.ru"],
    )
    avg_position: float | None = Field(
        default=None,
        description="Средняя позиция домена за день; null — домена не было в выдаче.",
        examples=[4.5],
    )
    best_position: int | None = Field(
        default=None,
        description="Лучшая позиция домена за день; null — домена не было в выдаче.",
        examples=[2],
    )
    visibility: float = Field(
        default=0.0,
        description="Взвешенная по CTR видимость домена за день; 0 — домена нет в выдаче.",
        examples=[12.5],
    )
    keywords_count: int = Field(
        default=0,
        description="Сколько ключевых фраз домена учтено за день.",
        examples=[420],
    )
    traffic: float | None = Field(
        default=None,
        description="Оценка поискового трафика домена за день; null — источника нет.",
        examples=[1530.5],
    )
    is_own: bool = Field(
        default=False,
        description="Относится ли домен к продвигаемому сайту проекта.",
        examples=[True],
    )


class MonitoringSeries(BaseModel):
    """Дневные ряды мониторинга проекта."""

    project_id: int = Field(
        description="Идентификатор проекта.",
        examples=[1],
    )
    days: int = Field(
        description="За сколько дней построены ряды.",
        examples=[30],
    )
    query_id: int | None = Field(
        default=None,
        description="Идентификатор запроса, по которому отфильтрованы ряды; null — все запросы.",
        examples=[7],
    )
    own_domain: str | None = Field(
        default=None,
        description="Домен продвигаемого сайта проекта; null — сайт не задан.",
        examples=["example.ru"],
    )
    domains: list[str] = Field(
        default_factory=list,
        description="Домены, вошедшие в ряды, в порядке вывода.",
        examples=[["example.ru", "competitor.ru"]],
    )
    points: list[SeriesPoint] = Field(
        default_factory=list,
        description="Точки рядов: по одной на домен и день.",
    )
