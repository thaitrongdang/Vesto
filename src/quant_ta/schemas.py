"""Pydantic v2 contracts for Vesto's Polars Sector RRG, Cycle, Ichimoku, VSA, and ATR setups."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

RRGQuadrant = Literal["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]
WeinsteinStage = Literal[
    "STAGE_1_BASE",
    "STAGE_2_UPTREND",
    "STAGE_3_TOP",
    "STAGE_4_DOWNTREND",
    "INSUFFICIENT_DATA",
]
MarketStructure = Literal["UPTREND_HH_HL", "DOWNTREND_LH_LL", "CONSOLIDATION"]
PriceVsKumo = Literal["ABOVE_CLOUD", "INSIDE_CLOUD", "BELOW_CLOUD"]
KumoColor = Literal["BULLISH_GREEN", "BEARISH_RED"]
TKSignal = Literal["GOLDEN_CROSS", "DEAD_CROSS", "BULLISH_ALIGNED", "BEARISH_ALIGNED", "NEUTRAL"]
VSASignalType = Literal[
    "STOPPING_VOLUME",
    "NO_SUPPLY",
    "POCKET_PIVOT_BREAKOUT",
    "UPTHRUST_DISTRIBUTION",
    "EFFORT_VS_RESULT_WARN",
]
ConfluenceRating = Literal[
    "HIGH_CONVICTION_SETUP",
    "CONSTRUCTIVE_WATCHLIST",
    "WAIT_FOR_PULLBACK",
    "SPECULATIVE_TRAP_WARNING",
    "AVOID_OR_DEFENSIVE",
]


class SectorRRGResult(BaseModel):
    """Relative Rotation Graph position and breadth for an ICB sector vs VN-Index."""

    snapshot_date: date
    icb_sector: str
    rs_ratio: float
    rs_momentum: float
    quadrant: RRGQuadrant
    breadth_above_ma50: float = Field(ge=0.0, le=1.0)
    constituent_count: int = Field(ge=1)
    trail_5w: list[tuple[float, float]] = Field(default_factory=list)


class PivotPoint(BaseModel):
    """Confirmed swing high or swing low point (zero look-ahead bias)."""

    trade_date: date
    price: float
    kind: Literal["HIGH", "LOW"]
    confirmed: bool = True


class CycleAnalysisResult(BaseModel):
    """Weekly Stan Weinstein 4-stage cycle & Pivot ZigZag market structure."""

    ticker: str
    as_of_date: date
    weekly_stage: WeinsteinStage
    market_structure: MarketStructure
    latest_close: float
    ma30_weekly: float | None = None
    ma30_slope_pct: float | None = None
    pivots: list[PivotPoint] = Field(default_factory=list)
    nearest_support_pivot: float | None = None
    nearest_resistance_pivot: float | None = None


class IchimokuPoint(BaseModel):
    """Single bar of Ichimoku Kinko Hyo values formatted for Lightweight Charts v5."""

    trade_date: date
    close: float
    tenkan_sen: float | None = None
    kijun_sen: float | None = None
    senkou_span_a: float | None = None
    senkou_span_b: float | None = None
    chikou_span: float | None = None


class IchimokuAnalysisResult(BaseModel):
    """Deterministic Ichimoku Kinko Hyo (9, 26, 52) snapshot and chart series."""

    ticker: str
    as_of_date: date
    latest_close: float
    tenkan_sen: float | None = None
    kijun_sen: float | None = None
    current_kumo_top: float | None = None
    current_kumo_bottom: float | None = None
    price_vs_kumo: PriceVsKumo
    current_kumo_color: KumoColor
    future_kumo_color: KumoColor
    kumo_twist_bullish: bool = False
    tk_signal: TKSignal
    chikou_clear: bool = False
    distance_to_kijun_pct: float | None = None
    series: list[IchimokuPoint] = Field(default_factory=list)


class VSASignal(BaseModel):
    """Single quantitative Volume Spread Analysis event."""

    trade_date: date
    signal_type: VSASignalType
    close: float
    volume: int
    spread_ratio: float
    clv: float
    rvol: float


class TradeSetup(BaseModel):
    """Deterministic ATR + Pivot/Kumo reference zones obeying SL < Entry < Target."""

    entry_low: float
    entry_high: float
    entry_mid: float
    stop_loss: float
    target_1: float
    target_2: float
    atr_14: float
    risk_reward_ratio: float
    is_valid_risk_reward: bool


class TechnicalAnalysisReport(BaseModel):
    """Unified output produced by Node 2D (Polars Cycle, Ichimoku, VSA & ATR Setup Engine)."""

    ticker: str
    as_of_date: date
    sector_quadrant: RRGQuadrant | None = None
    cycle: CycleAnalysisResult
    ichimoku: IchimokuAnalysisResult
    recent_vsa_signals: list[VSASignal] = Field(default_factory=list)
    trade_setup: TradeSetup
    confluence_rating: ConfluenceRating
    confluence_reasons: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Các vùng giá tham chiếu (Entry/Stop-Loss/Target) được tính hoàn toàn từ mô hình toán học "
        "(Pivot/Kumo/ATR) nhằm hỗ trợ phân tích & quản trị rủi ro, không phải khuyến nghị mua/bán."
    )
