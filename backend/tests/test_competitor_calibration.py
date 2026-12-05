"""Pure calibration tests for competitor discovery."""

from __future__ import annotations

from research_panel.services.competitor_calibration import (
    DEFAULT_WEIGHTS,
    CalibrationHistory,
    calibrate,
    rescore,
    similarity_penalty,
)


def _history() -> list[CalibrationHistory]:
    positives = [
        CalibrationHistory(
            score=0.8,
            signals={
                "serp_frequency": 0.9,
                "theme": 45,
                "common_keywords": 30,
                "avg_position": 1.5,
            },
            positive=True,
        )
        for _ in range(3)
    ]
    negatives = [
        CalibrationHistory(
            score=0.2,
            signals={
                "serp_frequency": 0.1,
                "theme": 5,
                "common_keywords": 2,
                "avg_position": 9.0,
            },
            positive=False,
        )
        for _ in range(3)
    ]
    return positives + negatives


def test_calibration_requires_three_positives_and_negatives() -> None:
    calibration = calibrate(_history()[:2], global_threshold=0.55)

    assert calibration.active is False
    assert calibration.threshold == 0.55
    assert calibration.weights == DEFAULT_WEIGHTS


def test_calibration_blends_weights_and_midpoint_threshold() -> None:
    calibration = calibrate(_history(), global_threshold=0.55)

    assert calibration.active is True
    assert calibration.n_pos == 3
    assert calibration.n_neg == 3
    assert calibration.threshold == 0.5
    assert calibration.weights["serp_frequency"] != DEFAULT_WEIGHTS["serp_frequency"]
    assert abs(sum(calibration.weights.values()) - 1) < 0.01


def test_calibration_threshold_is_clamped() -> None:
    history = [
        CalibrationHistory(score=0.8, signals={"serp_frequency": 1}, positive=True) for _ in range(3)
    ] + [CalibrationHistory(score=0.7, signals={"serp_frequency": 0}, positive=False) for _ in range(3)]

    calibration = calibrate(history, global_threshold=0.55)

    assert 0.3 <= calibration.threshold <= 0.8


def test_similarity_penalty_mentions_rejected_centroid() -> None:
    history = _history()
    penalty, note = similarity_penalty(
        {"serp_frequency": 0.1, "theme": 5, "common_keywords": 2, "avg_position": 9.0},
        history,
    )

    assert penalty < 1.0
    assert note is not None
    assert "отклонённых" in note


def test_rescore_adds_penalty_to_reason() -> None:
    calibration = calibrate(_history(), global_threshold=0.55)
    score, reason = rescore(
        {"serp_frequency": 0.1, "theme": 5, "common_keywords": 2, "avg_position": 9.0},
        calibration=calibration,
        history=_history(),
        base_reason="Найден в выдаче.",
    )

    assert score < 0.5
    assert "штраф" in reason.lower()


def test_disabled_calibration_uses_global_defaults() -> None:
    calibration = calibrate(_history(), global_threshold=0.55, enabled=False)

    assert calibration.active is False
    assert calibration.threshold == 0.55
    assert calibration.weights == DEFAULT_WEIGHTS
