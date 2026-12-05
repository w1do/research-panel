"""Competitor URL normalisation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from research_panel.services.rules import MAX_COMPETITOR_URL_LENGTH

_DOMAIN_PATTERN = re.compile(
    r"^(?=.{1,253}$)"
    r"(?:[a-z0-9\u00a1-\uffff](?:[a-z0-9\u00a1-\uffff-]{0,61}[a-z0-9\u00a1-\uffff])?\.)+"
    r"[a-z\u00a1-\uffff]{2,63}$"
)
_ALLOWED_SCHEMES = frozenset({"http", "https"})


class InvalidUrlError(ValueError):
    """URL cannot be used as a competitor."""


@dataclass(frozen=True, slots=True)
class NormalizedUrl:
    """Competitor URL in canonical form."""

    url: str
    domain: str


def normalize_url(raw: str) -> NormalizedUrl:
    """Validate and canonicalise a project or competitor URL.

    The scheme defaults to ``https``, the host is lowercased, the fragment and
    the trailing slash are dropped.
    """
    candidate = raw.strip()
    if not candidate:
        message = "Пустой URL"
        raise InvalidUrlError(message)
    if len(candidate) > MAX_COMPETITOR_URL_LENGTH:
        message = f"URL длиннее {MAX_COMPETITOR_URL_LENGTH} символов"
        raise InvalidUrlError(message)
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        message = "Поддерживаются только ссылки http и https"
        raise InvalidUrlError(message)
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        message = "URL не содержит домена"
        raise InvalidUrlError(message)
    if not _DOMAIN_PATTERN.match(host):
        message = "Некорректный домен"
        raise InvalidUrlError(message)
    netloc = host if parsed.port is None else f"{host}:{parsed.port}"
    path = parsed.path.rstrip("/")
    normalized = urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))
    return NormalizedUrl(url=normalized, domain=host)
