"""Fixtures: a dedicated test database and the real MCP server over HTTP."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import threading
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

import httpx
import psycopg
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent
from psycopg import sql
from pydantic import SecretStr
from research_panel.core.config import Settings
from research_panel.core.db import Database, to_sync_database_url
from research_panel.models import Base
from research_panel.models.audit_log import AuditLog
from research_panel.models.project import Project
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.types import ASGIApp

from research_panel_mcp.config import McpConfig
from research_panel_mcp.server import create_app
from tests.fakes import FakeDispatcher

TEST_DATABASE_URL = os.environ.get(
    "MCP_TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:test@127.0.0.1:55432/research_panel_mcp_test",
)
MCP_TOKEN = "mcp-token-0123456789"
WRONG_TOKEN = "wrong-mcp-token-0123456789"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "admin-password"
SECRET_KEY = "test-secret-key-0123456789abcdef0123456789"
SERVER_START_TIMEOUT = 15.0


def _sync_dsn(*, database: str | None = None) -> str:
    """Render the async URL as a libpq connection string for psycopg."""
    parsed = make_url(to_sync_database_url(TEST_DATABASE_URL))
    if database is not None:
        parsed = parsed.set(database=database)
    return parsed.set(drivername="postgresql").render_as_string(hide_password=False)


async def _create_schema() -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def database_url() -> str:
    """Recreate the dedicated MCP test database with the backend schema once."""
    database_name = make_url(TEST_DATABASE_URL).database
    if database_name is None:
        message = "MCP_TEST_DATABASE_URL должен указывать на базу данных"
        raise RuntimeError(message)
    with psycopg.connect(_sync_dsn(database="postgres"), autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database_name))
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
    asyncio.run(_create_schema())
    return TEST_DATABASE_URL


@pytest.fixture
async def database(database_url: str) -> AsyncIterator[Database]:
    """Database handle used by tests to inspect persisted state."""
    handle = Database.create(database_url)
    try:
        yield handle
    finally:
        await handle.dispose()


@pytest.fixture(scope="session")
def backend_settings(database_url: str) -> Settings:
    """Backend settings shared by the server and the records written in tests."""
    return Settings(
        admin_email=ADMIN_EMAIL,
        admin_password=SecretStr(ADMIN_PASSWORD),
        mcp_token=SecretStr(MCP_TOKEN),
        secret_key=SecretStr(SECRET_KEY),
        database_url=database_url,
        task_mode="inline",
    )


@pytest.fixture(scope="session")
def fake_dispatcher() -> FakeDispatcher:
    """Dispatcher recording the work queued by the tools."""
    return FakeDispatcher()


@pytest.fixture(autouse=True)
async def clean_tables(database: Database, fake_dispatcher: FakeDispatcher) -> None:
    """Start every test with empty application tables and a clean dispatcher."""
    fake_dispatcher.reset()
    table_names = ", ".join(Base.metadata.tables)
    async with database.session() as session:
        await session.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
        await session.commit()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _wait_until_started(server: uvicorn.Server, thread: threading.Thread) -> None:
    deadline = time.monotonic() + SERVER_START_TIMEOUT
    while time.monotonic() < deadline:
        if server.started:
            return
        if not thread.is_alive():
            message = "uvicorn завершился до старта"
            raise RuntimeError(message)
        time.sleep(0.02)
    message = f"MCP-сервер не поднялся за {SERVER_START_TIMEOUT} секунд"
    raise RuntimeError(message)


@contextmanager
def serve(app: ASGIApp) -> Iterator[str]:
    """Serve an ASGI application with uvicorn in a background thread."""
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_until_started(server, thread)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=SERVER_START_TIMEOUT)


@pytest.fixture(scope="session")
def server_url(
    database_url: str,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> Iterator[str]:
    """Run the ASGI application under uvicorn in a background thread."""
    port = _free_port()
    app = create_app(
        McpConfig(
            host="127.0.0.1",
            port=port,
            allowed_hosts=("127.0.0.1",),
            settings=backend_settings,
        ),
        dispatcher=fake_dispatcher,
    )
    with serve(app) as url:
        yield url


@pytest.fixture
async def http_client(server_url: str) -> AsyncIterator[httpx.AsyncClient]:
    """Plain HTTP client pointed at the running server."""
    async with httpx.AsyncClient(base_url=server_url) as client:
        yield client


@asynccontextmanager
async def mcp_client(server_url: str) -> AsyncIterator[ClientSession]:
    """Open an initialised MCP session through the official streamable HTTP client."""
    async with (
        httpx.AsyncClient(
            headers={"Authorization": f"Bearer {MCP_TOKEN}"},
            timeout=httpx.Timeout(60.0),
        ) as http_client,
        streamable_http_client(
            f"{server_url}/mcp",
            http_client=http_client,
            terminate_on_close=False,
        ) as (read_stream, write_stream, _),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        yield session


def text_of(result: CallToolResult) -> str:
    """Concatenate the text blocks of a tool result."""
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))


def payload_of(result: CallToolResult) -> Any:
    """Decode the structured payload of a successful tool result."""
    assert not result.isError, text_of(result)
    structured = result.structuredContent
    if structured is None:
        return json.loads(text_of(result))
    if set(structured) == {"result"}:
        return structured["result"]
    return structured


async def call_tool(session: ClientSession, name: str, arguments: dict[str, Any]) -> Any:
    """Call a tool that must succeed and return its JSON payload."""
    return payload_of(await session.call_tool(name, arguments))


async def count_projects(database: Database) -> int:
    """Return the number of project rows."""
    async with database.session() as session:
        total = await session.scalar(select(func.count()).select_from(Project))
    return int(total or 0)


async def audit_actions(database: Database) -> list[tuple[str, str]]:
    """Return ``(actor, action)`` pairs of the audit trail in insertion order."""
    entries = await audit_entries(database)
    return [(entry["actor"], entry["action"]) for entry in entries]


async def audit_entries(database: Database) -> list[dict[str, Any]]:
    """Return audit rows with the actor, action, entity and entity id."""
    async with database.session() as session:
        rows = await session.execute(
            select(
                AuditLog.actor,
                AuditLog.action,
                AuditLog.entity,
                AuditLog.entity_id,
            ).order_by(AuditLog.id)
        )
        return [
            {
                "actor": str(actor),
                "action": action,
                "entity": entity,
                "entity_id": entity_id,
            }
            for actor, action, entity, entity_id in rows.all()
        ]
