"""Strongly typed Pydantic v2 HTTP API schemas and boundary validators for Vesto."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

TICKER_PATH_PATTERN = r"^[A-Za-z0-9]{2,10}$"
TimeframeParam = Literal["1D", "1W"]


class SectorRRGItemResponse(BaseModel):
    icb_sector: str
    rs_ratio: float
    rs_momentum: float
    quadrant: str
    breadth_above_ma50: float | None = None
    trail_5w: list[dict[str, Any]] = Field(default_factory=list)


class SectorRRGListResponse(BaseModel):
    snapshot_date: date | None = None
    sectors: list[SectorRRGItemResponse] = Field(default_factory=list)


class ScreenerItemResponse(BaseModel):
    ticker: str
    exchange: str
    name: str
    icb_sector: str
    is_financial_sector: bool
    sector_quadrant: str | None = None
    fiscal_year: int | None = None
    roe: float | None = None
    gross_margin: float | None = None
    debt_to_equity: float | None = None
    revenue_yoy_growth: float | None = None
    red_flags_count: int = 0


class ScreenerListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    sector_filter: str | None = None
    items: list[ScreenerItemResponse] = Field(default_factory=list)


class ChartCandlePoint(BaseModel):
    """OHLCV point formatted directly for TradingView Lightweight Charts v5."""

    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class ChartPayloadResponse(BaseModel):
    """Complete TradingView Lightweight Charts v5 technical analysis payload."""

    ticker: str
    timeframe: TimeframeParam
    as_of_date: date
    sector_quadrant: str | None = None
    candles: list[ChartCandlePoint]
    cycle: dict[str, Any]
    ichimoku: dict[str, Any]
    vsa_markers: list[dict[str, Any]]
    trade_setup: dict[str, Any]
    confluence_rating: str
    confluence_reasons: list[str]
    disclaimer: str
