"""Async database engine and session factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


def to_sync_database_url(url: str) -> str:
    """Translate an async SQLAlchemy URL to its synchronous counterpart."""
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql+asyncpg://")
    return url


class Database:
    """Owns the engine and session factory for the process."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            engine,
            expire_on_commit=False,
            autoflush=False,
        )

    @classmethod
    def create(cls, database_url: str, *, use_null_pool: bool = False) -> Database:
        """Create a database handle from a SQLAlchemy URL."""
        poolclass = NullPool if use_null_pool else None
        engine = create_async_engine(database_url, pool_pre_ping=True, poolclass=poolclass)
        return cls(engine)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a session scoped to one unit of work."""
        async with self.session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        """Release pooled connections."""
        await self.engine.dispose()
