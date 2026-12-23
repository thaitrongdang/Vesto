"""Vectorized Polars Ichimoku Kinko Hyo (9, 26, 52) indicator and signal extractor."""

from __future__ import annotations

import polars as pl

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.schemas import (
    IchimokuAnalysisResult,
    IchimokuPoint,
    KumoColor,
    PriceVsKumo,
    TKSignal,
)


def _opt_round(val: float | None, digits: int = 4) -> float | None:
    return round(float(val), digits) if val is not None else None


def compute_ichimoku(
    ticker: str,
    bars: list[OHLCVBar],
    *,
    tenkan_window: int = 9,
    kijun_window: int = 26,
    senkou_b_window: int = 52,
    displacement: int = 26,
) -> IchimokuAnalysisResult:
    """Compute Ichimoku Kinko Hyo lines, Kumo cloud status, TK cross, and Chikou clearance."""
    clean_ticker = ticker.strip().upper()
    if not bars:
        raise ValueError(f"Cannot compute Ichimoku on empty bars for {clean_ticker}")

    df = (
        pl.DataFrame(
            {
                "trade_date": [b.trade_date for b in bars],
                "high": [float(b.high) for b in bars],
                "low": [float(b.low) for b in bars],
                "close": [float(b.close) for b in bars],
            }
        )
        .unique(subset=["trade_date"], keep="last")
        .sort("trade_date")
    )

    def _midpoint(window: int) -> pl.Expr:
        return (
            pl.col("high").rolling_max(window_size=window)
            + pl.col("low").rolling_min(window_size=window)
        ) / 2.0

    ichi = (
        df.with_columns(
            _midpoint(tenkan_window).alias("tenkan_sen"),
            _midpoint(kijun_window).alias("kijun_sen"),
            _midpoint(senkou_b_window).alias("senkou_b_raw"),
        )
        .with_columns(((pl.col("tenkan_sen") + pl.col("kijun_sen")) / 2.0).alias("senkou_a_raw"))
        .with_columns(
            pl.col("senkou_a_raw").shift(displacement).alias("senkou_span_a"),
            pl.col("senkou_b_raw").shift(displacement).alias("senkou_span_b"),
            pl.col("close").shift(-displacement).alias("chikou_span"),
        )
    )

    rows = ichi.to_dicts()
    last = rows[-1]
    prev = rows[-2] if len(rows) >= 2 else last

    latest_close = round(float(last["close"]), 4)
    tenkan = _opt_round(last["tenkan_sen"])
    kijun = _opt_round(last["kijun_sen"])
    cur_a = _opt_round(last["senkou_span_a"])
    cur_b = _opt_round(last["senkou_span_b"])
    fut_a = _opt_round(last["senkou_a_raw"])
    fut_b = _opt_round(last["senkou_b_raw"])

    kumo_top: float | None = None
    kumo_bottom: float | None = None
    price_vs_kumo: PriceVsKumo = "INSIDE_CLOUD"
    if cur_a is not None and cur_b is not None:
        kumo_top = max(cur_a, cur_b)
        kumo_bottom = min(cur_a, cur_b)
        if latest_close > kumo_top:
            price_vs_kumo = "ABOVE_CLOUD"
        elif latest_close < kumo_bottom:
            price_vs_kumo = "BELOW_CLOUD"
        else:
            price_vs_kumo = "INSIDE_CLOUD"

    current_kumo_color: KumoColor = (
        "BULLISH_GREEN"
        if (cur_a is not None and cur_b is not None and cur_a >= cur_b)
        else "BEARISH_RED"
    )
    future_kumo_color: KumoColor = (
        "BULLISH_GREEN"
        if (fut_a is not None and fut_b is not None and fut_a >= fut_b)
        else "BEARISH_RED"
    )
    kumo_twist_bullish = (
        current_kumo_color == "BEARISH_RED" and future_kumo_color == "BULLISH_GREEN"
    )

    # Tenkan / Kijun cross & alignment
    tk_signal: TKSignal = "NEUTRAL"
    prev_t = _opt_round(prev["tenkan_sen"])
    prev_k = _opt_round(prev["kijun_sen"])
    if tenkan is not None and kijun is not None:
        if prev_t is not None and prev_k is not None:
            if prev_t <= prev_k and tenkan > kijun:
                tk_signal = "GOLDEN_CROSS"
            elif prev_t >= prev_k and tenkan < kijun:
                tk_signal = "DEAD_CROSS"
            elif tenkan > kijun:
                tk_signal = "BULLISH_ALIGNED"
            elif tenkan < kijun:
                tk_signal = "BEARISH_ALIGNED"
        elif tenkan > kijun:
            tk_signal = "BULLISH_ALIGNED"
        elif tenkan < kijun:
            tk_signal = "BEARISH_ALIGNED"

    # Chikou Span clearance: current close above high & Kumo from `displacement` bars ago
    chikou_clear = False
    if len(rows) > displacement:
        past = rows[-(displacement + 1)]
        past_high = float(past["high"])
        past_a = past["senkou_span_a"]
        past_b = past["senkou_span_b"]
        past_cloud_top = (
            max(float(past_a), float(past_b))
            if (past_a is not None and past_b is not None)
            else past_high
        )
        chikou_clear = latest_close > max(past_high, past_cloud_top)

    distance_to_kijun = (
        round((latest_close - kijun) / kijun, 4) if (kijun is not None and kijun > 1e-9) else None
    )

    series = [
        IchimokuPoint(
            trade_date=r["trade_date"],
            close=round(float(r["close"]), 4),
            tenkan_sen=_opt_round(r["tenkan_sen"]),
            kijun_sen=_opt_round(r["kijun_sen"]),
            senkou_span_a=_opt_round(r["senkou_span_a"]),
            senkou_span_b=_opt_round(r["senkou_span_b"]),
            chikou_span=_opt_round(r["chikou_span"]),
        )
        for r in rows
    ]

    return IchimokuAnalysisResult(
        ticker=clean_ticker,
        as_of_date=last["trade_date"],
        latest_close=latest_close,
        tenkan_sen=tenkan,
        kijun_sen=kijun,
        current_kumo_top=kumo_top,
        current_kumo_bottom=kumo_bottom,
        price_vs_kumo=price_vs_kumo,
        current_kumo_color=current_kumo_color,
        future_kumo_color=future_kumo_color,
        kumo_twist_bullish=kumo_twist_bullish,
        tk_signal=tk_signal,
        chikou_clear=chikou_clear,
        distance_to_kijun_pct=distance_to_kijun,
        series=series,
    )
