"""Bearer-token gate for the MCP endpoint.

The middleware sits in front of the streamable HTTP transport, so a request
without a valid token never reaches the MCP protocol handler and no tool runs.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Collection
from typing import Any

from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

UNAUTHORIZED_CODE = "unauthorized"
UNAUTHORIZED_MESSAGE = "Неверный или отсутствующий токен MCP"
BEARER_SCHEME = "bearer"


class BearerAuthMiddleware:
    """Reject HTTP requests without a valid ``Authorization: Bearer`` token."""

    def __init__(
        self,
        app: ASGIApp,
        token: str,
        *,
        public_paths: Collection[str] = (),
    ) -> None:
        self.app = app
        self._expected = token.encode("utf-8")
        self._public_paths = frozenset(public_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._is_open(scope):
            await self.app(scope, receive, send)
            return
        if not self._is_authorized(scope):
            await _unauthorized(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _is_open(self, scope: Scope) -> bool:
        return scope.get("path") in self._public_paths

    def _is_authorized(self, scope: Scope) -> bool:
        header = Headers(scope=scope).get("authorization")
        if not header:
            return False
        scheme, _, candidate = header.partition(" ")
        if scheme.lower() != BEARER_SCHEME:
            return False
        token = candidate.strip()
        if not token:
            return False
        return hmac.compare_digest(token.encode("utf-8"), self._expected)


async def _unauthorized(scope: Scope, receive: Receive, send: Send) -> None:
    payload: dict[str, Any] = {"error": {"code": UNAUTHORIZED_CODE, "message": UNAUTHORIZED_MESSAGE}}
    response = Response(
        content=json.dumps(payload, ensure_ascii=False),
        status_code=401,
        headers={"WWW-Authenticate": "Bearer"},
        media_type="application/json",
    )
    await response(scope, receive, send)
