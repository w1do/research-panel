from __future__ import annotations

from collections.abc import Iterable, Sequence

from .constants import (
    COMMERCIAL_SHARE_INTENTS,
    GAP_DEPTH,
    MAX_INSIGHTS,
    ExcludedReason,
    PageType,
)
from .models import (
    AnalysisKeyword,
    AnalysisSummary,
    KeywordCluster,
    KeywordGap,
)
from .text import (
    _format_number,
    _plural,
    _share,
)


def _build_summary(
    *,
    keywords: Sequence[AnalysisKeyword],
    gaps: Sequence[KeywordGap],
    clusters: Sequence[KeywordCluster],
    competitors: Sequence[str],
    query: str | None,
    excluded_count: int,
    excluded_by_reason: dict[ExcludedReason, int],
    adjacent_count: int,
    untapped_count: int,
    brands: Iterable[str],
) -> AnalysisSummary:
    high = sum(1 for item in keywords if item.priority == "high")
    total_volume = sum(item.volume or 0 for item in keywords)
    return AnalysisSummary(
        total_keywords=len(keywords),
        gaps_count=len(gaps),
        clusters_count=len(clusters),
        high_priority_count=high,
        competitors_count=len(competitors),
        excluded_count=excluded_count,
        excluded_by_reason=excluded_by_reason,
        adjacent_count=adjacent_count,
        untapped_count=untapped_count,
        insights=_insights(
            keywords=keywords,
            gaps=gaps,
            clusters=clusters,
            competitors=competitors,
            high=high,
            total_volume=total_volume,
            query=query,
            excluded_count=excluded_count,
            excluded_by_reason=excluded_by_reason,
            adjacent_count=adjacent_count,
            untapped_count=untapped_count,
            brands=brands,
        ),
    )


def _insights(
    *,
    keywords: Sequence[AnalysisKeyword],
    gaps: Sequence[KeywordGap],
    clusters: Sequence[KeywordCluster],
    competitors: Sequence[str],
    high: int,
    total_volume: int,
    query: str | None,
    excluded_count: int,
    excluded_by_reason: dict[ExcludedReason, int],
    adjacent_count: int,
    untapped_count: int,
    brands: Iterable[str],
) -> list[str]:
    if not keywords:
        return [
            f"После отсева нерелевантных фраз ({excluded_count}) тематических ключей не осталось — "
            "проверьте запрос проекта и конкурентов.",
            "Без ключей нельзя построить кластеры и матрицу покрытия: запустите анализ повторно.",
            "Если источники отвечают ошибкой, посмотрите статусы источников в карточке запуска.",
        ]
    missing = sum(1 for gap in gaps if gap.gap_type == "missing")
    weak = sum(1 for gap in gaps if gap.gap_type == "weak")
    long_tail = sum(1 for item in keywords if item.is_long_tail)
    commercial = sum(1 for item in keywords if item.intent in COMMERCIAL_SHARE_INTENTS)
    insights = [
        f"Релевантных теме ключей — {len(keywords)} из {len(keywords) + adjacent_count + excluded_count} "
        f"по {len(competitors)} {_plural(len(competitors), 'конкуренту', 'конкурентам', 'конкурентам')}, "
        f"суммарный спрос — {_format_number(total_volume)} показов в месяц.",
        f"В топ-{GAP_DEPTH} у конкурентов {len(gaps)} {_plural(len(gaps), 'ключ', 'ключа', 'ключей')}; "
        f"из них {missing} без вашего сайта и {weak} с отставанием — это первая очередь работ.",
        f"{high} {_plural(high, 'ключ', 'ключа', 'ключей')} с высоким приоритетом: "
        "их стоит взять в контент-план на ближайший спринт.",
    ]
    if untapped_count:
        insights.append(
            f"{untapped_count} {_plural(untapped_count, 'запрос', 'запроса', 'запросов')} со спросом "
            "не покрыт ни конкурентами, ни выдачей: это свободные темы под новые страницы.",
        )
    if adjacent_count:
        insights.append(
            f"{adjacent_count} {_plural(adjacent_count, 'ключ', 'ключа', 'ключей')} признаны смежными: "
            "они близки к теме, но не про агентов для бизнеса, и не входят в кластеры.",
        )
    if excluded_count:
        insights.append(
            f"Отсеяно {excluded_count} {_plural(excluded_count, 'ключ', 'ключа', 'ключей')}: чужие бренды, "
            "навигационные запросы и шум видимости одного конкурента не участвуют в кластерах и приоритетах.",
        )
    if clusters:
        pages = " | ".join(
            f"«{cluster.main_keyword}» ({_page_label(cluster.page_type)})" for cluster in clusters[:3]
        )
        insights.append(f"Страницы под первоочередную работу: {pages}.")
        top = clusters[0]
        insights.append(
            f"Крупнейший кластер — «{top.main_keyword}»: {len(top.keywords)} "
            f"{_plural(len(top.keywords), 'ключ', 'ключа', 'ключей')}, "
            f"суммарный спрос {_format_number(top.total_volume)}.",
        )
    if keywords:
        insights.append(
            f"Доля коммерческих и транзакционных запросов — {_share(commercial, len(keywords)) * 100:.0f}%, "
            f"длинного хвоста — {_share(long_tail, len(keywords)) * 100:.0f}%.",
        )
    if query and len(insights) < MAX_INSIGHTS - 1:
        insights.append(f"Тема анализа — «{query}», спрос собран по релевантным ключам конкурентов.")
    return insights[:MAX_INSIGHTS]


def _page_label(page_type: PageType) -> str:
    return {
        "landing": "лендинг",
        "service": "услуга",
        "category": "категория",
        "article": "статья",
        "faq": "FAQ",
    }[page_type]
