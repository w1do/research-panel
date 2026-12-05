"""Transport configuration of the MCP server."""

from __future__ import annotations

from pydantic import SecretStr
from research_panel.core.config import Settings

from research_panel_mcp.config import DEFAULT_ALLOWED_HOSTS, McpConfig, parse_allowed_hosts


def _settings(token: str) -> Settings:
    return Settings(
        admin_email="admin@example.com",
        admin_password=SecretStr("admin-password"),
        mcp_token=SecretStr(token),
        secret_key=SecretStr("test-secret-key-0123456789abcdef0123456789"),
        database_url="postgresql+asyncpg://user:pass@localhost:5432/db",
    )


def _config(allowed_hosts: tuple[str, ...], token: str = "token-0123456789") -> McpConfig:
    return McpConfig(
        host="127.0.0.1",
        port=8091,
        allowed_hosts=allowed_hosts,
        settings=_settings(token),
    )


def test_default_hosts_are_local_and_accept_any_port() -> None:
    assert parse_allowed_hosts(None) == DEFAULT_ALLOWED_HOSTS
    assert parse_allowed_hosts("  ") == DEFAULT_ALLOWED_HOSTS
    assert parse_allowed_hosts("localhost, 127.0.0.1 ,mcp-server") == (
        "localhost",
        "127.0.0.1",
        "mcp-server",
    )


def test_defaults_enable_dns_rebinding_protection() -> None:
    config = _config(DEFAULT_ALLOWED_HOSTS)

    assert config.dns_rebinding_protection is True


def test_star_disables_host_validation() -> None:
    config = _config(parse_allowed_hosts("*"))

    assert config.dns_rebinding_protection is False


def test_token_is_hidden_from_repr() -> None:
    token = "secret-token-0123456789"
    config = _config(DEFAULT_ALLOWED_HOSTS, token=token)

    assert token not in repr(config)
