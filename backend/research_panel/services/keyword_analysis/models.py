from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .constants import (
    ExcludedReason,
    GapType,
    Intent,
    IntentGroup,
    PageType,
    Priority,
    TopicFit,
)


@dataclass(frozen=True, slots=True)
class AnalysisKeyword:
    """Ключ с оценкой спроса, конкуренции и приоритета."""

    keyword: str
    volume: int | None
    difficulty: int | None
    cpc: float | None
    competition: float | None
    sources: list[str]
    intent: Intent
    is_long_tail: bool
    competitors_count: int
    coverage: dict[str, int | None]
    own_position: int | None
    relevance: float
    is_relevant: bool
    topic_fit: TopicFit
    priority_score: float
    priority: Priority
    reason: str
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    traffic: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ExcludedKeyword:
    """Ключ, отсеянный как нерелевантный теме проекта."""

    keyword: str
    volume: int | None
    relevance: float
    reason: ExcludedReason
    detail: str


@dataclass(frozen=True, slots=True)
class KeywordGap:
    """Ключ, где конкуренты ранжируются, а свой сайт отстаёт."""

    keyword: str
    volume: int | None
    gap_type: GapType
    priority_score: float
    priority: Priority
    own_position: int | None
    best_competitor_position: int | None
    competitors_in_top: int
    covered_by: list[str]
    reason: str
    own_url: str | None = None
    competitor_url: str | None = None
    keyword_difficulty: int | None = None
    intents: list[str] = field(default_factory=list)
    source: str = "snapshot"


@dataclass(frozen=True, slots=True)
class ClusterKeyword:
    """Ключ внутри кластера."""

    keyword: str
    volume: int | None
    is_long_tail: bool


@dataclass(frozen=True, slots=True)
class KeywordCluster:
    """Кластер ключей по общим токенам и покрытию конкурентов."""

    id: str
    name: str
    main_keyword: str
    keywords: list[ClusterKeyword]
    total_volume: int
    dominant_intent: Intent
    avg_priority: float
    page_type: PageType
    competitors_covering: list[str]
    long_tail_keywords: list[str]
    target_pages: list[TargetPage] = field(default_factory=list)
    cannibalization: list[AnalysisCannibalization] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TargetPage:
    """Существующая страница домена, сопоставленная кластеру."""

    url: str
    organic_traffic: int | None = None
    traffic_percent: float | None = None
    intent_breakdown: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AnalysisCannibalization:
    """Возможная каннибализация кластера существующим URL."""

    url: str
    keywords: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CoverageMatrixRow:
    """Позиции доменов по одному ключу."""

    keyword: str
    positions: dict[str, int | None]


@dataclass(frozen=True, slots=True)
class CoverageMatrix:
    """Матрица «ключи × домены»."""

    keywords: list[str]
    domains: list[str]
    own_domain: str | None
    rows: list[CoverageMatrixRow]


@dataclass(frozen=True, slots=True)
class TitleTerm:
    """Частотное слово или биграмма в title выдачи."""

    term: str
    count: int


@dataclass(frozen=True, slots=True)
class SerpPatterns:
    """Закономерности топ-10 выдачи."""

    top_size: int
    avg_title_length: float | None
    median_title_length: float | None
    avg_description_length: float | None
    median_description_length: float | None
    frequent_title_terms: list[TitleTerm]
    commercial_share: float
    informational_share: float
    page_types: dict[str, int]
    keyword_in_title_share: float
    repeated_domains: list[str]
    questions: list[str]
    related_searches: list[str]
    serp_features: list[str] = field(default_factory=list)
    paa_present: bool | None = None
    ai_overview_present: bool | None = None


@dataclass(frozen=True, slots=True)
class AnalysisOpportunity:
    """Спрос, который не покрыт ни конкурентами, ни своей выдачей."""

    keyword: str
    volume: int | None
    difficulty: int | None
    cpc: float | None
    competition: float | None
    relevance: float
    intent: Intent
    priority: Priority
    priority_score: float
    sources: list[str]
    reason: str


@dataclass(frozen=True, slots=True)
class PipelineStage:
    """Этап пайплайна сбора снимка."""

    name: str
    source: str
    status: str
    items: int
    duration_ms: int
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class AnalysisSummary:
    """Сводные числа и выводы по снимку."""

    total_keywords: int
    gaps_count: int
    clusters_count: int
    high_priority_count: int
    competitors_count: int
    excluded_count: int
    excluded_by_reason: dict[ExcludedReason, int]
    adjacent_count: int
    untapped_count: int
    insights: list[str]


@dataclass(frozen=True, slots=True)
class AnalysisQuickWin:
    """Ключ с шансом быстрого роста позиций 8–20."""

    keyword: str
    position: int | None = None
    position_previous: int | None = None
    url: str | None = None
    volume: int | None = None
    source: str = "semrush"


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Полный детерминированный анализ снимка."""

    query: str | None
    own_domain: str | None
    own_position: int | None
    competitors: list[str]
    keywords: list[AnalysisKeyword]
    excluded_keywords: list[ExcludedKeyword]
    opportunities: list[AnalysisOpportunity]
    pipeline: list[PipelineStage]
    gaps: list[KeywordGap]
    clusters: list[KeywordCluster]
    coverage_matrix: CoverageMatrix
    serp_patterns: SerpPatterns
    summary: AnalysisSummary
    degradation: dict[str, Any]
    quick_wins: list[AnalysisQuickWin] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _KeywordRow:
    """Промежуточная строка ключа до оценки."""

    keyword: str
    volume: int | None
    difficulty: int | None
    cpc: float | None
    competition: float | None
    sources: list[str]
    coverage: dict[str, int | None]
    own_position: int | None
    intents: list[str] = field(default_factory=list)
    position_previous: int | None = None
    traffic: int | None = None
    serp_features: list[str] = field(default_factory=list)
    trends: list[int] = field(default_factory=list)


@dataclass(slots=True)
class _ClusterDraft:
    """Рабочая заготовка кластера до сборки результата."""

    members: list[int]
    group: IntentGroup
    topic_part: frozenset[str]
    specific: set[str]
    coverage: set[str]


@dataclass(frozen=True, slots=True)
class _TopicContext:
    """Тематический контекст снимка для оценки релевантности."""

    seed_stems: frozenset[str]
    serp_stems: frozenset[str]
    consensus_stems: frozenset[str]
    consensus_keywords: frozenset[str]
    serp_hints: tuple[tuple[frozenset[str], Intent], ...]
    brands: frozenset[str]
    strong_stems: frozenset[str]
    ambiguous_stems: frozenset[str]
    topic_buckets: dict[str, frozenset[str]]
    support_buckets: dict[str, frozenset[str]]
