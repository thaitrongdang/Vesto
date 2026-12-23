"""Unit tests for Langfuse/OTel Tracing, FastAPI Lifespan, Security Headers & /health (Task 25)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import fakeredis.aioredis
import httpx
import pytest

from src.api.dependencies import AppContainer
from src.api.main import create_app
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.models import Base, NewsArticle, OHLCVDaily
from src.core.tracing import VestoTracer, mask_sensitive_telemetry


class _FakeQdrantClient:
    def __init__(self, *, healthy: bool = True) -> None:
        self._healthy = healthy

    async def get_collections(self) -> Any:
        if not self._healthy:
            raise ConnectionError("Qdrant down")
        return {"collections": []}

    async def close(self) -> None:
        return None


@pytest.mark.unit
def test_vesto_tracer_degrades_safely_to_noop_when_keys_missing() -> None:
    """Offline/local runs without Langfuse keys operate cleanly with zero network side effects."""
    settings = Settings(langfuse_public_key=None, langfuse_secret_key=None)
    tracer = VestoTracer.from_settings(settings)

    assert tracer.enabled is False
    assert tracer.build_langchain_callback(job_id="j1", ticker="FPT", mode="FULL_REPORT") is None

    # Recording custom scores in no-op mode never raises
    tracer.record_analysis_scores(
        trace_id="trace-1",
        critic_first_pass=True,
        stage1_caught_math_error=0,
        ragas_faithfulness=0.98,
    )
    tracer.flush()


@pytest.mark.unit
def test_vesto_tracer_records_three_custom_scores_when_client_injected() -> None:
    """Enabled tracer emits all 3 Blueprint v3 custom scores with exact names and numeric values."""
    recorded: list[dict[str, Any]] = []

    class _FakeLangfuseClient:
        def create_score(self, **kwargs: Any) -> None:
            recorded.append(kwargs)

        def flush(self) -> None:
            return None

    tracer = VestoTracer(client=_FakeLangfuseClient(), enabled=True)
    tracer.record_analysis_scores(
        trace_id="trace-abc",
        critic_first_pass=True,
        stage1_caught_math_error=2,
        ragas_faithfulness=0.96,
    )

    by_name = {entry["name"]: entry for entry in recorded}
    assert by_name["critic_first_pass"]["value"] == 1.0
    assert by_name["stage1_caught_math_error"]["value"] == 2.0
    assert by_name["ragas_faithfulness"]["value"] == pytest.approx(0.96)
    assert all(entry["trace_id"] == "trace-abc" for entry in recorded)


@pytest.mark.unit
async def test_health_endpoint_reports_all_3_datastores_sync_timestamps_and_security_headers() -> (
    None
):
    """GET /health checks Postgres, Qdrant, Redis, last sync timestamps, and sets security headers."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add(
                OHLCVDaily(
                    ticker="FPT",
                    trade_date=date(2025, 12, 19),
                    open=128.0,
                    high=131.0,
                    low=127.5,
                    close=130.5,
                    volume=3_500_000,
                )
            )
            session.add(
                NewsArticle(
                    ticker="FPT",
                    url_hash="a" * 64,
                    title="FPT mở rộng AI Factory",
                    summary="Tóm tắt",
                    source="CafeF",
                    published_at=datetime(2025, 12, 19, 8, 30, tzinfo=UTC),
                    url="https://cafef.vn/fpt-ai.chn",
                )
            )

        container = AppContainer(
            settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
            db=db,
            qdrant=_FakeQdrantClient(healthy=True),
            redis=redis_client,
            tracer=VestoTracer(client=None, enabled=False),
        )
        app = create_app(container=container)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health", headers={"X-Request-ID": "req-health-1"})

        assert resp.status_code == 200
        assert resp.headers["x-request-id"] == "req-health-1"
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"

        body = resp.json()
        assert body["status"] == "ok"
        assert body["services"]["postgres"] == "ok"
        assert body["services"]["qdrant"] == "ok"
        assert body["services"]["redis"] == "ok"
        assert body["last_ohlcv_sync_date"] == "2025-12-19"
        assert body["last_news_sync_at"] is not None
    finally:
        await redis_client.aclose()
        await db.dispose()


@pytest.mark.unit
async def test_health_endpoint_reports_degraded_without_leaking_internal_errors() -> None:
    """When Qdrant fails, /health reports degraded cleanly without exposing raw exception strings."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        container = AppContainer(
            settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
            db=db,
            qdrant=_FakeQdrantClient(healthy=False),
            redis=redis_client,
            tracer=VestoTracer(client=None, enabled=False),
        )
        app = create_app(container=container)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "degraded"
        assert body["services"]["postgres"] == "ok"
        assert body["services"]["qdrant"] == "error"
        assert "Qdrant down" not in resp.text
    finally:
        await redis_client.aclose()
        await db.dispose()


@pytest.mark.unit
def test_telemetry_mask_redacts_secrets_and_production_config_guard() -> None:
    """Langfuse telemetry mask strips API keys and production config guard blocks unsafe defaults."""
    fake_gemini = "AIza" + "SyAbCdEfGhIjKlMnOpQrStUvWxYz"
    fake_openai = "sk-" + "proj1234567890abcdef"
    fake_lf = "pk-" + "lf-abc123"
    masked = mask_sensitive_telemetry(
        data={
            "prompt": f"Error with key {fake_gemini} and {fake_openai}",
            "nested": [fake_lf],
        }
    )
    assert "AIza" not in masked["prompt"]
    assert "sk-proj" not in masked["prompt"]
    assert masked["nested"] == ["[REDACTED]"]

    unsafe_prod = Settings(app_env="production", debug=True)
    with pytest.raises(ValueError, match="DEBUG"):
        unsafe_prod.validate_production_security()
