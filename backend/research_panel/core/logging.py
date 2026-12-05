"""JSON logging setup for containerised deployments."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

from research_panel.providers.redaction import redact_text


class _PanelHandler(logging.StreamHandler[TextIO]):
    """JSON stream handler writing to the real process stderr."""


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(tz=UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


_AUTHORIZATION_RE = re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*)([^\r\n]+)")


class RedactionFilter(logging.Filter):
    """Masks credentials in fully formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            return True
        redacted = _AUTHORIZATION_RE.sub(r"\1***", message)
        redacted = redact_text(redacted)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def attach_redaction(logger: logging.Logger | None = None) -> None:
    """Attach redaction to handlers and client/celery loggers."""
    target = logger or logging.getLogger()
    handlers = [*target.handlers, *logging.getLogger().handlers]
    for handler in handlers:
        if not any(isinstance(existing, RedactionFilter) for existing in handler.filters):
            handler.addFilter(RedactionFilter())
    for name in ("httpx", "httpcore", "celery", "celery.task"):
        client_logger = logging.getLogger(name)
        if not any(isinstance(existing, RedactionFilter) for existing in client_logger.filters):
            client_logger.addFilter(RedactionFilter())
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.INFO)


def configure_logging(level: str = "INFO") -> None:
    """Configure the root logger to emit JSON lines without duplicate handlers."""
    root = logging.getLogger()
    stream = sys.__stderr__ or sys.stderr
    handler = next(
        (item for item in root.handlers if isinstance(item, _PanelHandler)),
        None,
    )
    if handler is None:
        handler = _PanelHandler(stream)
    else:
        handler.setStream(stream)
    handler.setFormatter(JsonFormatter())
    if not any(isinstance(item, RedactionFilter) for item in handler.filters):
        handler.addFilter(RedactionFilter())
    for existing in list(root.handlers):
        if existing is not handler:
            root.removeHandler(existing)
    if handler not in root.handlers:
        root.addHandler(handler)
    root.setLevel(level.upper())
    attach_redaction(root)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
