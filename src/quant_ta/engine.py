"""Unified facade orchestrating Vesto's deterministic Polars TA, Cycle, Ichimoku, VSA & Confluence."""

from __future__ import annotations

from src.data_sync.schemas import OHLCVBar
from src.quant_fa.schemas import FinancialAnalysisResult
from src.quant_ta.cycle_engine import analyze_weekly_cycle
from src.quant_ta.ichimoku import compute_ichimoku
from src.quant_ta.schemas import RRGQuadrant, TechnicalAnalysisReport
from src.quant_ta.setup_calculator import (
    calculate_atr_14,
    calculate_trade_setup,
    classify_confluence,
)
from src.quant_ta.vsa_detector import detect_vsa_signals


def run_technical_analysis(
    ticker: str,
    daily_bars: list[OHLCVBar],
    *,
    sector_quadrant: RRGQuadrant | None = None,
    fa_result: FinancialAnalysisResult | None = None,
    vsa_lookback_bars: int = 30,
) -> TechnicalAnalysisReport:
    """Run all deterministic TA sub-engines and synthesize an FA x TA Confluence report."""
    clean_ticker = ticker.strip().upper()
    cycle = analyze_weekly_cycle(clean_ticker, daily_bars)
    ichimoku = compute_ichimoku(clean_ticker, daily_bars)
    vsa_signals = detect_vsa_signals(daily_bars, lookback_bars=vsa_lookback_bars)
    atr_14 = calculate_atr_14(daily_bars)
    setup = calculate_trade_setup(cycle=cycle, ichimoku=ichimoku, atr_14=atr_14)
    rating, reasons = classify_confluence(
        cycle=cycle,
        ichimoku=ichimoku,
        setup=setup,
        sector_quadrant=sector_quadrant,
        fa_result=fa_result,
    )

    return TechnicalAnalysisReport(
        ticker=clean_ticker,
        as_of_date=ichimoku.as_of_date,
        sector_quadrant=sector_quadrant,
        cycle=cycle,
        ichimoku=ichimoku,
        recent_vsa_signals=vsa_signals,
        trade_setup=setup,
        confluence_rating=rating,
        confluence_reasons=reasons,
    )
