"""Contract tests: every Keys.so adapter call against the official OpenAPI document."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import httpx
import pytest

from research_panel.providers import keysso
from research_panel.providers.http import RateLimiter
from research_panel.providers.keysso import KeysSoProvider
from research_panel.services.regions import REGIONS
from tests.provider_utils import json_response, mock_client

SPEC_PATH = Path(__file__).resolve().parents[2] / "docs" / "reference" / "keysso-openapi.json"
AUTH_HEADER = "X-Keyso-TOKEN"
SORT_PATTERN = re.compile(r"^[A-Za-z0-9_]+(?:\|(?:asc|desc))(?:,[A-Za-z0-9_]+(?:\|(?:asc|desc)))?$")
RATE_LIMIT_PATTERN = re.compile(r"(\d+)\s+запросов в\s+(\d+)\s+секунд")

Spec = dict[str, Any]


@dataclass(frozen=True)
class Call:
    """One adapter call and the documented response fields it reads."""

    name: str
    path: str
    method: str
    response_fields: tuple[str, ...]
    invoke: Callable[[KeysSoProvider], Awaitable[Any]]


CALLS: tuple[Call, ...] = (
    Call(
        name="organic_keywords",
        path="/report/simple/organic/keywords",
        method="GET",
        response_fields=("data[].word", "data[].pos", "data[].ws", "data[].url"),
        invoke=lambda provider: provider.organic_keywords("example.ru", base="msk", limit=25),
    ),
    Call(
        name="keyword_dashboard",
        path="/report/simple/keyword_dashboard",
        method="GET",
        response_fields=("ws", "top[].domain", "top[].pos", "top[].url"),
        invoke=lambda provider: provider.keyword_dashboard("пластиковые окна", base="msk"),
    ),
    Call(
        name="similar_keys",
        path="/report/simple/similarkeys",
        method="GET",
        response_fields=("data[].word", "data[].ws"),
        invoke=lambda provider: provider.similar_keys("пластиковые окна", base="msk", limit=25),
    ),
    Call(
        name="competitor_domains",
        path="/report/simple/organic/concurents",
        method="GET",
        response_fields=("data[].name", "data[].theme", "data[].cnt", "data[].pagesinindex", "data[].vis"),
        invoke=lambda provider: provider.competitor_domains("example.ru", base="msk", top=10, limit=25),
    ),
    Call(
        name="check_connection",
        path="/limits/all",
        method="GET",
        response_fields=("apiRequest.limit", "apiRequest.usedLimit"),
        invoke=lambda provider: provider.check_connection(),
    ),
)


def load_spec() -> Spec:
    """Load the official Keys.so OpenAPI document, failing when it is missing."""
    if not SPEC_PATH.is_file():
        pytest.fail(f"Keys.so OpenAPI document is missing: {SPEC_PATH}")
    document: Spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    return document


def resolve_ref(spec: Spec, node: Spec) -> Spec:
    """Resolve a local ``$ref`` chain into its target node."""
    while "$ref" in node:
        target: Any = spec
        for part in node["$ref"].lstrip("#/").split("/"):
            target = target[part]
        node = target
    return node


def operation(spec: Spec, path: str, method: str) -> Spec:
    """Return the documented operation for a path and method."""
    path_item = spec["paths"].get(path)
    assert path_item is not None, f"{method} {path} is not documented in the Keys.so spec"
    op = path_item.get(method.lower())
    assert op is not None, f"{method} {path} is not documented in the Keys.so spec"
    return cast(Spec, op)


def query_parameters(spec: Spec, op: Spec) -> dict[str, Spec]:
    """Return the query parameters declared by an operation."""
    declared: dict[str, Spec] = {}
    for raw in op.get("parameters", []):
        parameter = resolve_ref(spec, raw)
        if parameter["in"] == "query":
            declared[parameter["name"]] = parameter
    return declared


def response_schema(spec: Spec, op: Spec, status: str = "200") -> Spec:
    """Return the JSON schema of a documented response."""
    content = op["responses"][status]["content"]["application/json"]
    return resolve_ref(spec, content["schema"])


def schema_example(spec: Spec, schema: Spec) -> Any:
    """Build a payload sample from the documented examples of a schema."""
    schema = resolve_ref(spec, schema)
    if "example" in schema:
        return schema["example"]
    properties = schema.get("properties")
    if properties:
        return {name: schema_example(spec, child) for name, child in properties.items()}
    if schema.get("type") == "array":
        return [schema_example(spec, schema.get("items", {}))]
    if schema.get("enum"):
        return schema["enum"][0]
    return None


def documented_field_names(spec: Spec, schema: Spec) -> set[str]:
    """Collect property names of a response schema, including array items."""
    schema = resolve_ref(spec, schema)
    names: set[str] = set()
    for name, child in (schema.get("properties") or {}).items():
        names.add(name)
        names |= documented_field_names(spec, child)
    items = schema.get("items")
    if isinstance(items, dict):
        names |= documented_field_names(spec, items)
    return names


def schema_at_path(spec: Spec, schema: Spec, path: str) -> Spec | None:
    """Resolve a dotted field path (``data[].word``) inside a response schema."""
    node = resolve_ref(spec, schema)
    for raw in path.split("."):
        name, _, index = raw.partition("[")
        if name:
            properties = node.get("properties") or {}
            if name not in properties:
                return None
            node = resolve_ref(spec, properties[name])
        if index:
            items = node.get("items")
            if not isinstance(items, dict):
                return None
            node = resolve_ref(spec, items)
    return node


def handler_for(
    payloads: dict[str, Any],
    captured: list[httpx.Request],
) -> Callable[[httpx.Request], httpx.Response]:
    """Build a fake transport that records requests and returns documented payloads."""

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        payload = payloads.get(request.url.path)
        assert payload is not None, f"{request.url.path} is not documented"
        return json_response(payload)

    return handler


def assert_query_parameters(spec: Spec, op: Spec, request: httpx.Request) -> None:
    """Every sent query parameter is declared and every required one is sent."""
    declared = query_parameters(spec, op)
    sent = request.url.params
    for name in sent:
        assert name in declared, f"{request.url.path}: parameter {name!r} is not documented"
    for name, parameter in declared.items():
        if parameter.get("required"):
            assert name in sent, f"{request.url.path}: required parameter {name!r} is missing"


def assert_query_values(spec: Spec, op: Spec, request: httpx.Request) -> None:
    """Sent query values fit the documented types, enums and sort syntax."""
    declared = query_parameters(spec, op)
    sortable = documented_field_names(spec, response_schema(spec, op))
    for name, value in request.url.params.items():
        schema = resolve_ref(spec, declared[name]["schema"])
        enum = schema.get("enum")
        if enum is not None:
            assert value in {str(item) for item in enum}, f"{name}={value!r} is not documented"
        if schema.get("type") == "integer":
            assert int(value) >= 1, f"{name} must be a positive integer"
        if name == "sort":
            assert SORT_PATTERN.fullmatch(value), f"sort={value!r} breaks the field|direction syntax"
            for expression in value.split(","):
                field = expression.split("|")[0]
                assert field in sortable, f"{field!r} is not a documented report field"
        if schema.get("type") == "string" and name != "sort":
            assert value.strip(), f"{name} must not be empty"


def assert_auth_header(spec: Spec, op: Spec, request: httpx.Request) -> None:
    """The adapter authenticates with the documented security scheme name."""
    scheme = spec["components"]["securitySchemes"][AUTH_HEADER]
    assert scheme["in"] == "header"
    assert scheme["name"] == AUTH_HEADER
    assert any(AUTH_HEADER in requirement for requirement in op.get("security") or [])
    assert request.headers.get(scheme["name"])


def assert_response_fields(spec: Spec, op: Spec, call: Call) -> None:
    """Every response field the adapter reads is documented in the 200 schema."""
    schema = response_schema(spec, op)
    for field in call.response_fields:
        assert schema_at_path(spec, schema, field) is not None, (
            f"{call.name}: field {field!r} is not documented in the 200 response"
        )


def assert_parsed_response(call: Call, payload: Any, result: Any) -> None:
    """Documented example values reach the provider data types."""
    if call.name == "organic_keywords":
        rows = payload["data"]
        assert [item.keyword for item in result] == [row["word"] for row in rows]
        assert [item.volume for item in result] == [row["ws"] for row in rows]
        assert [item.url for item in result] == [row["url"] for row in rows]
        assert [item.position for item in result] == [row["pos"] or None for row in rows]
        assert {item.source for item in result} == {keysso.NAME}
    elif call.name == "similar_keys":
        rows = payload["data"]
        assert [item.keyword for item in result] == [row["word"] for row in rows]
        assert [item.volume for item in result] == [row["ws"] for row in rows]
    elif call.name == "keyword_dashboard":
        top = payload["top"]
        assert result.volume == payload["ws"]
        assert [item.domain for item in result.top] == [row["domain"] for row in top]
        assert [item.position for item in result.top] == [row["pos"] or None for row in top]
        assert [item.url for item in result.top] == [row["url"] for row in top]
    elif call.name == "competitor_domains":
        rows = payload["data"]
        assert [item.domain for item in result] == [row["name"] for row in rows]
        assert [item.theme for item in result] == [row["theme"] for row in rows]
        assert [item.common_keywords for item in result] == [row["cnt"] for row in rows]
        assert [item.pages_in_index for item in result] == [row["pagesinindex"] for row in rows]
        assert [item.visibility for item in result] == [row["vis"] for row in rows]
    else:
        request_block = payload["apiRequest"]
        assert result.status == "ok"
        assert str(request_block["limit"] - request_block["usedLimit"]) in result.message


async def test_adapter_calls_match_specification() -> None:
    spec = load_spec()
    assert spec["servers"][0]["url"] == keysso.BASE_URL
    payloads = {
        call.path: schema_example(spec, response_schema(spec, operation(spec, call.path, call.method)))
        for call in CALLS
    }
    captured: list[httpx.Request] = []
    results: list[Any] = []
    async with mock_client(handler_for(payloads, captured)) as client:
        provider = KeysSoProvider("token", client=client)
        for call in CALLS:
            results.append(await call.invoke(provider))

    assert len(captured) == len(CALLS)
    for call, request, result in zip(CALLS, captured, results, strict=True):
        op = operation(spec, call.path, call.method)
        assert request.method == call.method
        assert request.url.path == call.path
        assert_query_parameters(spec, op, request)
        assert_query_values(spec, op, request)
        assert_auth_header(spec, op, request)
        assert_response_fields(spec, op, call)
        assert_parsed_response(call, payloads[call.path], result)


def test_documented_statuses_cover_adapter_handling() -> None:
    spec = load_spec()
    for call in CALLS:
        op = operation(spec, call.path, call.method)
        responses = op["responses"]
        assert "200" in responses
        assert "401" in responses
        assert "429" in responses
        assert "Retry-After" in resolve_ref(spec, responses["429"])["description"]
        if call.name != "check_connection":
            assert "404" in responses, f"{call.name}: 404 is expected to mean 'not found'"
    assert "402" in spec["components"]["responses"]

    dashboard = operation(spec, "/report/simple/keyword_dashboard", "GET")
    prepared = resolve_ref(spec, dashboard["responses"]["202"])
    assert "Повторите запрос позже" in prepared["description"]
    for call in CALLS:
        if call.path not in {"/report/simple/keyword_dashboard", "/report/simple/organic/concurents"}:
            assert "202" not in operation(spec, call.path, call.method)["responses"]


def test_regions_use_documented_bases() -> None:
    spec = load_spec()
    base = resolve_ref(spec, spec["components"]["parameters"]["defaultBase"]["schema"])
    allowed = {str(code) for code in base["enum"]}
    assert {region.keysso_base for region in REGIONS} == allowed
    assert {region.code for region in REGIONS} == allowed


def test_rate_limit_matches_specification() -> None:
    spec = load_spec()
    description = next(tag["description"] for tag in spec["tags"] if tag["name"] == "Описание")
    match = RATE_LIMIT_PATTERN.search(description)
    assert match is not None, "the spec no longer documents the API rate limit"
    assert KeysSoProvider.rate_limit_calls == int(match.group(1))
    assert KeysSoProvider.rate_limit_period == float(match.group(2))


async def test_default_limiter_follows_documented_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[tuple[int, float]] = []

    class SpyLimiter(RateLimiter):
        def __init__(self, max_calls: int, period: float) -> None:
            created.append((max_calls, period))
            super().__init__(max_calls, period)

    monkeypatch.setattr(keysso, "RateLimiter", SpyLimiter)
    async with mock_client(lambda request: json_response({})) as client:
        KeysSoProvider("token", client=client)

    assert created == [(KeysSoProvider.rate_limit_calls, KeysSoProvider.rate_limit_period)]
