"""Weekly Stan Weinstein 4-stage cycle and look-ahead-free Pivot ZigZag detector."""

from __future__ import annotations

from datetime import date

import numpy as np
import polars as pl
from scipy.signal import argrelextrema

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.schemas import (
    CycleAnalysisResult,
    MarketStructure,
    PivotPoint,
    WeinsteinStage,
)


def _resample_daily_to_weekly(bars: list[OHLCVBar]) -> pl.DataFrame:
    df = (
        pl.DataFrame(
            {
                "trade_date": [b.trade_date for b in bars],
                "open": [float(b.open) for b in bars],
                "high": [float(b.high) for b in bars],
                "low": [float(b.low) for b in bars],
                "close": [float(b.close) for b in bars],
                "volume": [int(b.volume) for b in bars],
            }
        )
        .unique(subset=["trade_date"], keep="last")
        .sort("trade_date")
    )
    return (
        df.group_by_dynamic("trade_date", every="1w")
        .agg(
            pl.col("open").first().alias("open"),
            pl.col("high").max().alias("high"),
            pl.col("low").min().alias("low"),
            pl.col("close").last().alias("close"),
            pl.col("volume").sum().alias("volume"),
        )
        .sort("trade_date")
    )


def _detect_confirmed_pivots(
    dates: list[date],
    highs: np.ndarray,
    lows: np.ndarray,
    *,
    order: int = 3,
) -> list[PivotPoint]:
    """Detect swing highs/lows strictly confirmed by `order` subsequent bars (zero look-ahead)."""
    n = len(dates)
    if n < (2 * order + 1):
        return []

    max_confirmed_idx = n - 1 - order
    hi_indices = argrelextrema(highs, np.greater_equal, order=order)[0]
    lo_indices = argrelextrema(lows, np.less_equal, order=order)[0]

    pivots: list[PivotPoint] = []
    for idx in hi_indices:
        i = int(idx)
        if order <= i <= max_confirmed_idx:
            pivots.append(
                PivotPoint(
                    trade_date=dates[i],
                    price=round(float(highs[i]), 4),
                    kind="HIGH",
                    confirmed=True,
                )
            )
    for idx in lo_indices:
        i = int(idx)
        if order <= i <= max_confirmed_idx:
            pivots.append(
                PivotPoint(
                    trade_date=dates[i],
                    price=round(float(lows[i]), 4),
                    kind="LOW",
                    confirmed=True,
                )
            )
    pivots.sort(key=lambda p: (p.trade_date, p.kind))
    return pivots


def _classify_market_structure(pivots: list[PivotPoint]) -> MarketStructure:
    highs = [p.price for p in pivots if p.kind == "HIGH"]
    lows = [p.price for p in pivots if p.kind == "LOW"]
    if len(highs) >= 2 and len(lows) >= 2:
        if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
            return "UPTREND_HH_HL"
        if highs[-1] < highs[-2] and lows[-1] < lows[-2]:
            return "DOWNTREND_LH_LL"
    return "CONSOLIDATION"


def analyze_weekly_cycle(
    ticker: str,
    daily_bars: list[OHLCVBar],
    *,
    ma_window: int = 30,
    slope_lookback: int = 4,
    pivot_order: int = 3,
) -> CycleAnalysisResult:
    """Analyze weekly Stan Weinstein 4-stage cycle and confirmed swing support/resistance."""
    clean_ticker = ticker.strip().upper()
    if not daily_bars:
        raise ValueError(f"Cannot run cycle analysis on empty bars for {clean_ticker}")

    weekly = _resample_daily_to_weekly(daily_bars)
    n_weeks = weekly.height
    dates: list[date] = weekly["trade_date"].to_list()
    highs = weekly["high"].to_numpy()
    lows = weekly["low"].to_numpy()
    closes = weekly["close"].to_numpy()

    latest_date = dates[-1]
    latest_close = round(float(closes[-1]), 4)
    pivots = _detect_confirmed_pivots(dates, highs, lows, order=pivot_order)
    structure = _classify_market_structure(pivots)

    supports_below = [p.price for p in pivots if p.kind == "LOW" and p.price < latest_close]
    resistances_above = [p.price for p in pivots if p.kind == "HIGH" and p.price > latest_close]
    nearest_support = max(supports_below) if supports_below else None
    nearest_resistance = min(resistances_above) if resistances_above else None

    if n_weeks < 20:
        return CycleAnalysisResult(
            ticker=clean_ticker,
            as_of_date=latest_date,
            weekly_stage="INSUFFICIENT_DATA",
            market_structure=structure,
            latest_close=latest_close,
            pivots=pivots,
            nearest_support_pivot=nearest_support,
            nearest_resistance_pivot=nearest_resistance,
        )

    eff_window = min(ma_window, n_weeks - slope_lookback)
    ma_series = weekly.select(pl.col("close").rolling_mean(window_size=eff_window).alias("ma30"))[
        "ma30"
    ].to_numpy()

    ma_curr = float(ma_series[-1])
    ma_prev = float(ma_series[-(slope_lookback + 1)])
    slope_pct = (ma_curr - ma_prev) / ma_prev if ma_prev > 1e-9 else 0.0

    # Prior sustained advance check distinguishes Stage 3 (Topping) from Stage 1 (Base)
    early_base = float(np.mean(closes[: min(10, n_weeks)]))
    peak_price = float(np.max(highs))
    prior_advance_pct = (peak_price - early_base) / early_base if early_base > 1e-9 else 0.0

    recent_ma_slope = (
        (float(ma_series[-1]) - float(ma_series[-3])) / float(ma_series[-3])
        if n_weeks >= eff_window + 3 and float(ma_series[-3]) > 1e-9
        else slope_pct
    )

    # Stan Weinstein 4-Stage classification
    stage: WeinsteinStage
    is_topping_chop = (
        prior_advance_pct >= 0.30
        and structure != "UPTREND_HH_HL"
        and (abs(recent_ma_slope) <= 0.012 or latest_close <= ma_curr * 1.03)
    )
    if latest_close < ma_curr * 0.99 and slope_pct < -0.006:
        stage = "STAGE_4_DOWNTREND"
    elif is_topping_chop:
        stage = "STAGE_3_TOP"
    elif latest_close > ma_curr * 1.01 and slope_pct > 0.006:
        stage = "STAGE_2_UPTREND"
    elif prior_advance_pct >= 0.30:
        stage = "STAGE_3_TOP"
    else:
        stage = "STAGE_1_BASE"

    return CycleAnalysisResult(
        ticker=clean_ticker,
        as_of_date=latest_date,
        weekly_stage=stage,
        market_structure=structure,
        latest_close=latest_close,
        ma30_weekly=round(ma_curr, 4),
        ma30_slope_pct=round(slope_pct, 5),
        pivots=pivots,
        nearest_support_pivot=nearest_support,
        nearest_resistance_pivot=nearest_resistance,
    )
