"""Runtime configuration validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from research_panel.core.config import DEFAULT_SECRET_KEY, Settings

BASE: dict[str, str] = {
    "admin_email": "admin@example.com",
    "admin_password": "admin-password",
    "mcp_token": "mcp-token-0123456789",
    "secret_key": "test-secret-key-0123456789abcdef0123456789",
    "database_url": "postgresql+asyncpg://user:pass@localhost:5432/db",
}


def test_secret_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)
    payload = {key: value for key, value in BASE.items() if key != "secret_key"}

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **payload)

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
        Settings(_env_file=None, **payload)

    message = str(error.value)
    assert env_name in message
    assert stub not in message


def test_valid_settings_are_accepted() -> None:
    settings = Settings(_env_file=None, **BASE)

    assert settings.secret_key.get_secret_value() == BASE["secret_key"]
