"""Integration tests for RRG, Screener, TradingView v5 Chart, and Forensic routes (Task 26)."""

from __future__ import annotations

import math
from datetime import date, timedelta

import fakeredis.aioredis
import httpx
import pytest

from src.api.dependencies import AppContainer
from src.api.main import create_app
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.models import (
    Base,
    Company,
    FilingDiff,
    FinancialSnapshot,
    OHLCVDaily,
    SectorRRGSnapshot,
)
from src.core.tracing import VestoTracer


async def _seed_market_db(db: DatabaseManager) -> None:
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with db.session() as session:
        session.add_all(
            [
                Company(
                    ticker="FPT",
                    exchange="HOSE",
                    name="CTCP FPT",
                    icb_sector="Công nghệ thông tin",
                    is_financial_sector=False,
                    default_peer_ticker="CMG",
                ),
                Company(
                    ticker="CMG",
                    exchange="HOSE",
                    name="CTCP Tập đoàn Công nghệ CMC",
                    icb_sector="Công nghệ thông tin",
                    is_financial_sector=False,
                ),
                Company(
                    ticker="VCB",
                    exchange="HOSE",
                    name="Ngân hàng TMCP Ngoại thương Việt Nam",
                    icb_sector="Ngân hàng",
                    is_financial_sector=True,
                ),
            ]
        )

        session.add_all(
            [
                SectorRRGSnapshot(
                    snapshot_date=date(2025, 12, 19),
                    icb_sector="Công nghệ thông tin",
                    rs_ratio=103.4,
                    rs_momentum=102.1,
                    quadrant="LEADING",
                    breadth_above_ma50=82.5,
                    trail_5w=[
                        {"date": "2025-11-21", "rs_ratio": 100.2, "rs_momentum": 100.8},
                        {"date": "2025-12-19", "rs_ratio": 103.4, "rs_momentum": 102.1},
                    ],
                ),
                SectorRRGSnapshot(
                    snapshot_date=date(2025, 12, 19),
                    icb_sector="Bất động sản",
                    rs_ratio=96.5,
                    rs_momentum=97.8,
                    quadrant="LAGGING",
                    breadth_above_ma50=25.0,
                    trail_5w=[
                        {"date": "2025-11-21", "rs_ratio": 98.0, "rs_momentum": 98.5},
                        {"date": "2025-12-19", "rs_ratio": 96.5, "rs_momentum": 97.8},
                    ],
                ),
            ]
        )

        session.add_all(
            [
                FinancialSnapshot(
                    ticker="FPT",
                    fiscal_year=2025,
                    fiscal_period="FY",
                    source="VCI",
                    raw_vas_statements={"revenue": 62000.0},
                    computed_ratios={
                        "gross_margin": 0.386,
                        "roe": 0.285,
                        "debt_to_equity": 0.52,
                        "revenue_yoy_growth": 0.194,
                    },
                    red_flags=[],
                ),
                FinancialSnapshot(
                    ticker="CMG",
                    fiscal_year=2025,
                    fiscal_period="FY",
                    source="VCI",
                    raw_vas_statements={"revenue": 8200.0},
                    computed_ratios={
                        "gross_margin": 0.192,
                        "roe": 0.145,
                        "debt_to_equity": 0.98,
                        "revenue_yoy_growth": 0.112,
                    },
                    red_flags=[{"code": "RECEIVABLES_SURGE", "severity": "MEDIUM"}],
                ),
            ]
        )

        # Seed 220 trading sessions of uptrending FPT bars so Weekly Cycle + Ichimoku + ATR run cleanly
        start_day = date(2025, 1, 2)
        bars: list[OHLCVDaily] = []
        current_day = start_day
        bar_idx = 0
        while bar_idx < 220:
            if current_day.weekday() < 5:
                base_px = 95.0 + bar_idx * 0.18 + 2.2 * math.sin(bar_idx * 0.25)
                bars.append(
                    OHLCVDaily(
                        ticker="FPT",
                        trade_date=current_day,
                        open=round(base_px - 0.5, 2),
                        high=round(base_px + 1.4, 2),
                        low=round(base_px - 1.2, 2),
                        close=round(base_px + 0.4, 2),
                        volume=2_000_000 + (bar_idx % 7) * 250_000,
                    )
                )
                bar_idx += 1
            current_day += timedelta(days=1)
        session.add_all(bars)

        session.add(
            FilingDiff(
                ticker="FPT",
                base_year=2024,
                compare_year=2025,
                diff_items=[
                    {
                        "change_type": "NEW_RISK_ADDED",
                        "section_title": "Thuyết minh 31 - Nợ tiềm tàng",
                        "base_chunk_id": None,
                        "compare_chunk_id": "FPT_2025_P052_NAR09",
                        "base_page": None,
                        "compare_page": 52,
                        "old_text": None,
                        "new_text": "Phát sinh tranh chấp thuế mới.",
                        "similarity_score": 0.25,
                        "severity": "HIGH",
                        "investment_implication": "Cần theo dõi khoản dự phòng tiềm tàng.",
                    }
                ],
            )
        )


@pytest.mark.integration
async def test_sectors_rrg_and_screener_routes_with_redis_caching() -> None:
    """GET /sectors/rrg hits Redis cache on 2nd call; GET /screener filters by sector."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        await _seed_market_db(db)
        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                redis=redis_client,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            r1 = await client.get("/api/v1/sectors/rrg")
            assert r1.status_code == 200
            assert r1.headers["x-cache"] == "MISS"
            data1 = r1.json()
            assert len(data1["sectors"]) == 2
            assert data1["sectors"][0]["quadrant"] in {
                "LEADING",
                "IMPROVING",
                "WEAKENING",
                "LAGGING",
            }

            r2 = await client.get("/api/v1/sectors/rrg")
            assert r2.status_code == 200
            assert r2.headers["x-cache"] == "HIT"
            assert r2.json() == data1

            scr = await client.get(
                "/api/v1/screener",
                params={"sector": "Công nghệ thông tin", "limit": 10, "offset": 0},
            )
            assert scr.status_code == 200
            scr_body = scr.json()
            assert scr_body["total"] == 2
            tickers = [item["ticker"] for item in scr_body["items"]]
            assert set(tickers) == {"FPT", "CMG"}
            fpt_row = next(item for item in scr_body["items"] if item["ticker"] == "FPT")
            assert fpt_row["sector_quadrant"] == "LEADING"
            assert fpt_row["roe"] == pytest.approx(0.285)
    finally:
        await redis_client.aclose()
        await db.dispose()


@pytest.mark.integration
async def test_chart_endpoint_returns_lightweight_charts_v5_payload_and_caches() -> None:
    """GET /api/v1/chart/{ticker}?tf=1D|1W returns valid TradingView v5 payload & rejects bad tickers."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        await _seed_market_db(db)
        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                redis=redis_client,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            c1 = await client.get("/api/v1/chart/fpt", params={"tf": "1D"})
            assert c1.status_code == 200
            assert c1.headers["x-cache"] == "MISS"
            payload = c1.json()
            assert payload["ticker"] == "FPT"
            assert payload["timeframe"] == "1D"
            assert len(payload["candles"]) == 220
            assert len(payload["ichimoku"]["series"]) > 0
            assert payload["trade_setup"]["stop_loss"] < payload["trade_setup"]["entry_low"]
            assert payload["sector_quadrant"] == "LEADING"

            # Second request served from Redis cache
            c2 = await client.get("/api/v1/chart/FPT", params={"tf": "1D"})
            assert c2.status_code == 200
            assert c2.headers["x-cache"] == "HIT"

            # Weekly timeframe returns resampled 1W candles
            cw = await client.get("/api/v1/chart/FPT", params={"tf": "1W"})
            assert cw.status_code == 200
            assert len(cw.json()["candles"]) < 220

            # Invalid ticker rejected at boundary (422)
            bad = await client.get("/api/v1/chart/BAD$TICKER")
            assert bad.status_code == 422

            # Missing ticker returns clean 404
            missing = await client.get("/api/v1/chart/ZZZ")
            assert missing.status_code == 404
    finally:
        await redis_client.aclose()
        await db.dispose()


@pytest.mark.integration
async def test_forensic_diff_and_peer_compare_routes() -> None:
    """Forensic routes serve cached YoY diff and deterministic ICB peer matrix with Bank guard."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        await _seed_market_db(db)
        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                redis=redis_client,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            diff_resp = await client.get(
                "/api/v1/forensic/FPT/diff",
                params={"base_year": 2024, "compare_year": 2025},
            )
            assert diff_resp.status_code == 200
            diff_body = diff_resp.json()
            assert diff_body["from_cache"] is True
            assert diff_body["items"][0]["change_type"] == "NEW_RISK_ADDED"

            peer_resp = await client.get(
                "/api/v1/forensic/peers",
                params={"tickers": "FPT,CMG", "year": 2025},
            )
            assert peer_resp.status_code == 200
            peer_body = peer_resp.json()
            assert peer_body["is_valid_comparison"] is True
            assert peer_body["primary_ticker"] == "FPT"

            bank_mix = await client.get(
                "/api/v1/forensic/peers",
                params={"tickers": "FPT,VCB", "year": 2025},
            )
            assert bank_mix.status_code == 200
            assert bank_mix.json()["is_valid_comparison"] is False
            assert "BLOCKED_MIXED_FINANCIAL_NON_FINANCIAL" in bank_mix.json()["warnings"]
    finally:
        await redis_client.aclose()
        await db.dispose()
