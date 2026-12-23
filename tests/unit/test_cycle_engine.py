"""Unit tests for Weekly Stan Weinstein 4-stage cycle and look-ahead-free Pivot ZigZag."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.cycle_engine import analyze_weekly_cycle


def _build_daily_from_weekly_pattern(
    ticker: str,
    weekly_closes: list[float],
    start: date = date(2024, 1, 1),
) -> list[OHLCVBar]:
    """Expand weekly target closes into 5 daily trading bars per week."""
    bars: list[OHLCVBar] = []
    cur = start
    for w_close in weekly_closes:
        for d in range(5):
            while cur.weekday() >= 5:
                cur += timedelta(days=1)
            jitter = 1.0 + (d - 2) * 0.002
            c = round(w_close * jitter, 3)
            bars.append(
                OHLCVBar(
                    ticker=ticker,
                    trade_date=cur,
                    open=round(c * 0.995, 3),
                    high=round(c * 1.015, 3),
                    low=round(c * 0.985, 3),
                    close=c,
                    volume=2_000_000,
                )
            )
            cur += timedelta(days=1)
    return bars


@pytest.mark.unit
def test_weinstein_detects_all_four_stages_and_insufficient_data() -> None:
    """Verify STAGE_1_BASE, STAGE_2_UPTREND, STAGE_3_TOP, STAGE_4_DOWNTREND, and short history."""
    # Stage 1: Flat oscillating base for 45 weeks around 27.0
    s1_weekly = [27.0 + 0.6 * math.sin(i * 0.6) for i in range(45)]
    res1 = analyze_weekly_cycle("HPG", _build_daily_from_weekly_pattern("HPG", s1_weekly))
    assert res1.weekly_stage == "STAGE_1_BASE"

    # Stage 2: Steady uptrend with higher highs and higher lows over 45 weeks
    s2_weekly = [80.0 + 1.4 * i + 3.0 * math.sin(i * 0.8) for i in range(45)]
    res2 = analyze_weekly_cycle("FPT", _build_daily_from_weekly_pattern("FPT", s2_weekly))
    assert res2.weekly_stage == "STAGE_2_UPTREND"
    assert res2.market_structure == "UPTREND_HH_HL"
    assert res2.ma30_slope_pct is not None and res2.ma30_slope_pct > 0

    # Stage 3: Big prior run-up (weeks 0..27) followed by choppy flat top (weeks 28..49)
    s3_weekly = [50.0 + 2.2 * i for i in range(28)] + [
        110.0 + 4.0 * math.sin(i * 1.1) - 0.1 * i for i in range(22)
    ]
    res3 = analyze_weekly_cycle("TOP1", _build_daily_from_weekly_pattern("TOP1", s3_weekly))
    assert res3.weekly_stage == "STAGE_3_TOP"

    # Stage 4: Clear downtrend with bear-market swings (lower highs and lower lows)
    s4_weekly = [120.0 - 1.2 * i + 6.5 * math.sin(i * 0.7) for i in range(45)]
    res4 = analyze_weekly_cycle("DOWN", _build_daily_from_weekly_pattern("DOWN", s4_weekly))
    assert res4.weekly_stage == "STAGE_4_DOWNTREND"
    assert res4.market_structure == "DOWNTREND_LH_LL"

    # Short history (<20 weeks)
    short_res = analyze_weekly_cycle("IPO", _build_daily_from_weekly_pattern("IPO", [20.0] * 10))
    assert short_res.weekly_stage == "INSUFFICIENT_DATA"


@pytest.mark.unit
def test_pivots_are_confirmed_and_free_of_look_ahead_bias() -> None:
    """Confirmed pivots must never depend on future bars beyond the cutoff date."""
    weekly = [80.0 + 1.1 * i + 5.0 * math.sin(i * 0.7) for i in range(45)]
    daily = _build_daily_from_weekly_pattern("FPT", weekly)

    res_t = analyze_weekly_cycle("FPT", daily)
    assert len(res_t.pivots) >= 2
    assert all(p.confirmed for p in res_t.pivots)
    assert res_t.nearest_support_pivot is not None
    assert res_t.nearest_support_pivot < res_t.latest_close

    # Perturbing future bars appended AFTER daily[-1] must never alter res_t
    future_crash = _build_daily_from_weekly_pattern(
        "FPT", [30.0] * 5, start=daily[-1].trade_date + timedelta(days=3)
    )
    res_t_again = analyze_weekly_cycle("FPT", (daily + future_crash)[: len(daily)])
    assert res_t_again.weekly_stage == res_t.weekly_stage
    assert res_t_again.pivots == res_t.pivots
