"""Deterministic Polars Volume Spread Analysis (VSA) pattern detector."""

from __future__ import annotations

import polars as pl

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.schemas import VSASignal, VSASignalType


def detect_vsa_signals(
    bars: list[OHLCVBar],
    *,
    lookback_bars: int = 30,
) -> list[VSASignal]:
    """Detect 5 quantitative VSA patterns using Spread Ratio, CLV, and Relative Volume.

    Uses strictly prior rolling windows (`.shift(1)`) so current-bar spikes do not distort
    their own volume/spread baseline and zero look-ahead bias is maintained.
    """
    if len(bars) < 22:
        return []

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

    enriched = (
        df.with_columns(
            (pl.col("high") - pl.col("low")).alias("spread"),
            pl.col("close").shift(1).alias("prev_close"),
            pl.col("volume").shift(1).alias("vol_m1"),
            pl.col("volume").shift(2).alias("vol_m2"),
        )
        .with_columns(
            pl.col("spread").rolling_mean(window_size=20).shift(1).alias("avg_spread_20"),
            pl.col("volume")
            .cast(pl.Float64)
            .rolling_mean(window_size=20)
            .shift(1)
            .alias("avg_vol_20"),
            pl.col("low").rolling_min(window_size=10).shift(1).alias("min_low_10"),
            pl.col("high").rolling_max(window_size=20).shift(1).alias("max_high_20"),
            pl.when(pl.col("close") < pl.col("prev_close"))
            .then(pl.col("volume").cast(pl.Float64))
            .otherwise(0.0)
            .rolling_max(window_size=10)
            .shift(1)
            .alias("max_down_vol_10"),
        )
        .with_columns(
            pl.when(pl.col("avg_spread_20") > 1e-9)
            .then(pl.col("spread") / pl.col("avg_spread_20"))
            .otherwise(0.0)
            .alias("spread_ratio"),
            pl.when(pl.col("spread") > 1e-9)
            .then((pl.col("close") - pl.col("low")) / pl.col("spread"))
            .otherwise(0.5)
            .alias("clv"),
            pl.when(pl.col("avg_vol_20") > 1e-9)
            .then(pl.col("volume").cast(pl.Float64) / pl.col("avg_vol_20"))
            .otherwise(0.0)
            .alias("rvol"),
        )
    )

    tail = enriched.tail(lookback_bars)
    signals: list[VSASignal] = []

    for row in tail.iter_rows(named=True):
        if row["avg_vol_20"] is None or row["prev_close"] is None:
            continue

        open_p = float(row["open"])
        high_p = float(row["high"])
        low_p = float(row["low"])
        close_p = float(row["close"])
        prev_close = float(row["prev_close"])
        vol = int(row["volume"])
        vol_m1 = int(row["vol_m1"]) if row["vol_m1"] is not None else vol
        vol_m2 = int(row["vol_m2"]) if row["vol_m2"] is not None else vol
        sr = round(float(row["spread_ratio"]), 3)
        clv = round(max(0.0, min(1.0, float(row["clv"]))), 3)
        rvol = round(float(row["rvol"]), 3)
        min_low_10 = float(row["min_low_10"]) if row["min_low_10"] is not None else low_p
        max_high_20 = float(row["max_high_20"]) if row["max_high_20"] is not None else high_p
        max_down_vol_10 = float(row["max_down_vol_10"] or 0.0)

        matched: list[VSASignalType] = []

        # 1. STOPPING_VOLUME: heavy volume absorption near/below 10-bar low with strong close recovery
        if low_p <= min_low_10 * 1.005 and rvol >= 1.8 and clv >= 0.55 and sr >= 0.8:
            matched.append("STOPPING_VOLUME")

        # 2. NO_SUPPLY: narrow spread down/flat bar with drying volume (< 0.65x avg and < prior 2 bars)
        if sr < 0.70 and close_p <= open_p and rvol < 0.65 and vol < vol_m1 and vol < vol_m2:
            matched.append("NO_SUPPLY")

        # 3. POCKET_PIVOT_BREAKOUT: up bar, strong close, high RVol > max down-day vol in last 10 bars
        if (
            close_p > prev_close
            and clv >= 0.70
            and rvol >= 1.4
            and sr >= 0.75
            and float(vol) > max_down_vol_10
        ):
            matched.append("POCKET_PIVOT_BREAKOUT")

        # 4. UPTHRUST_DISTRIBUTION: thrusts to/above 20-bar high on high volume but closes weak
        if high_p >= max_high_20 * 0.998 and rvol >= 1.6 and clv <= 0.35 and sr >= 0.8:
            matched.append("UPTHRUST_DISTRIBUTION")

        # 5. EFFORT_VS_RESULT_WARN: massive volume (>= 2.0x) producing abnormally narrow spread
        if rvol >= 2.0 and sr < 0.60:
            matched.append("EFFORT_VS_RESULT_WARN")

        for sig_type in matched:
            signals.append(
                VSASignal(
                    trade_date=row["trade_date"],
                    signal_type=sig_type,
                    close=round(close_p, 4),
                    volume=vol,
                    spread_ratio=sr,
                    clv=clv,
                    rvol=rvol,
                )
            )

    return signals
