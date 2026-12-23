"""Unit & integration tests for 3Y VN30 Walk-Forward TA Backtest & /api/v1/benchmarks/report (T30)."""

from __future__ import annotations

import math
from datetime import date, timedelta

import httpx
import pytest

from evaluation.run_ta_backtest import (
    HOSE_MIN_HOLDING_BARS,
    VN_ROUND_TRIP_COST_PCT,
    evaluate_entry_signal_at_bar,
    run_walk_forward_backtest,
)
from src.api.dependencies import AppContainer
from src.api.main import create_app
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.tracing import VestoTracer
from src.data_sync.schemas import OHLCVBar


def _make_uptrend_bars(
    ticker: str,
    count: int = 240,
    *,
    start_price: float = 50.0,
    drift: float = 0.0022,
) -> list[OHLCVBar]:
    """Generate deterministic multi-month Stage 2 uptrend bars with periodic breakout surges."""
    bars: list[OHLCVBar] = []
    cur = date(2023, 1, 3)
    idx = 0
    while idx < count:
        if cur.weekday() < 5:
            trend = start_price * math.exp(drift * idx)
            wave = 1.6 * math.sin(idx * 0.22)
            base = max(5.0, trend + wave)
            is_breakout = idx > 165 and idx % 22 == 0
            open_px = round(base - 0.2, 2)
            close_px = round(base + (2.4 if is_breakout else 0.45), 2)
            high_px = round(max(open_px, close_px) + (0.4 if is_breakout else 0.9), 2)
            low_px = round(min(open_px, close_px) - 0.8, 2)
            vol = 4_800_000 if is_breakout else 1_600_000 + (idx % 5) * 150_000
            bars.append(
                OHLCVBar(
                    ticker=ticker,
                    trade_date=cur,
                    open=open_px,
                    high=high_px,
                    low=low_px,
                    close=close_px,
                    volume=vol,
                )
            )
            idx += 1
        cur += timedelta(days=1)
    return bars


@pytest.mark.unit
def test_zero_look_ahead_bias_future_price_mutation_cannot_alter_day_t_signal() -> None:
    """Mutating bars[T+2:] dramatically MUST NOT change signal evaluation at day T."""
    bars_original = _make_uptrend_bars("FPT", count=240)
    t_idx = 188  # Day T well past warmup window

    sig_orig = evaluate_entry_signal_at_bar("FPT", bars_original, t_idx)

    # Mutate all future prices from T+2 onward (5x surge then crash)
    bars_mutated = [
        b.model_copy(
            update={
                "open": round(b.open * 5.0, 2),
                "high": round(b.high * 5.0, 2),
                "low": round(b.low * 0.2, 2),
                "close": round(b.close * 4.5, 2),
                "volume": b.volume * 10,
            }
        )
        if idx >= t_idx + 2
        else b
        for idx, b in enumerate(bars_original)
    ]
    sig_mutated = evaluate_entry_signal_at_bar("FPT", bars_mutated, t_idx)

    assert sig_orig == sig_mutated


@pytest.mark.unit
def test_walk_forward_backtest_enforces_t25_settlement_and_025_vn_costs() -> None:
    """Simulated trades enforce T+2.5 (holding_bars >= 3), open(T+1) fills, and net 0.25% VN costs."""
    stock_bars = {
        "FPT": _make_uptrend_bars("FPT", count=260, start_price=60.0, drift=0.0026),
        "HPG": _make_uptrend_bars("HPG", count=260, start_price=22.0, drift=0.0024),
    }
    vnindex_bars = _make_uptrend_bars("VNINDEX", count=260, start_price=1050.0, drift=0.0010)

    report = run_walk_forward_backtest(
        stock_bars=stock_bars,
        vnindex_bars=vnindex_bars,
        data_source="synthetic_unit_test",
    )

    assert report.round_trip_cost_pct == pytest.approx(VN_ROUND_TRIP_COST_PCT)
    assert report.total_trades >= 1
    assert len(report.equity_curve) >= 2
    assert report.max_drawdown_pct >= 0.0

    for trade in report.sample_trades:
        if trade.exit_reason != "END_OF_SAMPLE":
            assert trade.holding_bars >= HOSE_MIN_HOLDING_BARS
        assert trade.entry_date > trade.signal_date
        expected_net = round(trade.gross_return_pct - VN_ROUND_TRIP_COST_PCT, 4)
        assert trade.net_return_pct == pytest.approx(expected_net, abs=1e-3)


@pytest.mark.unit
async def test_benchmarks_report_api_endpoint_serves_dual_evaluation_json() -> None:
    """GET /api/v1/benchmarks/report serves both VN-FinBench-50 Ablation & TA Backtest JSON."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/api/v1/benchmarks/report")

        assert resp.status_code == 200
        body = resp.json()
        assert "ablation" in body
        assert "ta_backtest" in body
        assert body["ablation"]["dataset_name"] == "VN-FinBench-50"
        assert len(body["ablation"]["tiers"]) == 4
    finally:
        await db.dispose()
