"""Unit tests for deterministic Polars Volume Spread Analysis (VSA) detector."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.vsa_detector import detect_vsa_signals


def _baseline_bars(
    n: int = 25, base_price: float = 100.0, base_vol: int = 1_000_000
) -> list[OHLCVBar]:
    """Create n normal neutral trading bars with steady spread (2.0) and steady volume."""
    bars: list[OHLCVBar] = []
    cur = date(2025, 1, 2)
    for i in range(n):
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        p = base_price + (0.2 if i % 2 == 0 else -0.2)
        bars.append(
            OHLCVBar(
                ticker="FPT",
                trade_date=cur,
                open=p,
                high=p + 1.0,
                low=p - 1.0,
                close=p + (0.1 if i % 2 == 0 else -0.1),
                volume=base_vol,
            )
        )
        cur += timedelta(days=1)
    return bars


def _next_day(last_date: date) -> date:
    cur = last_date + timedelta(days=1)
    while cur.weekday() >= 5:
        cur += timedelta(days=1)
    return cur


@pytest.mark.unit
def test_vsa_detects_all_five_patterns_accurately() -> None:
    """Verify True Positives for Stopping Vol, No Supply, Pocket Pivot, Upthrust, and Effort/Result."""
    # 1. STOPPING_VOLUME: drop to low with RVol >= 1.8 and strong close recovery CLV >= 0.55
    bars_sv = _baseline_bars(25)
    bars_sv.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars_sv[-1].trade_date),
            open=99.0,
            high=100.0,
            low=95.0,
            close=99.2,  # CLV = 4.2/5.0 = 0.84
            volume=2_400_000,  # RVol ~ 2.25
        )
    )
    sv_types = {s.signal_type for s in detect_vsa_signals(bars_sv, lookback_bars=1)}
    assert "STOPPING_VOLUME" in sv_types

    # 2. NO_SUPPLY: narrow spread (<0.7 avg), close <= open, vol drying (<0.65 avg & < prev 2 bars)
    bars_ns = _baseline_bars(25)
    bars_ns.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars_ns[-1].trade_date),
            open=100.2,
            high=100.4,
            low=99.6,  # spread=0.8 vs 2.0 avg -> SR=0.40
            close=99.9,
            volume=450_000,  # RVol ~ 0.46 < 0.65 and < prev 2
        )
    )
    ns_types = {s.signal_type for s in detect_vsa_signals(bars_ns, lookback_bars=1)}
    assert "NO_SUPPLY" in ns_types

    # 3. POCKET_PIVOT_BREAKOUT: up bar, CLV >= 0.70, RVol >= 1.4, vol > max down vol of last 10
    bars_pp = _baseline_bars(25)
    bars_pp.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars_pp[-1].trade_date),
            open=100.2,
            high=103.5,
            low=100.0,
            close=103.2,  # CLV = 3.2/3.5 = 0.91
            volume=2_100_000,  # > max down vol (1.0M) and RVol ~ 2.0
        )
    )
    pp_types = {s.signal_type for s in detect_vsa_signals(bars_pp, lookback_bars=1)}
    assert "POCKET_PIVOT_BREAKOUT" in pp_types

    # 4. UPTHRUST_DISTRIBUTION: spikes to new high with RVol >= 1.6 but closes weak CLV <= 0.35
    bars_ut = _baseline_bars(25)
    bars_ut.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars_ut[-1].trade_date),
            open=101.0,
            high=105.0,
            low=100.0,
            close=100.8,  # CLV = 0.8/5.0 = 0.16
            volume=2_300_000,
        )
    )
    ut_types = {s.signal_type for s in detect_vsa_signals(bars_ut, lookback_bars=1)}
    assert "UPTHRUST_DISTRIBUTION" in ut_types

    # 5. EFFORT_VS_RESULT_WARN: huge volume RVol >= 2.0 with compressed spread SR < 0.60
    bars_er = _baseline_bars(25)
    bars_er.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars_er[-1].trade_date),
            open=100.0,
            high=100.4,
            low=99.6,  # spread=0.8 vs 2.0 -> SR=0.40
            close=100.2,
            volume=2_600_000,
        )
    )
    er_types = {s.signal_type for s in detect_vsa_signals(bars_er, lookback_bars=1)}
    assert "EFFORT_VS_RESULT_WARN" in er_types


@pytest.mark.unit
def test_vsa_handles_hose_limit_ceiling_doji_and_quiet_bars_without_false_alarms() -> None:
    """Hard ceiling/floor bars (high == low) must not divide by zero; quiet bars emit 0 signals."""
    bars = _baseline_bars(25)
    assert detect_vsa_signals(bars, lookback_bars=5) == []

    # HOSE ceiling lock bar: open == high == low == close
    bars.append(
        OHLCVBar(
            ticker="FPT",
            trade_date=_next_day(bars[-1].trade_date),
            open=107.0,
            high=107.0,
            low=107.0,
            close=107.0,
            volume=1_000_000,
        )
    )
    signals = detect_vsa_signals(bars, lookback_bars=1)
    assert all(0.0 <= s.clv <= 1.0 for s in signals)
