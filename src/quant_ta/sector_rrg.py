"""Vectorized Polars Relative Rotation Graph (RRG) and breadth engine vs VN-Index."""

from __future__ import annotations

import math
from datetime import date

import polars as pl

from src.data_sync.schemas import OHLCVBar
from src.quant_ta.schemas import RRGQuadrant, SectorRRGResult


def _bars_to_frame(bars: list[OHLCVBar]) -> pl.DataFrame:
    if not bars:
        return pl.DataFrame(
            schema={"ticker": pl.String, "trade_date": pl.Date, "close": pl.Float64}
        )
    return (
        pl.DataFrame(
            {
                "ticker": [b.ticker for b in bars],
                "trade_date": [b.trade_date for b in bars],
                "close": [float(b.close) for b in bars],
            }
        )
        .unique(subset=["ticker", "trade_date"], keep="last")
        .sort(["ticker", "trade_date"])
    )


def classify_rrg_quadrant(rs_ratio: float, rs_momentum: float) -> RRGQuadrant:
    """Classify (RS-Ratio, RS-Momentum) into one of 4 RRG quadrants centered at (100, 100)."""
    if rs_ratio >= 100.0 and rs_momentum >= 100.0:
        return "LEADING"
    if rs_ratio < 100.0 and rs_momentum >= 100.0:
        return "IMPROVING"
    if rs_ratio >= 100.0 and rs_momentum < 100.0:
        return "WEAKENING"
    return "LAGGING"


def _compute_sector_breadth(sector_df: pl.DataFrame) -> float:
    """Compute fraction of sector constituents whose latest close is above their 50-day SMA."""
    if sector_df.is_empty():
        return 0.0
    ma_df = (
        sector_df.sort(["ticker", "trade_date"])
        .with_columns(
            pl.col("close")
            .rolling_mean(window_size=50, min_samples=10)
            .over("ticker")
            .alias("ma50")
        )
        .group_by("ticker")
        .agg(
            pl.col("close").last().alias("last_close"),
            pl.col("ma50").last().alias("last_ma50"),
        )
        .filter(pl.col("last_ma50").is_not_null())
    )
    if ma_df.is_empty():
        return 0.0
    above = ma_df.filter(pl.col("last_close") > pl.col("last_ma50")).height
    return round(above / ma_df.height, 4)


def compute_sector_rrg(
    benchmark_bars: list[OHLCVBar],
    sector_constituents: dict[str, dict[str, list[OHLCVBar]]],
    *,
    ratio_span_weeks: int = 10,
    momentum_span_weeks: int = 6,
    trail_length: int = 5,
) -> list[SectorRRGResult]:
    """Compute vectorized Polars RRG coordinates, 5-week trails, and MA50 breadth vs VN-Index."""
    bench_df = _bars_to_frame(benchmark_bars)
    if bench_df.is_empty():
        return []

    bench_daily = bench_df.select("trade_date", pl.col("close").alias("bench_close")).sort(
        "trade_date"
    )
    latest_date: date = bench_daily["trade_date"][-1]

    # Stack all sector constituent bars once for vectorized Polars processing
    all_rows: list[tuple[str, str, date, float]] = []
    sector_counts: dict[str, int] = {}
    for sector_name, ticker_map in sector_constituents.items():
        active_tickers = {t: bars for t, bars in ticker_map.items() if bars}
        if not active_tickers:
            continue
        sector_counts[sector_name] = len(active_tickers)
        for ticker, bars in active_tickers.items():
            for bar in bars:
                all_rows.append((sector_name, ticker, bar.trade_date, float(bar.close)))

    if not all_rows:
        return []

    full_df = (
        pl.DataFrame(
            all_rows,
            schema={
                "icb_sector": pl.String,
                "ticker": pl.String,
                "trade_date": pl.Date,
                "close": pl.Float64,
            },
            orient="row",
        )
        .unique(subset=["icb_sector", "ticker", "trade_date"], keep="last")
        .sort(["icb_sector", "ticker", "trade_date"])
    )

    # Compute daily simple returns per stock, then equal-weighted sector return per date
    returns_df = (
        full_df.with_columns(
            pl.col("close").pct_change().over(["icb_sector", "ticker"]).alias("ret")
        )
        .with_columns(
            pl.when(pl.col("ret").is_finite()).then(pl.col("ret")).otherwise(0.0).alias("ret")
        )
        .group_by(["icb_sector", "trade_date"])
        .agg(pl.col("ret").mean().alias("sector_ret"))
        .sort(["icb_sector", "trade_date"])
    )

    # Align strictly to benchmark trade dates, compound equal-weighted sector index, then resample 1W
    results: list[SectorRRGResult] = []
    for sector_name, count in sector_counts.items():
        sec_ret = returns_df.filter(pl.col("icb_sector") == sector_name)
        aligned = (
            bench_daily.join(
                sec_ret.select("trade_date", "sector_ret"), on="trade_date", how="left"
            )
            .with_columns(pl.col("sector_ret").fill_null(0.0))
            .with_columns(((1.0 + pl.col("sector_ret")).cum_prod() * 100.0).alias("sector_idx"))
        )

        weekly = (
            aligned.group_by_dynamic("trade_date", every="1w")
            .agg(
                pl.col("sector_idx").last().alias("sector_idx"),
                pl.col("bench_close").last().alias("bench_close"),
            )
            .filter(pl.col("bench_close") > 0.0)
            .with_columns((100.0 * pl.col("sector_idx") / pl.col("bench_close")).alias("raw_rs"))
            .with_columns(
                pl.col("raw_rs").ewm_mean(span=ratio_span_weeks, adjust=False).alias("rs_ema")
            )
            .with_columns(
                (100.0 + ((pl.col("raw_rs") / pl.col("rs_ema")) - 1.0) * 100.0).alias("rs_ratio")
            )
            .with_columns(
                pl.col("rs_ratio")
                .ewm_mean(span=momentum_span_weeks, adjust=False)
                .alias("ratio_ema")
            )
            .with_columns(
                (100.0 + ((pl.col("rs_ratio") / pl.col("ratio_ema")) - 1.0) * 100.0).alias(
                    "rs_momentum"
                )
            )
        )

        if weekly.is_empty():
            continue

        tail_df = weekly.tail(trail_length)
        trail: list[tuple[float, float]] = []
        for row in tail_df.iter_rows(named=True):
            rx = float(row["rs_ratio"]) if math.isfinite(float(row["rs_ratio"])) else 100.0
            ry = float(row["rs_momentum"]) if math.isfinite(float(row["rs_momentum"])) else 100.0
            trail.append((round(rx, 2), round(ry, 2)))

        final_x, final_y = trail[-1]
        sector_price_df = full_df.filter(pl.col("icb_sector") == sector_name).select(
            "ticker", "trade_date", "close"
        )
        breadth = _compute_sector_breadth(sector_price_df)

        results.append(
            SectorRRGResult(
                snapshot_date=latest_date,
                icb_sector=sector_name,
                rs_ratio=final_x,
                rs_momentum=final_y,
                quadrant=classify_rrg_quadrant(final_x, final_y),
                breadth_above_ma50=breadth,
                constituent_count=count,
                trail_5w=trail,
            )
        )

    results.sort(key=lambda r: r.rs_ratio + r.rs_momentum, reverse=True)
    return results
