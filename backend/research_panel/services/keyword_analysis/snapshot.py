from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _mapping_list(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "."))
        except ValueError:
            return None
    return None


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _difficulty(item: Mapping[str, Any]) -> int | None:
    for key in ("difficulty", "kdi", "kd", "difficulty_index"):
        value = _as_int(item.get(key))
        if value is not None:
            return value
    return None


def _snapshot_query(data: Mapping[str, Any]) -> str | None:
    params = data.get("params")
    payload: Mapping[str, Any] = params if isinstance(params, Mapping) else {}
    return _as_str(payload.get("query"))


def _competitor_domains(data: Mapping[str, Any], own_domain: str | None) -> list[str]:
    domains: list[str] = []
    for entry in _mapping_list(data.get("competitors")):
        domain = _as_str(entry.get("domain"))
        if domain and domain != own_domain and domain not in domains:
            domains.append(domain)
    return domains
