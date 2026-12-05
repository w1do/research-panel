"""Domain limits and normalisation helpers."""

from __future__ import annotations

import re
from collections.abc import Iterable

MAX_QUERIES_PER_PROJECT = 200
MAX_QUERY_LENGTH = 300
MIN_COMPETITORS = 10
MAX_COMPETITORS = 30
MAX_COMPETITOR_URL_LENGTH = 2048
COMPETITORS_WARNING = (
    f"Меньше {MIN_COMPETITORS} конкурентов — анализ будет неполным; "
    f"рекомендуется {MIN_COMPETITORS}–{MAX_COMPETITORS}"
)
MONITORING_SOURCES_WARNING = "Мониторинг включён, но ни один источник данных не настроен"

_SEPARATORS = re.compile(r"[,\n]")


def split_terms(value: str | Iterable[str]) -> list[str]:
    """Split a list or a comma/newline separated string into trimmed values."""
    chunks = [value] if isinstance(value, str) else list(value)
    terms: list[str] = []
    for chunk in chunks:
        for part in _SEPARATORS.split(chunk):
            term = part.strip()
            if term:
                terms.append(term)
    return terms


def dedupe_casefold(values: Iterable[str]) -> list[str]:
    """Drop case-insensitive duplicates while preserving the original order."""
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def find_casefold_duplicates(values: Iterable[str]) -> list[str]:
    """Return values whose case-folded form already appeared earlier."""
    seen: set[str] = set()
    duplicates: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            duplicates.append(value)
            continue
        seen.add(key)
    return duplicates
