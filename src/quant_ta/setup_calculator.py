"""Deterministic ATR(14) trade setup calculator and FA x TA Confluence classifier."""

from __future__ import annotations

import polars as pl

from src.data_sync.schemas import OHLCVBar
from src.quant_fa.schemas import FinancialAnalysisResult
from src.quant_ta.schemas import (
    ConfluenceRating,
    CycleAnalysisResult,
    IchimokuAnalysisResult,
    RRGQuadrant,
    TradeSetup,
)


def calculate_atr_14(bars: list[OHLCVBar], *, window: int = 14) -> float:
    """Compute Average True Range (ATR) in Polars with safe fallback for short series."""
    if not bars:
        raise ValueError("Cannot compute ATR on empty bar list")
    if len(bars) == 1:
        spread = max(bars[0].high - bars[0].low, bars[0].close * 0.01)
        return round(spread, 4)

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

    tr_df = (
        df.with_columns(pl.col("close").shift(1).alias("prev_close"))
        .with_columns(
            pl.max_horizontal(
                pl.col("high") - pl.col("low"),
                (pl.col("high") - pl.col("prev_close")).abs(),
                (pl.col("low") - pl.col("prev_close")).abs(),
            ).alias("tr")
        )
        .with_columns(pl.col("tr").rolling_mean(window_size=window, min_samples=1).alias("atr"))
    )
    atr_val = float(tr_df["atr"][-1])
    fallback = max(bars[-1].close * 0.015, 0.05)
    return round(max(atr_val, fallback), 4)


def calculate_trade_setup(
    *,
    cycle: CycleAnalysisResult,
    ichimoku: IchimokuAnalysisResult,
    atr_14: float,
    atr_stop_multiplier: float = 1.5,
) -> TradeSetup:
    """Compute actionable reference levels obeying 0 < StopLoss < EntryLow <= EntryHigh < TP1 < TP2."""
    close = ichimoku.latest_close
    atr = max(atr_14, close * 0.01, 0.05)

    # Identify structural support candidates near or below current price
    support_candidates = [
        lvl
        for lvl in (
            ichimoku.tenkan_sen,
            ichimoku.kijun_sen,
            ichimoku.current_kumo_top,
            cycle.nearest_support_pivot,
        )
        if lvl is not None and (close * 0.85) <= lvl <= (close * 1.01)
    ]
    nearest_support = max(support_candidates) if support_candidates else (close - 0.5 * atr)

    # Avoid chasing if stretched > 8% above Kijun: anchor entry zone back toward Kijun/support
    if (
        ichimoku.distance_to_kijun_pct is not None
        and ichimoku.distance_to_kijun_pct > 0.08
        and ichimoku.kijun_sen is not None
    ):
        entry_low = round(ichimoku.kijun_sen, 2)
        entry_high = round(ichimoku.kijun_sen + 0.6 * atr, 2)
    else:
        entry_low = round(min(close, max(nearest_support, close - 0.8 * atr)), 2)
        entry_high = round(max(entry_low + 0.25 * atr, close), 2)

    entry_mid = round((entry_low + entry_high) / 2.0, 2)

    raw_stop = min(nearest_support, entry_low) - (atr_stop_multiplier * atr)
    stop_loss = round(max(0.01, min(raw_stop, entry_low - 0.5 * atr)), 2)

    risk = max(entry_mid - stop_loss, 0.01)
    min_target_1 = entry_mid + 2.0 * risk
    resistance = cycle.nearest_resistance_pivot
    if resistance is not None and resistance >= min_target_1:
        target_1 = round(resistance, 2)
    else:
        target_1 = round(max(min_target_1, entry_high + 1.0 * atr), 2)

    target_2 = round(max(target_1 + risk, entry_mid + 3.0 * risk), 2)
    rr_ratio = round((target_1 - entry_mid) / risk, 2)

    return TradeSetup(
        entry_low=entry_low,
        entry_high=entry_high,
        entry_mid=entry_mid,
        stop_loss=stop_loss,
        target_1=target_1,
        target_2=target_2,
        atr_14=round(atr, 4),
        risk_reward_ratio=rr_ratio,
        is_valid_risk_reward=rr_ratio >= 2.0,
    )


def classify_confluence(
    *,
    cycle: CycleAnalysisResult,
    ichimoku: IchimokuAnalysisResult,
    setup: TradeSetup,
    sector_quadrant: RRGQuadrant | None = None,
    fa_result: FinancialAnalysisResult | None = None,
) -> tuple[ConfluenceRating, list[str]]:
    """Classify FA x TA Confluence into one of 5 deterministic institutional ratings."""
    reasons: list[str] = []

    high_fa_flags = [f for f in (fa_result.red_flags if fa_result else []) if f.severity == "HIGH"]
    fa_has_severe_risk = len(high_fa_flags) > 0
    is_bullish_ta = (
        cycle.weekly_stage == "STAGE_2_UPTREND" and ichimoku.price_vs_kumo == "ABOVE_CLOUD"
    )
    is_bearish_ta = cycle.weekly_stage in {"STAGE_3_TOP", "STAGE_4_DOWNTREND"} or (
        ichimoku.price_vs_kumo == "BELOW_CLOUD"
        and ichimoku.tk_signal in {"DEAD_CROSS", "BEARISH_ALIGNED"}
    )

    if fa_has_severe_risk and is_bullish_ta:
        flag_names = ", ".join(f.code for f in high_fa_flags)
        reasons.append(
            f"Cảnh báo bẫy đầu cơ: TA đang tăng nhưng FA có cờ đỏ nghiêm trọng ({flag_names})."
        )
        return "SPECULATIVE_TRAP_WARNING", reasons

    if is_bearish_ta:
        reasons.append(
            f"Chu kỳ Tuần ở trạng thái {cycle.weekly_stage} và giá so với Mây Kumo: {ichimoku.price_vs_kumo}."
        )
        if fa_has_severe_risk:
            reasons.append("Nền tảng cơ bản đồng thời xuất hiện cờ đỏ rủi ro cao.")
        return "AVOID_OR_DEFENSIVE", reasons

    if (
        ichimoku.distance_to_kijun_pct is not None
        and ichimoku.distance_to_kijun_pct > 0.08
        and is_bullish_ta
    ):
        reasons.append(
            f"Giá đang giãn xa Kijun ({ichimoku.distance_to_kijun_pct:.1%} > 8%) — không FOMO mua đuổi, chờ nhịp điều chỉnh về vùng cầu."
        )
        return "WAIT_FOR_PULLBACK", reasons

    strong_sector = sector_quadrant in {"LEADING", "IMPROVING", None}
    if not fa_has_severe_risk and is_bullish_ta and strong_sector and setup.is_valid_risk_reward:
        reasons.append(
            "Hợp lưu đầy đủ: FA lành mạnh (không cờ đỏ nghiêm trọng), Chu kỳ Tuần Pha 2, giá trên Mây Kumo."
        )
        if sector_quadrant is not None:
            reasons.append(f"Ngành thuộc nhóm {sector_quadrant} trên Radar RRG vs VN-Index.")
        reasons.append(
            f"Tỷ lệ Rủi ro/Lợi nhuận đạt chuẩn quản trị vốn (R:R = {setup.risk_reward_ratio:.2f}x >= 2.0x)."
        )
        return "HIGH_CONVICTION_SETUP", reasons

    reasons.append(
        f"Theo dõi tích lũy: Chu kỳ Tuần {cycle.weekly_stage}, Ichimoku {ichimoku.price_vs_kumo}, R:R = {setup.risk_reward_ratio:.2f}x."
    )
    if sector_quadrant is not None:
        reasons.append(f"Vị thế ngành RRG hiện tại: {sector_quadrant}.")
    return "CONSTRUCTIVE_WATCHLIST", reasons
