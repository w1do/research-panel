"""Runtime configuration validation."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from research_panel.core.config import DEFAULT_SECRET_KEY, Settings

BASE: dict[str, Any] = {
    "admin_email": "admin@example.com",
    "admin_password": "admin-password",
    "mcp_token": "mcp-token-0123456789",
    "secret_key": "test-secret-key-0123456789abcdef0123456789",
    "database_url": "postgresql+asyncpg://user:pass@localhost:5432/db",
}


def _settings(**overrides: Any) -> Settings:
    """Build settings from the base payload without reading the repository .env file."""
    payload: dict[str, Any] = {**BASE, "_env_file": None}
    payload.update(overrides)
    return Settings(**payload)


def test_secret_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)
    payload = {key: value for key, value in BASE.items() if key != "secret_key"}

    with pytest.raises(ValidationError) as error:
        Settings(**{**payload, "_env_file": None})

    assert "secret_key" in str(error.value)


@pytest.mark.parametrize(
    ("field", "env_name", "stub"),
    [
        ("secret_key", "SECRET_KEY", DEFAULT_SECRET_KEY),
        ("admin_password", "ADMIN_PASSWORD", "change-me-admin-password"),
        ("mcp_token", "MCP_TOKEN", "change-me-mcp-token"),
    ],
)
def test_stub_secrets_are_rejected(
    field: str,
    env_name: str,
    stub: str,
) -> None:
    payload = {**BASE, field: stub}

    with pytest.raises(ValidationError) as error:
        Settings(**{**payload, "_env_file": None})

    message = str(error.value)
    assert env_name in message
    assert stub not in message


def test_valid_settings_are_accepted() -> None:
    settings = _settings()

    assert settings.secret_key.get_secret_value() == BASE["secret_key"]
