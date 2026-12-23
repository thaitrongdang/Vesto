"""Pydantic v2 schemas for Vietnam market OHLCV, company listings, VAS statements, and news."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class CompanyInfo(BaseModel):
    """Normalized Vietnamese listed equity metadata."""

    ticker: str = Field(min_length=1, max_length=10)
    exchange: str = Field(default="HOSE")
    name: str
    icb_sector: str = Field(default="Chưa phân loại")
    industry_detail: str | None = Field(default=None)
    is_financial_sector: bool = Field(default=False)
    default_peer_ticker: str | None = Field(default=None)

    @field_validator("ticker")
    @classmethod
    def _normalize_ticker(cls, value: str) -> str:
        return value.strip().upper()


class OHLCVBar(BaseModel):
    """Single daily or weekly OHLCV market bar (price unit: thousand VND or index points)."""

    ticker: str
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int = Field(ge=0)


class RawVASPeriodData(BaseModel):
    """Merged raw VAS financial statements for a single fiscal period."""

    ticker: str
    fiscal_year: int = Field(ge=1990, le=2100)
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4"] = "FY"
    source: str = Field(default="VCI")
    income_statement: dict[str, Any] = Field(default_factory=dict)
    balance_sheet: dict[str, Any] = Field(default_factory=dict)
    cash_flow: dict[str, Any] = Field(default_factory=dict)


class NewsItem(BaseModel):
    """Deduplicated Vietnamese market news article."""

    ticker: str
    url_hash: str = Field(min_length=64, max_length=64)
    title: str
    summary: str | None = None
    source: str
    published_at: datetime
    url: str
