"""Dependency injection container and resilient Redis JSON cache helpers for FastAPI."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import Depends, Request

from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.tracing import VestoTracer

logger = structlog.get_logger(__name__)

DocumentIngestFn = Callable[[Path, str, str, int, str], Awaitable[int]]


@dataclass(slots=True)
class AppContainer:
    """Explicit runtime dependency container attached to `app.state.container`."""

    settings: Settings
    db: DatabaseManager
    qdrant: Any | None = None
    redis: Any | None = None
    tracer: VestoTracer | None = None
    graph: Any | None = None
    scheduler: Any | None = None
    forensic_diff_engine: Any | None = None
    ingest_handler: DocumentIngestFn | None = None


def get_container(request: Request) -> AppContainer:
    """FastAPI dependency returning the active AppContainer."""
    container: AppContainer = request.app.state.container
    return container


ContainerDep = Annotated[AppContainer, Depends(get_container)]


async def cache_get_json(redis_client: Any | None, key: str) -> Any | None:
    """Read and deserialize a JSON payload from Redis, degrading cleanly on errors."""
    if redis_client is None:
        return None
    try:
        raw = await redis_client.get(key)
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        logger.debug("redis_cache_get_failed", cache_key=key, exc_info=True)
        return None


async def cache_set_json(
    redis_client: Any | None,
    key: str,
    payload: Any,
    *,
    ttl_seconds: int = 300,
) -> None:
    """Serialize and cache a JSON payload in Redis with TTL, ignoring transient cache outages."""
    if redis_client is None:
        return
    try:
        serialized = json.dumps(payload, ensure_ascii=False, default=str)
        await redis_client.set(key, serialized, ex=ttl_seconds)
    except Exception:
        logger.debug("redis_cache_set_failed", cache_key=key, exc_info=True)
