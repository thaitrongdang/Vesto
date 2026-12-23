"""Pydantic v2 contracts for normalized VAS financial statements, ratios, and VN red flags."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class NormalizedVASStatement(BaseModel):
    """Unified VAS financial statement normalized to Billion VND with positive expense magnitudes."""

    ticker: str
    fiscal_year: int
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4"] = "FY"
    source: str = "VCI"
    unit: Literal["billion_vnd"] = "billion_vnd"

    # Income Statement (Bn VND)
    revenue: float | None = None
    cogs: float | None = None  # Always >= 0 after normalization
    gross_profit: float | None = None
    operating_profit: float | None = None
    interest_expense: float | None = None  # Always >= 0 after normalization
    profit_before_tax: float | None = None
    ebit: float | None = None
    ebitda: float | None = None
    net_income: float | None = None
    parent_net_income: float | None = None

    # Balance Sheet (Bn VND)
    current_assets: float | None = None
    cash_and_equivalents: float | None = None
    short_term_investments: float | None = None
    cash_and_short_term_investments: float | None = None
    short_term_receivables: float | None = None
    inventory: float | None = None
    total_assets: float | None = None
    current_liabilities: float | None = None
    short_term_debt: float | None = None
    long_term_debt: float | None = None
    total_debt: float | None = None
    total_equity: float | None = None

    # Cash Flow Statement (Bn VND)
    depreciation_and_amortization: float | None = None
    operating_cash_flow: float | None = None
    capex: float | None = None  # Always >= 0 after normalization


class RedFlag(BaseModel):
    """Deterministic Vietnam-market financial warning triggered by Python rules."""

    code: Literal[
        "LIQUIDITY_RISK",
        "FCF_DIVERGENCE",
        "CAPEX_DRIVEN_FCF_NEGATIVE",
        "RECEIVABLES_SURGE",
        "INVENTORY_BLOAT",
        "LEVERAGE_STRESS",
        "NEGATIVE_EQUITY",
    ]
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    metric: str
    value: float | None = None
    threshold: float | None = None
    message: str


class ComputedVASRatios(BaseModel):
    """12 mandatory deterministic VAS financial ratios + YoY growth metrics."""

    # Liquidity
    current_ratio: float | None = None
    quick_ratio: float | None = None
    cash_ratio: float | None = None

    # Profitability
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_profit_margin: float | None = None
    roe: float | None = None
    roa: float | None = None

    # Leverage & Solvency
    debt_to_equity: float | None = None
    interest_coverage: float | None = None
    net_debt_to_ebitda: float | None = None

    # Cash Flow Quality (Bn VND / ratio)
    free_cash_flow: float | None = None
    fcf_conversion: float | None = None

    # YoY Growth (requires prior fiscal period)
    revenue_yoy_growth: float | None = None
    net_income_yoy_growth: float | None = None
    gross_margin_yoy_bps: float | None = None


class FinancialAnalysisResult(BaseModel):
    """Top-level output returned by a FinancialAnalysisStrategy."""

    ticker: str
    fiscal_year: int
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4"] = "FY"
    strategy_name: str
    is_supported: bool = True
    unsupported_reason: str | None = None
    statement: NormalizedVASStatement | None = None
    ratios: ComputedVASRatios | None = None
    red_flags: list[RedFlag] = Field(default_factory=list)
