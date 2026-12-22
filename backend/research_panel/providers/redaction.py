"""Redaction of credentials in logs and error messages."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "api_key_v4",
        "apikey",
        "api-key",
        "key",
        "token",
        "auth-token",
        "authorization",
        "x-keyso-token",
        "x-opencode-session",
        "secret",
        "password",
    }
)

_PROXY_CREDENTIALS_RE = re.compile(r"(?i)(://[^/@\s:]+:)([^@/\s]+)(@)")

_APIKEY_RE = re.compile(r"(?i)(apikey\s+)([A-Za-z0-9._\-]+)")

_SENSITIVE_RE = re.compile(
    r"(?i)(api[_-]?key|auth-token|x-keyso-token|x-opencode-session|authorization|token|key|password|secret)"
    r"(\s*[:=]\s*|\s+)([^\s&,;\"'}\]]+)"
)


def is_sensitive(name: str) -> bool:
    """Return whether a parameter or header name carries a secret."""
    return name.strip().casefold() in SENSITIVE_KEYS


def redact_params(params: Mapping[str, Any] | None) -> dict[str, Any]:
    """Copy parameters, replacing secret values with a marker."""
    if not params:
        return {}
    return {name: "***" if is_sensitive(name) else value for name, value in params.items()}


def redact_text(text: str) -> str:
    """Mask inline credentials and proxy passwords inside a message."""
    redacted = _APIKEY_RE.sub(lambda match: f"{match.group(1)}***", text)
    redacted = _SENSITIVE_RE.sub(lambda match: f"{match.group(1)}{match.group(2)}***", redacted)
    return _PROXY_CREDENTIALS_RE.sub(lambda match: f"{match.group(1)}***{match.group(3)}", redacted)
