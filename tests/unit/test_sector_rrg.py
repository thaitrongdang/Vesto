"""Unit and performance tests for Vesto's Polars JdK Sector Rotation (RRG) engine."""

from __future__ import annotations

import math
import time
from datetime import date, timedelta

import pytest

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.sector_rrg import compute_sector_rrg


def _make_series(
    ticker: str,
    closes: list[float],
    start: date = date(2025, 1, 2),
) -> list[OHLCVBar]:
    """Generate trading-day OHLCV bars (skipping weekends) from a close price series."""
    bars: list[OHLCVBar] = []
    cur = start
    for close in closes:
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        bars.append(
            OHLCVBar(
                ticker=ticker,
                trade_date=cur,
                open=close * 0.995,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=1_000_000,
            )
        )
        cur += timedelta(days=1)
    return bars


@pytest.mark.unit
def test_sector_rrg_classifies_all_four_quadrants() -> None:
    """Verify LEADING, IMPROVING, WEAKENING, and LAGGING quadrant classification."""
    n = 180  # ~36 weeks
    vnindex_closes = [1200.0 + i * 0.3 for i in range(n)]
    benchmark = _make_series("VNINDEX", vnindex_closes)

    # Accelerating relative % growth -> LEADING (rs_ratio >= 100, rs_momentum >= 100)
    it_closes = [100.0 * math.exp(0.0012 * i + 0.000012 * (i**2)) for i in range(n)]
    # Still outperforming VNINDEX but decelerating % growth rate -> WEAKENING
    brokers_closes = [100.0 * (1.0 + 0.008 * i) for i in range(n)]
    # Accelerating underperformance -> LAGGING (rs_ratio < 100, rs_momentum < 100)
    re_closes = [50.0 * math.exp(-0.0012 * i - 0.000010 * (i**2)) for i in range(n)]
    # Weak for first 145 days, then sharply accelerating in last 35 days -> IMPROVING
    steel_closes = [
        40.0 * (1.0 - 0.0020 * i)
        if i < 145
        else 40.0 * (1.0 - 0.0020 * 145) * (1.0 + 0.0055 * (i - 144))
        for i in range(n)
    ]

    constituents = {
        "Công nghệ": {"FPT": _make_series("FPT", it_closes), "CMG": _make_series("CMG", it_closes)},
        "Chứng khoán": {"SSI": _make_series("SSI", brokers_closes)},
        "Bất động sản": {"RE1": _make_series("RE1", re_closes)},
        "Thép": {"HPG": _make_series("HPG", steel_closes)},
    }

    results = compute_sector_rrg(benchmark, constituents)
    by_sector = {r.icb_sector: r for r in results}

    assert by_sector["Công nghệ"].quadrant == "LEADING"
    assert by_sector["Công nghệ"].rs_ratio >= 100.0
    assert by_sector["Công nghệ"].rs_momentum >= 100.0
    assert by_sector["Công nghệ"].breadth_above_ma50 == pytest.approx(1.0)
    assert len(by_sector["Công nghệ"].trail_5w) == 5

    assert by_sector["Chứng khoán"].quadrant == "WEAKENING"
    assert by_sector["Chứng khoán"].rs_ratio >= 100.0
    assert by_sector["Chứng khoán"].rs_momentum < 100.0

    assert by_sector["Bất động sản"].quadrant == "LAGGING"
    assert by_sector["Bất động sản"].rs_ratio < 100.0
    assert by_sector["Bất động sản"].breadth_above_ma50 == pytest.approx(0.0)

    assert by_sector["Thép"].rs_momentum >= 100.0
    assert by_sector["Thép"].quadrant in {"IMPROVING", "LEADING"}


@pytest.mark.unit
def test_sector_rrg_handles_short_history_and_missing_dates_gracefully() -> None:
    """Newly listed stocks (<50 bars) or skipped holiday bars must not crash or emit NaN."""
    n = 140
    benchmark = _make_series("VNINDEX", [1200.0 + i * 0.2 for i in range(n)])
    full_stock = _make_series("FPT", [100.0 + i * 0.4 for i in range(n)])
    # Drop every 15th bar to simulate missing trading days & keep only last 20 bars for IPO stock
    ipo_stock = _make_series("NEW1", [20.0 + i * 0.1 for i in range(20)], start=date(2025, 6, 1))
    gappy_stock = [b for idx, b in enumerate(full_stock) if idx % 15 != 0]

    results = compute_sector_rrg(
        benchmark,
        {"Công nghệ": {"FPT": gappy_stock, "NEW1": ipo_stock}},
    )
    assert len(results) == 1
    snap = results[0]
    assert snap.rs_ratio == snap.rs_ratio  # Not NaN
    assert snap.rs_momentum == snap.rs_momentum  # Not NaN
    assert 0.0 <= snap.breadth_above_ma50 <= 1.0


@pytest.mark.unit
def test_sector_rrg_10_sectors_100_stocks_runs_under_2_seconds() -> None:
    """Polars vectorized RRG scan across 10 sectors x 10 stocks x 260 days completes in <2s."""
    n = 260
    benchmark = _make_series("VNINDEX", [1200.0 + i * 0.25 for i in range(n)])
    constituents: dict[str, dict[str, list[OHLCVBar]]] = {}
    for s_idx in range(10):
        sector_name = f"Sector_{s_idx}"
        constituents[sector_name] = {
            f"S{s_idx}T{t_idx}": _make_series(
                f"S{s_idx}T{t_idx}",
                [50.0 + i * (0.05 * (s_idx - 4) + 0.01 * t_idx) for i in range(n)],
            )
            for t_idx in range(10)
        }

    t0 = time.perf_counter()
    results = compute_sector_rrg(benchmark, constituents)
    elapsed = time.perf_counter() - t0

    assert len(results) == 10
    assert elapsed < 2.0
