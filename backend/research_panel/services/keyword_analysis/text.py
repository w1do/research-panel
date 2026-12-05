from __future__ import annotations

from collections.abc import Iterable, Mapping

from research_panel.services.analysis import keyword_norm

from .constants import (
    _CONCEPT_CANON,
    LONG_TAIL_VOLUME,
    LONG_TAIL_WORDS,
    MIN_RELEVANCE_TOKEN_LENGTH,
    MIN_STEM_LENGTH,
    MIN_TOKEN_LENGTH,
)
from .markers import (
    _STOP_WORDS,
    _SUFFIXES,
    _WORD_RE,
)


def stem_token(token: str) -> str:
    """Обрезать типичное окончание, чтобы сблизить словоформы."""
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM_LENGTH:
            return token[: -len(suffix)]
    return token


def content_stems(text: str) -> list[str]:
    """Стемы значимых токенов текста без стоп-слов."""
    return [stem_token(token) for token in _content_tokens(text)]


def is_long_tail(keyword: str, volume: int | None) -> bool:
    """Считать ключ длинным хвостом по длине фразы или низкой частотности."""
    if len(keyword_norm(keyword).split()) >= LONG_TAIL_WORDS:
        return True
    return volume is not None and volume < LONG_TAIL_VOLUME


def _content_tokens(text: str) -> list[str]:
    return [
        token
        for token in _WORD_RE.findall(keyword_norm(text))
        if len(token) >= MIN_TOKEN_LENGTH and token not in _STOP_WORDS
    ]


def _relevance_tokens(text: str) -> list[str]:
    return [
        token
        for token in _WORD_RE.findall(keyword_norm(text))
        if len(token) >= MIN_RELEVANCE_TOKEN_LENGTH and token not in _STOP_WORDS
    ]


def _relevance_stems(text: str) -> frozenset[str]:
    return frozenset(_concept(stem_token(token)) for token in _relevance_tokens(text))


def _concept(stem: str) -> str:
    return _CONCEPT_CANON.get(stem, stem)


def _stem_buckets(stems: Iterable[str]) -> dict[str, frozenset[str]]:
    grouped: dict[str, set[str]] = {}
    for stem in stems:
        grouped.setdefault(stem[:2], set()).add(stem)
    return {key: frozenset(value) for key, value in grouped.items()}


def _is_subsequence(left: str, right: str) -> bool:
    if len(left) >= len(right):
        return False
    iterator = iter(right)
    return all(char in iterator for char in left)


def _matching_stems(stems: Iterable[str], buckets: Mapping[str, frozenset[str]]) -> set[str]:
    matched: set[str] = set()
    for stem in stems:
        for candidate in buckets.get(stem[:2], ()):
            if candidate == stem or _is_subsequence(stem, candidate) or _is_subsequence(candidate, stem):
                matched.add(stem)
                break
    return matched


def _contains_phrase(normalized: str, markers: Iterable[str]) -> bool:
    padded = f" {normalized} "
    return any(f" {keyword_norm(marker)} " in padded for marker in markers)


def _is_fragment(keyword: str) -> bool:
    tokens = keyword_norm(keyword).split()
    if not tokens:
        return True
    if tokens[-1] in _STOP_WORDS:
        return True
    content = [token for token in tokens if token not in _STOP_WORDS]
    if not content:
        return True
    return any(len(token) < 2 for token in content)


def _keyword_in_text(query: str | None, text: str) -> bool:
    if query is None or not text:
        return False
    normalized_query = keyword_norm(query)
    if not normalized_query:
        return False
    if normalized_query in keyword_norm(text):
        return True
    tokens = [token for token in normalized_query.split() if token not in _STOP_WORDS]
    if not tokens:
        return False
    text_tokens = set(_content_tokens(text))
    return all(stem_token(token) in text_tokens or token in text_tokens for token in tokens)


def _volume(value: int | None) -> int:
    return value or 0


def _round(value: float) -> float:
    return round(float(value), 1)


def _share(part: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(part / total, 3)


def _plural(count: int, one: str, few: str, many: str) -> str:
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def _format_number(value: int) -> str:
    return f"{value:,}".replace(",", " ")
