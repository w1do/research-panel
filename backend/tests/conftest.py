"""Shared fixtures: test database, application and authenticated client."""

from __future__ import annotations

import json
import os
import socket
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.app import create_app
from research_panel.core.config import Settings
from research_panel.core.db import Database, to_sync_database_url
from research_panel.core.security import SecretCipher
from research_panel.models.enums import ServiceName
from research_panel.models.service_setting import ServiceSetting

BACKEND_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:test@127.0.0.1:55432/research_panel_test",
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/0")
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "admin-password"
MCP_TOKEN = "mcp-token-0123456789"
SECRET_KEY = "test-secret-key-0123456789abcdef0123456789"

TRUNCATE_TABLES = (
    "audit_log",
    "content_briefs",
    "domain_backlinks",
    "domain_metrics_monthly",
    "keyword_metrics",
    "recommendations",
    "metrics",
    "semrush_insights",
    "snapshots",
    "runs",
    "competitors",
    "key_queries",
    "projects",
    "service_settings",
    "app_settings",
    "provider_spend",
)


def libpq_dsn(url: str, *, database: str | None = None) -> str:
    """Render a SQLAlchemy URL as a libpq connection string for psycopg."""
    parsed = make_url(to_sync_database_url(url))
    if database is not None:
        parsed = parsed.set(database=database)
    return parsed.set(drivername="postgresql").render_as_string(hide_password=False)


def _recreate_database() -> None:
    url = make_url(to_sync_database_url(TEST_DATABASE_URL))
    database_name = url.database
    if database_name is None:
        message = "TEST_DATABASE_URL must point to a database"
        raise RuntimeError(message)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database_name))
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))


def _upgrade_database() -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Recreate the test database and apply all migrations once per session."""
    _recreate_database()
    _upgrade_database()


@pytest.fixture(autouse=True)
def clean_tables(migrated_database: None) -> Iterator[None]:
    """Start every test with empty application tables."""
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL), autocommit=True) as connection:
        connection.execute(
            sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(
                sql.SQL(", ").join(sql.Identifier(table) for table in TRUNCATE_TABLES)
            )
        )
    yield


@pytest.fixture
def settings() -> Settings:
    """Settings pointed at the test database."""
    return Settings(
        admin_email=ADMIN_EMAIL,
        admin_password=SecretStr(ADMIN_PASSWORD),
        mcp_token=SecretStr(MCP_TOKEN),
        secret_key=SecretStr(SECRET_KEY),
        database_url=TEST_DATABASE_URL,
    )


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    """Database handle owned by a single test."""
    handle = Database.create(settings.database_url)
    yield handle
    await handle.dispose()


@pytest.fixture
def app(settings: Settings, database: Database) -> FastAPI:
    """Application wired to the test database."""
    return create_app(settings, database=database)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Unauthenticated HTTP client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
async def token(client: AsyncClient) -> str:
    """Login as the administrator and return the access token."""
    response = await client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


@pytest.fixture
async def auth_client(client: AsyncClient, token: str) -> AsyncClient:
    """HTTP client sending the administrator bearer token."""
    client.headers["Authorization"] = f"Bearer {token}"
    return client


async def create_project(client: AsyncClient, **overrides: Any) -> dict[str, Any]:
    """Create a project through the API and return its payload."""
    payload: dict[str, Any] = {
        "name": "Мой проект",
        "description": "Продвижение услуг",
        "queries": ["seo продвижение", "seo аудит"],
        "region": "Москва",
        "city": "Москва",
        "language": "ru",
        "serp_type": "organic",
        "search_engine": "google",
        "device": "desktop",
        "competitor_criteria": "агентства с блогом",
        "extra_features": {"has_blog": True},
        "monitoring_enabled": False,
    }
    payload.update(overrides)
    response = await client.post("/api/projects", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def competitor_urls(count: int, *, prefix: str = "site") -> list[str]:
    """Build a list of distinct valid competitor URLs."""
    return [f"https://{prefix}{index}.ru" for index in range(count)]


def fixture_json(name: str) -> Any:
    """Load a JSON fixture from the tests/fixtures directory."""
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def fixture_text(name: str) -> str:
    """Load a text fixture from the tests/fixtures directory."""
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def _redis_available() -> bool:
    parsed = urlsplit(TEST_REDIS_URL)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 6379
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


requires_redis = pytest.mark.skipif(not _redis_available(), reason="Redis test container is unavailable")


async def add_service_setting(
    session: AsyncSession,
    settings: Settings,
    service: ServiceName,
    api_key: str | None,
    *,
    api_key_v4: str | None = None,
    api_version: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    enabled: bool = True,
    extra: dict[str, Any] | None = None,
) -> ServiceSetting:
    """Store an encrypted service key for research tests."""
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    values = dict(extra or {})
    if api_key_v4:
        values["api_key_v4_encrypted"] = cipher.encrypt(api_key_v4)
    if api_version is not None:
        values["api_version"] = api_version
    row = ServiceSetting(
        service=service,
        api_key_encrypted=cipher.encrypt(api_key) if api_key else None,
        base_url=base_url,
        model=model,
        enabled=enabled,
        extra=values,
    )
    session.add(row)
    await session.flush()
    await session.commit()
    return row
