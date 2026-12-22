"""Diagnostics of the provider data a snapshot is missing.

The snapshot stores ``degradation`` next to the source statuses, so every
reader — UI, report and analysis — can tell that, for example, SemRush did not
answer and Kd, traffic, questions and Google volume are absent rather than zero.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SOURCE_ORDER = ("serpapi", "keysso", "semrush")
SOURCE_TITLES = {"serpapi": "SerpAPI", "keysso": "Keys.so", "semrush": "SemRush"}
DEGRADED_STATUSES = frozenset({"error", "partial", "disabled"})
STATUS_TITLES = {
    "error": "источник вернул ошибку",
    "partial": "источник ответил частично",
    "disabled": "источник не настроен",
}
LOST_METRICS: dict[str, tuple[str, ...]] = {
    "serpapi": ("serp", "suggestions", "paa", "related_searches"),
    "keysso": ("wordstat_volume", "similar_keys", "dashboard", "organic_keywords"),
    "semrush": (
        "kd",
        "traffic",
        "google_volume",
        "questions",
        "intents",
        "serp_features",
        "trends",
        "backlinks",
        "domain_overview",
        "gap",
        "pages",
        "url_keywords",
        "position_changes",
    ),
}
METRIC_TITLES = {
    "serp": "выдача",
    "suggestions": "подсказки поиска",
    "paa": "вопросы «Люди также спрашивают»",
    "related_searches": "похожие запросы",
    "wordstat_volume": "частотность Wordstat",
    "similar_keys": "похожие ключи",
    "dashboard": "дашборд ключа",
    "organic_keywords": "ключи конкурентов",
    "kd": "сложность Kd (не учтена в приоритете)",
    "traffic": "трафик",
    "google_volume": "частотность Google",
    "questions": "вопросы",
    "intents": "интенты",
    "serp_features": "SERP-фичи",
    "trends": "динамика спроса",
    "backlinks": "обзор ссылок",
    "domain_overview": "обзор домена",
    "gap": "Keyword Gap",
    "pages": "страницы домена",
    "url_keywords": "ключи URL",
    "position_changes": "изменения позиций",
}


def build_degradation(statuses: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Collect unavailable sources and the metrics they took with them."""
    sources: list[dict[str, Any]] = []
    lost: list[str] = []
    notes: list[str] = []
    for name in SOURCE_ORDER:
        status = statuses.get(name)
        if not isinstance(status, Mapping):
            continue
        state = str(status.get("status") or "")
        if state not in DEGRADED_STATUSES:
            continue
        metrics = list(LOST_METRICS.get(name, ()))
        for metric in metrics:
            if metric not in lost:
                lost.append(metric)
        sources.append(
            {
                "source": name,
                "status": state,
                "code": status.get("code"),
                "error": status.get("error"),
                "lost_metrics": metrics,
            }
        )
        notes.append(_note(name, state, metrics, status.get("error")))
    return {"degraded": bool(sources), "sources": sources, "lost_metrics": lost, "notes": notes}


def parse_degradation(raw: Any) -> dict[str, Any]:
    """Normalize the stored payload; unknown or missing data yields an empty result."""
    if not isinstance(raw, Mapping):
        return {"degraded": False, "sources": [], "lost_metrics": [], "notes": []}
    sources = [
        {
            "source": str(item.get("source") or ""),
            "status": str(item.get("status") or ""),
            "code": item.get("code") if isinstance(item.get("code"), str) else None,
            "error": item.get("error") if isinstance(item.get("error"), str) else None,
            "lost_metrics": [str(metric) for metric in item.get("lost_metrics") or []],
        }
        for item in raw.get("sources") or []
        if isinstance(item, Mapping)
    ]
    return {
        "degraded": bool(raw.get("degraded") or sources),
        "sources": sources,
        "lost_metrics": [str(metric) for metric in raw.get("lost_metrics") or []],
        "notes": [str(note) for note in raw.get("notes") or []],
    }


def _note(source: str, state: str, metrics: list[str], error: Any) -> str:
    titles = [METRIC_TITLES.get(metric, metric) for metric in metrics]
    text = f"{SOURCE_TITLES.get(source, source)}: {STATUS_TITLES.get(state, state)}"
    if titles:
        text = f"{text} — потеряны метрики: {', '.join(titles)}"
    if isinstance(error, str) and error:
        text = f"{text} ({error})"
    return text
