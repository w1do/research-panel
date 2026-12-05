"""Runtime configuration of the MCP server process."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from research_panel.core.config import Settings, get_settings

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8091
DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "mcp-server")
DISABLE_HOST_CHECK = "*"
_MAX_PORT = 65535


@dataclass(frozen=True, slots=True)
class McpConfig:
    """Transport settings plus the backend configuration shared with the API."""

    host: str
    port: int
    allowed_hosts: tuple[str, ...]
    settings: Settings = field(repr=False)

    @property
    def dns_rebinding_protection(self) -> bool:
        """Whether Host header validation is enabled."""
        return self.allowed_hosts != (DISABLE_HOST_CHECK,)

    @property
    def token(self) -> str:
        """MCP bearer token from the shared environment."""
        return self.settings.mcp_token.get_secret_value()

    @property
    def database_url(self) -> str:
        """Database connection string used by the MCP process."""
        return self.settings.database_url

    @classmethod
    def from_env(cls) -> McpConfig:
        """Read the shared backend settings and the ``MCP_*`` transport variables."""
        return cls(
            host=os.environ.get("MCP_HOST", DEFAULT_HOST),
            port=_parse_port(os.environ.get("MCP_PORT")),
            allowed_hosts=parse_allowed_hosts(os.environ.get("MCP_ALLOWED_HOSTS")),
            settings=get_settings(),
        )


def parse_allowed_hosts(value: str | None) -> tuple[str, ...]:
    """Parse a comma separated host list; ``*`` turns the host check off."""
    if value is None or not value.strip():
        return DEFAULT_ALLOWED_HOSTS
    hosts = tuple(host.strip() for host in value.split(",") if host.strip())
    if not hosts:
        return DEFAULT_ALLOWED_HOSTS
    return hosts


def _parse_port(value: str | None) -> int:
    port = int(value) if value else DEFAULT_PORT
    if not 1 <= port <= _MAX_PORT:
        message = f"MCP_PORT вне диапазона 1..{_MAX_PORT}: {port}"
        raise ValueError(message)
    return port
