"""Helpers for provider tests with mocked HTTP transports."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

import httpx

MockHandler = (
    Callable[[httpx.Request], httpx.Response] | Callable[[httpx.Request], Coroutine[Any, Any, httpx.Response]]
)


class RecordingSleep:
    """Sleep replacement that records delays instead of waiting."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.calls.append(delay)


def mock_client(handler: MockHandler) -> httpx.AsyncClient:
    """Build an async client backed by a mock transport."""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def json_response(
    payload: object,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Build a JSON HTTP response."""
    return httpx.Response(status, json=payload, headers=headers)


def text_response(
    text: str,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Build a plain text HTTP response."""
    return httpx.Response(status, text=text, headers=headers)
