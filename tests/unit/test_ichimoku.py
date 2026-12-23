"""Hand-verified unit tests for Polars Ichimoku Kinko Hyo (9, 26, 52) engine."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.ichimoku import compute_ichimoku


def _make_bars(ticker: str, closes: list[float]) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    cur = date(2025, 1, 2)
    for c in closes:
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        bars.append(
            OHLCVBar(
                ticker=ticker,
                trade_date=cur,
                open=round(c - 0.5, 4),
                high=round(c + 1.0, 4),
                low=round(c - 1.0, 4),
                close=round(c, 4),
                volume=1_500_000,
            )
        )
        cur += timedelta(days=1)
    return bars


@pytest.mark.unit
def test_ichimoku_matches_exact_hand_calculated_formulas_in_uptrend() -> None:
    """Verify exact 9/26/52 midpoint values, shifted Kumo cloud, and bullish signals."""
    # Linearly rising series: close[i] = 100 + i, high[i] = 101 + i, low[i] = 99 + i
    n = 90
    bars = _make_bars("FPT", [100.0 + float(i) for i in range(n)])
    result = compute_ichimoku("FPT", bars)

    # At last bar i = 89:
    # Tenkan (last 9 bars: i=81..89): (high[89]=190 + low[81]=180) / 2 = 185.0
    # Kijun (last 26 bars: i=64..89): (high[89]=190 + low[64]=163) / 2 = 176.5
    # Current Kumo Span A at i=89 is raw Span A from i=63:
    #   Tenkan(63) = (164 + 154)/2 = 159.0; Kijun(63) = (164 + 137)/2 = 150.5 -> SpanA(63) = 154.75
    # Current Kumo Span B at i=89 is raw Span B from i=63 (bars i=12..63):
    #   (high[63]=164 + low[12]=111) / 2 = 137.5
    assert result.latest_close == pytest.approx(189.0)
    assert result.tenkan_sen == pytest.approx(185.0, abs=1e-4)
    assert result.kijun_sen == pytest.approx(176.5, abs=1e-4)
    assert result.current_kumo_top == pytest.approx(154.75, abs=1e-4)
    assert result.current_kumo_bottom == pytest.approx(137.5, abs=1e-4)
    assert result.price_vs_kumo == "ABOVE_CLOUD"
    assert result.current_kumo_color == "BULLISH_GREEN"
    assert result.future_kumo_color == "BULLISH_GREEN"
    assert result.chikou_clear is True
    assert result.tk_signal == "BULLISH_ALIGNED"
    assert result.distance_to_kijun_pct == pytest.approx((189.0 - 176.5) / 176.5, abs=1e-4)
    assert len(result.series) == n


@pytest.mark.unit
def test_ichimoku_classifies_bearish_downtrend_below_cloud() -> None:
    """Falling price series sits BELOW_CLOUD with BEARISH_RED Kumo and blocked Chikou."""
    bars = _make_bars("BEAR", [200.0 - float(i) for i in range(90)])
    result = compute_ichimoku("BEAR", bars)

    assert result.price_vs_kumo == "BELOW_CLOUD"
    assert result.current_kumo_color == "BEARISH_RED"
    assert result.future_kumo_color == "BEARISH_RED"
    assert result.chikou_clear is False
    assert result.tk_signal == "BEARISH_ALIGNED"
    assert result.distance_to_kijun_pct is not None and result.distance_to_kijun_pct < 0
