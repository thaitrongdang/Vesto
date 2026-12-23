"""System health endpoint probing PostgreSQL, Qdrant, Redis, and last Cron sync timestamps."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from typing import Literal

import structlog
from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select, text

from src.api.dependencies import ContainerDep
from src.core.models import NewsArticle, OHLCVDaily

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["health"])

ServiceStatus = Literal["ok", "error", "disabled"]


class HealthServices(BaseModel):
    postgres: ServiceStatus
    qdrant: ServiceStatus
    redis: ServiceStatus


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    environment: str
    services: HealthServices
    last_ohlcv_sync_date: date | None = None
    last_news_sync_at: datetime | None = None


@router.get("/health", response_model=HealthResponse)
async def get_health(container: ContainerDep) -> HealthResponse:
    """Probe PostgreSQL, Qdrant, Redis, and return latest automated market sync timestamps."""
    pg_status: ServiceStatus = "error"
    last_ohlcv_date: date | None = None
    last_news_at: datetime | None = None

    try:
        async with container.db.session() as session:
            await session.execute(text("SELECT 1"))
            pg_status = "ok"
            last_ohlcv_date = (
                await session.execute(select(func.max(OHLCVDaily.trade_date)))
            ).scalar_one_or_none()
            last_news_at = (
                await session.execute(select(func.max(NewsArticle.published_at)))
            ).scalar_one_or_none()
    except Exception:
        logger.warning("health_postgres_probe_failed", exc_info=True)
        pg_status = "error"

    qdrant_status: ServiceStatus = "disabled"
    if container.qdrant is not None:
        try:
            async with asyncio.timeout(3.0):
                await container.qdrant.get_collections()
            qdrant_status = "ok"
        except Exception:
            logger.warning("health_qdrant_probe_failed", exc_info=True)
            qdrant_status = "error"

    redis_status: ServiceStatus = "disabled"
    if container.redis is not None:
        try:
            async with asyncio.timeout(3.0):
                pong = await container.redis.ping()
            redis_status = "ok" if pong else "error"
        except Exception:
            logger.warning("health_redis_probe_failed", exc_info=True)
            redis_status = "error"

    overall: Literal["ok", "degraded"] = (
        "ok"
        if pg_status == "ok" and qdrant_status != "error" and redis_status != "error"
        else "degraded"
    )
    return HealthResponse(
        status=overall,
        version=container.settings.app_version,
        environment=container.settings.app_env,
        services=HealthServices(
            postgres=pg_status,
            qdrant=qdrant_status,
            redis=redis_status,
        ),
        last_ohlcv_sync_date=last_ohlcv_date,
        last_news_sync_at=last_news_at,
    )
