"""Pure calibration of competitor discovery from accept/reject history."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import median
from typing import Any

DEFAULT_WEIGHTS: dict[str, float] = {
    "serp_frequency": 0.45,
    "theme": 0.25,
    "common_keywords": 0.15,
    "position": 0.15,
}
WEIGHT_AUTHORITY = 0.10
MIN_POSITIVES = 3
MIN_NEGATIVES = 3
BLEND_SAMPLES = 10
MIN_WEIGHT = 0.01
THRESHOLD_MIN = 0.3
THRESHOLD_MAX = 0.8
MAX_PENALTY = 0.3
EPSILON = 1e-9
_PENALTY_RE = re.compile(r"\s*Похож на отклонённых: штраф \d+%\.?")


@dataclass(frozen=True, slots=True)
class CalibrationHistory:
    """One labelled candidate used for calibration."""

    score: float | None
    signals: Mapping[str, Any]
    positive: bool


@dataclass(frozen=True, slots=True)
class Calibration:
    """Weights and threshold selected for one project."""

    weights: dict[str, float]
    threshold: float
    n_pos: int
    n_neg: int
    active: bool

    def payload(self) -> dict[str, Any]:
        """Return the JSON representation stored on a discovery."""
        return {
            "weights": self.weights,
            "threshold": self.threshold,
            "n_pos": self.n_pos,
            "n_neg": self.n_neg,
            "active": self.active,
        }


def signal_components(signals: Mapping[str, Any]) -> dict[str, float]:
    """Convert raw candidate signals into the four score components."""
    result: dict[str, float] = {}
    serp = _number(signals.get("serp_frequency"))
    if serp is not None:
        result["serp_frequency"] = _clamp(serp)
    theme = _number(signals.get("theme"))
    if theme is not None:
        result["theme"] = _clamp(theme / 50)
    common = _number(signals.get("common_keywords"))
    if common is not None:
        result["common_keywords"] = _clamp(common / 20)
    position = _number(signals.get("avg_position"))
    if position is not None:
        result["position"] = _clamp(1 - (position - 1) / 9)
    authority = _number(signals.get("authority"))
    if authority is not None:
        result["authority"] = _clamp(authority)
    return result


def weighted_score(signals: Mapping[str, Any], weights: Mapping[str, float]) -> float:
    """Score signals with renormalisation over available components."""
    components = signal_components(signals)
    available = [(_component_weight(name, weights), value) for name, value in components.items()]
    total = sum(weight for weight, _ in available)
    if total <= 0:
        return 0.0
    return _clamp(sum(weight * value for weight, value in available) / total)


def _component_weight(name: str, weights: Mapping[str, float]) -> float:
    if name in weights:
        return float(weights[name])
    if name == "authority":
        return WEIGHT_AUTHORITY
    return DEFAULT_WEIGHTS[name]


def calibrate(
    history: Iterable[CalibrationHistory],
    *,
    global_threshold: float,
    enabled: bool = True,
) -> Calibration:
    """Build project weights and threshold from labelled candidates."""
    rows = list(history)
    positives = [row for row in rows if row.positive]
    negatives = [row for row in rows if not row.positive]
    n_pos = len(positives)
    n_neg = len(negatives)
    if not enabled or n_pos < MIN_POSITIVES or n_neg < MIN_NEGATIVES:
        return Calibration(
            weights=dict(DEFAULT_WEIGHTS),
            threshold=global_threshold,
            n_pos=n_pos,
            n_neg=n_neg,
            active=False,
        )

    alpha = len(rows) / (len(rows) + BLEND_SAMPLES)
    calibrated: dict[str, float] = {}
    for name in DEFAULT_WEIGHTS:
        pos_values = [
            value for row in positives if (value := signal_components(row.signals).get(name)) is not None
        ]
        neg_values = [
            value for row in negatives if (value := signal_components(row.signals).get(name)) is not None
        ]
        if not pos_values or not neg_values:
            calibrated[name] = DEFAULT_WEIGHTS[name]
            continue
        calibrated[name] = max(_mean(pos_values) - _mean(neg_values), MIN_WEIGHT)
    calibrated_total = sum(calibrated.values())
    normalized = (
        {name: calibrated[name] / calibrated_total for name in DEFAULT_WEIGHTS}
        if calibrated_total > 0
        else dict(DEFAULT_WEIGHTS)
    )
    weights = {
        name: round((1 - alpha) * DEFAULT_WEIGHTS[name] + alpha * normalized[name], 6)
        for name in DEFAULT_WEIGHTS
    }
    positive_scores = [row.score for row in positives if row.score is not None]
    negative_scores = [row.score for row in negatives if row.score is not None]
    if positive_scores and negative_scores:
        threshold = _clamp_threshold((median(positive_scores) + median(negative_scores)) / 2)
    else:
        threshold = global_threshold
    return Calibration(weights=weights, threshold=threshold, n_pos=n_pos, n_neg=n_neg, active=True)


def similarity_penalty(
    signals: Mapping[str, Any],
    history: Iterable[CalibrationHistory],
) -> tuple[float, str | None]:
    """Penalize profiles closer to rejected than accepted centroids."""
    rows = list(history)
    accepted = _centroid(row for row in rows if row.positive)
    rejected = _centroid(row for row in rows if not row.positive)
    if accepted is None or rejected is None:
        return 1.0, None
    components = signal_components(signals)
    shared = set(components) & set(accepted) & set(rejected)
    if not shared:
        return 1.0, None
    distance_pos = sum((components[name] - accepted[name]) ** 2 for name in shared) ** 0.5
    distance_neg = sum((components[name] - rejected[name]) ** 2 for name in shared) ** 0.5
    if distance_neg >= distance_pos:
        return 1.0, None
    closeness = (distance_pos - distance_neg) / (distance_pos + distance_neg + EPSILON)
    penalty = MAX_PENALTY * _clamp(closeness)
    return round(1 - penalty, 6), f"Похож на отклонённых: штраф {round(penalty * 100)}%."


def rescore(
    signals: Mapping[str, Any],
    *,
    calibration: Calibration,
    history: Iterable[CalibrationHistory],
    base_reason: str,
) -> tuple[float, str]:
    """Return the calibrated score and reason for a candidate."""
    weights = calibration.weights if calibration.active else DEFAULT_WEIGHTS
    factor, note = similarity_penalty(signals, history) if calibration.active else (1.0, None)
    score = round(_clamp(weighted_score(signals, weights) * factor), 4)
    clean_reason = _PENALTY_RE.sub("", base_reason).strip()
    reason = f"{clean_reason} {note}".strip() if note else clean_reason
    return score, reason


def _centroid(rows: Iterable[CalibrationHistory]) -> dict[str, float] | None:
    values: dict[str, list[float]] = {}
    for row in rows:
        for name, value in signal_components(row.signals).items():
            values.setdefault(name, []).append(value)
    if not values:
        return None
    return {name: _mean(items) for name, items in values.items()}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _clamp_threshold(value: float) -> float:
    return round(max(THRESHOLD_MIN, min(THRESHOLD_MAX, float(value))), 4)
