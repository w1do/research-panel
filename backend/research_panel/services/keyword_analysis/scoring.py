from __future__ import annotations

import math

from .constants import (
    COMPETITION_CONTEST_WEIGHT,
    COMPETITION_COVERAGE_WEIGHT,
    CONTEST_SCORE_TOP10,
    CONTEST_SCORE_TOP20,
    CONTEST_SCORE_TOP50,
    CONTEST_TOP10,
    CONTEST_TOP20,
    CONTEST_TOP50,
    COVERAGE_GOOD_COUNT,
    DIFFICULTY_EASY_BONUS,
    DIFFICULTY_EASY_THRESHOLD,
    DIFFICULTY_HARD_PENALTY,
    DIFFICULTY_HARD_THRESHOLD,
    GAP_DEPTH,
    GAP_FACTOR_BASE,
    GAP_FACTOR_WEIGHT,
    GAP_SCORE_NO_COMPETITOR,
    GAP_TOP,
    OPPORTUNITY_COMPETITION_WEIGHT,
    OPPORTUNITY_TOPIC_WEIGHT,
    OPPORTUNITY_VOLUME_WEIGHT,
    OWN_GAP_SPAN,
    PRIORITY_HIGH,
    PRIORITY_MEDIUM,
    VOLUME_SCORE_SCALE,
    GapType,
    Priority,
    TopicFit,
)
from .text import (
    _format_number,
)


def _difficulty_factor(difficulty: int | None) -> float:
    """Штраф за высокую сложность и бонус за низкую; без Kd множитель нейтральный."""
    if difficulty is None:
        return 1.0
    kd = min(max(difficulty, 0), 100)
    if kd >= DIFFICULTY_HARD_THRESHOLD:
        return 1.0 - DIFFICULTY_HARD_PENALTY * (kd - DIFFICULTY_HARD_THRESHOLD) / (
            100 - DIFFICULTY_HARD_THRESHOLD
        )
    if kd <= DIFFICULTY_EASY_THRESHOLD:
        return 1.0 + DIFFICULTY_EASY_BONUS * (DIFFICULTY_EASY_THRESHOLD - kd) / DIFFICULTY_EASY_THRESHOLD
    return 1.0


def keyword_priority(
    *,
    volume: int | None,
    difficulty: int | None,
    competitors_count: int,
    competitor_total: int,
    best_competitor_position: int | None,
    own_position: int | None,
    relevance: float = 1.0,
    topic_anchor: float = 0.0,
) -> tuple[float, Priority]:
    """Посчитать приоритет ключа по спросу, конкуренции, разрыву и близости к теме."""
    volume_score = _volume_score(volume)
    coverage_score = min(competitors_count / COVERAGE_GOOD_COUNT, 1.0)
    contest_score = _contest_score(best_competitor_position)
    competition = COMPETITION_COVERAGE_WEIGHT * coverage_score + COMPETITION_CONTEST_WEIGHT * contest_score
    opportunity = (
        OPPORTUNITY_VOLUME_WEIGHT * volume_score
        + OPPORTUNITY_COMPETITION_WEIGHT * competition
        + OPPORTUNITY_TOPIC_WEIGHT * min(max(topic_anchor, 0.0), 1.0)
    )
    gap_factor = GAP_FACTOR_BASE + GAP_FACTOR_WEIGHT * _gap_score(own_position, best_competitor_position)
    ease = _difficulty_factor(difficulty)
    base = opportunity * gap_factor * ease
    score = round(min(max(base, 0.0), 1.0) * min(max(relevance, 0.0), 1.0) * 100, 1)
    return score, _priority_level(score)


def _volume_score(volume: int | None) -> float:
    if volume is None or volume <= 0:
        return 0.0
    return 1.0 - math.exp(-volume / VOLUME_SCORE_SCALE)


def _gap_score(own_position: int | None, best: int | None) -> float:
    if own_position is None:
        return 1.0 if best is not None else GAP_SCORE_NO_COMPETITOR
    if best is None:
        return 0.0
    return min(max((own_position - best) / OWN_GAP_SPAN, 0.0), 1.0)


def _contest_score(best: int | None) -> float:
    if best is None:
        return 0.0
    if best <= CONTEST_TOP10:
        return CONTEST_SCORE_TOP10
    if best <= CONTEST_TOP20:
        return CONTEST_SCORE_TOP20
    if best <= CONTEST_TOP50:
        return CONTEST_SCORE_TOP50
    return 0.0


def _priority_level(score: float) -> Priority:
    if score >= PRIORITY_HIGH:
        return "high"
    if score >= PRIORITY_MEDIUM:
        return "medium"
    return "low"


def _priority_reason(
    *,
    volume: int | None,
    competitors_count: int,
    competitor_total: int,
    best: int | None,
    own_position: int | None,
    priority: Priority,
    relevance: float,
    topic_fit: TopicFit,
) -> str:
    if topic_fit == "adjacent":
        return f"Смежная тема: релевантность {relevance:.2f}, в кластеры и разрывы не входит."
    if topic_fit == "off":
        return f"Отсеян: слабое совпадение с темой проекта (релевантность {relevance:.2f})."
    parts: list[str] = []
    if volume is not None:
        parts.append(f"спрос {_format_number(volume)}")
    else:
        parts.append("спрос не определён")
    if own_position is None:
        parts.append("сайта нет в выдаче")
    else:
        parts.append(f"сайт на {own_position}-м месте")
    if best is not None:
        parts.append(f"лидер конкурентов на {best}-м месте")
    if competitor_total:
        parts.append(f"покрытие {competitors_count} из {competitor_total}")
    label = {"high": "Высокий приоритет", "medium": "Средний приоритет", "low": "Низкий приоритет"}[priority]
    return f"{label}: {', '.join(parts[:3])}; релевантность {relevance:.2f}."


def _gap_reason(
    gap_type: GapType,
    *,
    own_position: int | None,
    best: int,
    in_top: int,
) -> str:
    if gap_type == "missing":
        return f"Сайта нет в выдаче; конкурентов в топ-{GAP_DEPTH}: {in_top}, лидер — {best}-е место."
    if gap_type == "weak":
        return (
            f"Сайт на {own_position}-м месте, лидер конкурентов — на {best}-м; "
            "нужен рост на несколько позиций."
        )
    return f"Сайт в топ-{GAP_TOP} на {own_position}-м месте, но лидер выше — на {best}-м."


def _gap_type(own_position: int | None, best: int) -> GapType | None:
    if own_position is None:
        return "missing"
    if own_position <= best:
        return None
    if own_position > GAP_TOP:
        return "weak"
    return "strong"
