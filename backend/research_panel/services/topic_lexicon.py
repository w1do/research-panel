"""Лексикон тематических синонимов: токен запроса → равнозначные формулировки."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

MIN_PREFIX_MATCH = 3
TOPIC_SYNONYMS: dict[str, tuple[str, ...]] = {
    "ии": ("нейросети", "искусственный интеллект", "ai"),
    "ai": ("нейросети", "искусственный интеллект", "ии"),
    "нейросеть": ("ии", "искусственный интеллект", "ai"),
    "нейросети": ("ии", "искусственный интеллект", "ai"),
    "искусственный": ("ии", "нейросети", "ai"),
    "агент": ("ии-агент", "ai агент"),
    "агенты": ("ии-агенты", "ai агенты"),
    "окна": ("окно", "окна пвх", "стеклопакеты"),
    "окно": ("окна", "окна пвх", "стеклопакеты"),
    "пвх": ("пластиковые окна", "стеклопакеты"),
    "зубы": ("зуб", "стоматология", "имплантация зубов"),
    "зуб": ("зубы", "стоматология"),
    "стоматология": ("зубы", "зуб", "стоматологическая клиника"),
    "автоматизация": ("автоматизировать", "роботизация", "автоматизация процессов"),
}


def merge_synonyms(extra: Mapping[str, Sequence[str]] | None = None) -> dict[str, tuple[str, ...]]:
    """Собрать словарь синонимов с добавками из настроек."""
    merged: dict[str, tuple[str, ...]] = {token: tuple(values) for token, values in TOPIC_SYNONYMS.items()}
    for token, values in (extra or {}).items():
        normalized = token.strip().casefold()
        if not normalized:
            continue
        combined = [
            *merged.get(normalized, ()),
            *(value.strip().casefold() for value in values if value.strip()),
        ]
        merged[normalized] = tuple(dict.fromkeys(combined))
    return merged


def synonyms_for(token: str, *, extra: Mapping[str, Sequence[str]] | None = None) -> tuple[str, ...]:
    """Вернуть равнозначные формулировки токена."""
    return merge_synonyms(extra).get(token.strip().casefold(), ())


def match_token(token: str, *, extra: Mapping[str, Sequence[str]] | None = None) -> str | None:
    """Найти ключ лексикона для токена с учётом словоформ по общему началу."""
    normalized = token.strip().casefold()
    if not normalized:
        return None
    lexicon = merge_synonyms(extra)
    if normalized in lexicon:
        return normalized
    candidates = [
        key
        for key in lexicon
        if len(key) >= MIN_PREFIX_MATCH
        and len(normalized) >= MIN_PREFIX_MATCH
        and (normalized.startswith(key) or key.startswith(normalized))
    ]
    return max(candidates, key=len) if candidates else None


def equivalents(tokens: Iterable[str], *, extra: Mapping[str, Sequence[str]] | None = None) -> set[str]:
    """Собрать все равнозначные токены для группы токенов."""
    lexicon = merge_synonyms(extra)
    found: set[str] = set()
    for token in tokens:
        normalized = token.strip().casefold()
        if not normalized:
            continue
        found.update(lexicon.get(normalized, ()))
        found.update(
            source
            for source, values in lexicon.items()
            if normalized in {value.casefold() for value in values}
        )
    return found
