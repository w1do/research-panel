"""Logging configuration and redaction tests."""

from __future__ import annotations

import io
import logging
import sys

import pytest

from research_panel.app import create_app
from research_panel.core.config import Settings
from research_panel.core.logging import RedactionFilter
from research_panel.tasks.celery_app import (
    _init_celeryd_logging,
    setup_celery_logging,
)


def test_redaction_filter_masks_query_key() -> None:
    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        __file__,
        1,
        "GET https://provider.test/search?key=SECRET&q=test",
        None,
        None,
    )

    assert RedactionFilter().filter(record) is True
    assert "SECRET" not in record.getMessage()
    assert "key=***" in record.getMessage()


def test_redaction_filter_masks_authorization_header() -> None:
    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        __file__,
        1,
        "Authorization: Bearer SECRET-TOKEN",
        None,
        None,
    )

    assert RedactionFilter().filter(record) is True
    assert "SECRET-TOKEN" not in record.getMessage()
    assert "Authorization: ***" in record.getMessage()


def test_celery_initialization_attaches_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    _init_celeryd_logging()

    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert any(isinstance(item, RedactionFilter) for handler in root.handlers for item in handler.filters)
    assert logging.getLogger("httpx").level == logging.INFO
    assert logging.getLogger("celery.task").level != logging.CRITICAL
    assert any(isinstance(item, RedactionFilter) for item in logging.getLogger("celery.task").filters)


def test_setup_celery_logging_accepts_level() -> None:
    setup_celery_logging("ERROR")

    assert logging.getLogger().level == logging.ERROR


def test_create_app_uses_settings_log_level(settings: Settings) -> None:
    create_app(settings.model_copy(update={"log_level": "DEBUG"}))

    assert logging.getLogger().level == logging.DEBUG


def test_settings_read_log_level_from_env(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    loaded = Settings(
        admin_email=settings.admin_email,
        admin_password=settings.admin_password,
        mcp_token=settings.mcp_token,
        secret_key=settings.secret_key,
        database_url=settings.database_url,
    )

    assert loaded.log_level == "DEBUG"


def test_configure_logging_is_idempotent() -> None:
    from research_panel.core.logging import configure_logging

    configure_logging("INFO")
    configure_logging("DEBUG")

    assert len(logging.getLogger().handlers) == 1


def test_configure_logging_uses_real_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    from research_panel.core.logging import configure_logging

    monkeypatch.setattr(sys, "stderr", io.StringIO())
    configure_logging("INFO")

    handler = logging.getLogger().handlers[0]
    assert isinstance(handler, logging.StreamHandler)
    assert handler.stream is sys.__stderr__


def test_httpx_args_are_redacted() -> None:
    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        __file__,
        1,
        "HTTP Request: %s %s",
        ("GET", "https://provider.test/search?key=SECRET&api_key=SECRET2&token=SECRET3"),
        None,
    )

    assert RedactionFilter().filter(record) is True
    message = record.getMessage()
    assert "SECRET" not in message
    assert "key=***" in message
    assert "api_key=***" in message
    assert "token=***" in message
