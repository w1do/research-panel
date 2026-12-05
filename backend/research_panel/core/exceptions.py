"""Domain exceptions shared by services, the API and the MCP server."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Base class for expected domain failures."""

    code = "domain_error"
    http_status = 400

    def __init__(self, message: str, *, details: Any = None, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        if code is not None:
            self.code = code


class NotFound(DomainError):
    """Requested entity does not exist."""

    code = "not_found"
    http_status = 404


class ValidationFailed(DomainError):
    """Input violates a domain rule."""

    code = "validation_failed"
    http_status = 422


class LimitExceeded(ValidationFailed):
    """Input exceeds a configured domain limit."""

    code = "limit_exceeded"


class Unauthorized(DomainError):
    """Caller is not authenticated."""

    code = "unauthorized"
    http_status = 401


class Conflict(DomainError):
    """Request conflicts with the current state."""

    code = "conflict"
    http_status = 409


class SpendLimitExceeded(DomainError):
    """Monthly provider spend limit is exhausted."""

    code = "spend_limit_exceeded"
    http_status = 429


class UpstreamError(DomainError):
    """External service failed to answer a synchronous request."""

    code = "provider_error"
    http_status = 502
