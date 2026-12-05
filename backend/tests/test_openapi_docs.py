"""Guard tests: the public OpenAPI document stays fully documented.

Встроенные схемы FastAPI ``HTTPValidationError`` и ``ValidationError`` в документ не попадают:
каждая операция с параметрами или телом сама объявляет ответ ``422`` моделями
``ValidationErrorEnvelope``/``ValidationIssue``, поэтому FastAPI не добавляет свои определения.
Allowlist для встроенных схем не нужен — их отсутствие проверяет
``test_validation_responses_use_project_envelope``.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI

OPERATION_METHODS = frozenset({"get", "post", "put", "patch", "delete"})
CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def _operations(app: FastAPI) -> list[tuple[str, str, dict[str, Any]]]:
    """Return every documented operation as (method, path, operation)."""
    return [
        (method, path, operation)
        for path, item in app.openapi()["paths"].items()
        for method, operation in item.items()
        if method in OPERATION_METHODS
    ]


def _route_names(app: FastAPI) -> dict[tuple[str, str], str]:
    """Map (path, method) to the endpoint name across router layouts."""
    names: dict[tuple[str, str], str] = {}
    for route in app.routes:
        collect = getattr(route, "effective_route_contexts", None)
        candidates = list(collect()) if collect is not None else [route]
        for candidate in candidates:
            path = getattr(candidate, "path_format", None)
            name = getattr(candidate, "name", None)
            if not path or not name:
                continue
            for method in getattr(candidate, "methods", None) or ():
                names[(str(path), str(method).lower())] = str(name)
    return names


def _default_summary(name: str | None) -> str | None:
    """Reproduce the summary FastAPI generates from a function name."""
    if name is None:
        return None
    return name.replace("_", " ").title()


def _description(schema: dict[str, Any]) -> str:
    """Read a description that may sit next to $ref or inside allOf/anyOf/oneOf."""
    direct = str(schema.get("description") or "").strip()
    if direct:
        return direct
    for keyword in ("allOf", "anyOf", "oneOf"):
        for member in schema.get(keyword) or []:
            if isinstance(member, dict):
                nested = str(member.get("description") or "").strip()
                if nested:
                    return nested
    return ""


def test_operations_have_russian_summary(app: FastAPI) -> None:
    names = _route_names(app)
    problems: list[str] = []
    for method, path, operation in _operations(app):
        label = f"{method.upper()} {path}"
        summary = str(operation.get("summary") or "").strip()
        if not summary:
            problems.append(f"{label}: нет summary")
            continue
        if not CYRILLIC.search(summary):
            problems.append(f"{label}: summary не на русском ({summary!r})")
        default = _default_summary(names.get((path, method)))
        if default is not None and summary == default:
            problems.append(f"{label}: summary совпадает с автогенерацией ({default!r})")
    assert not problems, "\n".join(problems)


def test_operations_have_description(app: FastAPI) -> None:
    problems = [
        f"{method.upper()} {path}: пустое description"
        for method, path, operation in _operations(app)
        if not str(operation.get("description") or "").strip()
    ]
    assert not problems, "\n".join(problems)


def test_parameters_have_description(app: FastAPI) -> None:
    problems: list[str] = []
    for method, path, operation in _operations(app):
        for parameter in operation.get("parameters") or []:
            if str(parameter.get("description") or "").strip():
                continue
            location = parameter.get("in")
            problems.append(
                f"{method.upper()} {path}: {location}-параметр {parameter.get('name')} без description"
            )
    assert not problems, "\n".join(problems)


def test_schema_properties_have_description(app: FastAPI) -> None:
    problems: list[str] = []
    for name, schema in app.openapi()["components"]["schemas"].items():
        for prop, prop_schema in (schema.get("properties") or {}).items():
            if not _description(prop_schema):
                problems.append(f"{name}.{prop}")
    assert not problems, "Свойства без description:\n" + "\n".join(problems)


def test_enum_schemas_describe_their_values(app: FastAPI) -> None:
    problems = [
        name
        for name, schema in app.openapi()["components"]["schemas"].items()
        if schema.get("enum") and not str(schema.get("description") or "").strip()
    ]
    assert not problems, "Enum без описания значений:\n" + "\n".join(problems)


def test_operation_tags_are_documented(app: FastAPI) -> None:
    documented = {
        str(tag.get("name"))
        for tag in app.openapi().get("tags") or []
        if str(tag.get("description") or "").strip()
    }
    problems = sorted(
        {
            tag
            for _, _, operation in _operations(app)
            for tag in operation.get("tags") or []
            if tag not in documented
        }
    )
    assert not problems, "Теги без описания в openapi_tags:\n" + "\n".join(problems)


def test_info_documents_auth_and_error_format(app: FastAPI) -> None:
    description = str(app.openapi()["info"].get("description") or "")
    assert description.strip(), "info.description пуст"
    for marker in ("Bearer", "/api/auth/login", '"error"'):
        assert marker in description, f"info.description не упоминает {marker}"


def test_validation_responses_use_project_envelope(app: FastAPI) -> None:
    """Значения 422 описаны моделью проекта, а не встроенной схемой FastAPI.

    Каждая операция с параметрами или телом обязана объявить 422 сама: без этого FastAPI
    подставит недокументированную ``HTTPValidationError`` и та попадёт в контракт.
    """
    schemas = app.openapi()["components"]["schemas"]
    assert "HTTPValidationError" not in schemas
    assert "ValidationError" not in schemas
    for method, path, operation in _operations(app):
        if "parameters" in operation or "requestBody" in operation:
            assert "422" in operation["responses"], f"{method.upper()} {path}: не объявлен ответ 422"
