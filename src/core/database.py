"""Async SQLAlchemy 2.0 database manager and Redis client factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool


class DatabaseManager:
    """Manages an async SQLAlchemy engine and transactional session lifecycle."""

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        self._database_url = database_url
        engine_kwargs: dict[str, object] = {"echo": echo}

        if database_url.startswith("sqlite") and ":memory:" in database_url:
            engine_kwargs["poolclass"] = StaticPool
            engine_kwargs["connect_args"] = {"check_same_thread": False}
        elif not database_url.startswith("sqlite"):
            engine_kwargs["pool_pre_ping"] = True

        self._engine: AsyncEngine = create_async_engine(database_url, **engine_kwargs)
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        """Return the underlying AsyncEngine."""
        return self._engine

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an async transactional session with automatic commit/rollback."""
        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        """Close all pooled database connections cleanly."""
        await self._engine.dispose()


def create_redis_client(redis_url: str) -> Redis:
    """Build an async Redis client with fail-fast timeouts and UTF-8 string decoding."""
    return Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=2.0,
        socket_timeout=2.0,
    )
