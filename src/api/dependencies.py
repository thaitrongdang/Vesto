"""Dependency injection container, optional API-key auth, Redis rate limiting & JSON cache helpers."""

from __future__ import annotations

import hmac
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import Depends, HTTPException, Request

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


async def verify_api_access(request: Request, container: ContainerDep) -> None:
    """Enforce constant-time Bearer / X-API-Key authentication whenever `API_ACCESS_KEY` is set."""
    expected_secret = container.settings.api_access_key
    if expected_secret is None:
        return

    expected = expected_secret.get_secret_value().strip()
    if not expected:
        return

    provided = (request.headers.get("X-API-Key") or "").strip()
    if not provided:
        auth_header = (request.headers.get("Authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Authentication required: supply valid X-API-Key or Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def enforce_rate_limit(request: Request, container: ContainerDep) -> None:
    """Apply Redis-backed per-IP fixed-window rate limiting on expensive LLM/upload routes."""
    if container.redis is None:
        return

    limit = container.settings.rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    bucket = f"vesto:rl:{request.url.path}:{client_ip}"
    try:
        current = int(await container.redis.incr(bucket))
        if current == 1:
            await container.redis.expire(bucket, 60)
        if current > limit:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please retry in 60 seconds.",
                headers={"Retry-After": "60"},
            )
    except HTTPException:
        raise
    except Exception:
        logger.debug("redis_rate_limit_skipped", bucket=bucket, exc_info=True)


AuthDep = Annotated[None, Depends(verify_api_access)]
RateLimitDep = Annotated[None, Depends(enforce_rate_limit)]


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
