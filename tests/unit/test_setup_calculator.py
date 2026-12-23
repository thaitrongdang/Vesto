"""Unit tests for deterministic ATR trade setup invariants and FA x TA confluence classifier."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from src.data_sync.schemas import OHLCVBar
from src.quant_fa.schemas import FinancialAnalysisResult, RedFlag
from src.quant_ta.engine import run_technical_analysis
from src.quant_ta.schemas import (
    CycleAnalysisResult,
    IchimokuAnalysisResult,
    TradeSetup,
)
from src.quant_ta.setup_calculator import (
    calculate_atr_14,
    calculate_trade_setup,
    classify_confluence,
)


def _make_trend_bars(ticker: str, n: int = 230) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    cur = date(2024, 6, 3)
    for i in range(n):
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        c = 100.0 + 0.25 * i + 2.0 * math.sin(i * 0.2)
        bars.append(
            OHLCVBar(
                ticker=ticker,
                trade_date=cur,
                open=round(c - 0.5, 3),
                high=round(c + 1.4, 3),
                low=round(c - 1.4, 3),
                close=round(c, 3),
                volume=2_000_000,
            )
        )
        cur += timedelta(days=1)
    return bars


def _healthy_fa(ticker: str = "FPT") -> FinancialAnalysisResult:
    return FinancialAnalysisResult(
        ticker=ticker,
        fiscal_year=2025,
        strategy_name="NonFinancialVASStrategy",
        is_supported=True,
        red_flags=[],
    )


def _high_risk_fa(ticker: str = "SPEC") -> FinancialAnalysisResult:
    return FinancialAnalysisResult(
        ticker=ticker,
        fiscal_year=2025,
        strategy_name="NonFinancialVASStrategy",
        is_supported=True,
        red_flags=[
            RedFlag(
                code="FCF_DIVERGENCE",
                severity="HIGH",
                metric="operating_cash_flow",
                value=-400.0,
                threshold=0.0,
                message="OCF âm dù LNST dương.",
            )
        ],
    )


@pytest.mark.unit
def test_atr_and_trade_setup_strictly_obey_risk_management_invariants() -> None:
    """Every generated trade setup must strictly satisfy 0 < SL < EntryLow <= EntryHigh < TP1 < TP2."""
    bars = _make_trend_bars("FPT", 60)
    atr = calculate_atr_14(bars)
    assert atr > 0

    cycle = CycleAnalysisResult(
        ticker="FPT",
        as_of_date=bars[-1].trade_date,
        weekly_stage="STAGE_2_UPTREND",
        market_structure="UPTREND_HH_HL",
        latest_close=140.0,
        nearest_support_pivot=136.0,
        nearest_resistance_pivot=158.0,
    )
    ichi = IchimokuAnalysisResult(
        ticker="FPT",
        as_of_date=bars[-1].trade_date,
        latest_close=140.0,
        tenkan_sen=139.0,
        kijun_sen=137.0,
        current_kumo_top=135.0,
        current_kumo_bottom=131.0,
        price_vs_kumo="ABOVE_CLOUD",
        current_kumo_color="BULLISH_GREEN",
        future_kumo_color="BULLISH_GREEN",
        tk_signal="BULLISH_ALIGNED",
        chikou_clear=True,
        distance_to_kijun_pct=0.0219,
    )

    setup = calculate_trade_setup(cycle=cycle, ichimoku=ichi, atr_14=atr)
    assert (
        0.0
        < setup.stop_loss
        < setup.entry_low
        <= setup.entry_high
        < setup.target_1
        < setup.target_2
    )
    expected_rr = round((setup.target_1 - setup.entry_mid) / (setup.entry_mid - setup.stop_loss), 2)
    assert setup.risk_reward_ratio == pytest.approx(expected_rr, abs=0.02)
    assert setup.is_valid_risk_reward is True


@pytest.mark.unit
def test_confluence_classifier_covers_all_five_fa_ta_scenarios() -> None:
    """Verify HIGH_CONVICTION, WAIT_FOR_PULLBACK, SPECULATIVE_TRAP, AVOID, and WATCHLIST."""
    as_of = date(2025, 12, 19)
    valid_setup = TradeSetup(
        entry_low=138.0,
        entry_high=140.5,
        entry_mid=139.25,
        stop_loss=132.0,
        target_1=156.0,
        target_2=164.0,
        atr_14=3.0,
        risk_reward_ratio=2.31,
        is_valid_risk_reward=True,
    )
    bull_cycle = CycleAnalysisResult(
        ticker="FPT",
        as_of_date=as_of,
        weekly_stage="STAGE_2_UPTREND",
        market_structure="UPTREND_HH_HL",
        latest_close=140.0,
    )
    bull_ichi = IchimokuAnalysisResult(
        ticker="FPT",
        as_of_date=as_of,
        latest_close=140.0,
        price_vs_kumo="ABOVE_CLOUD",
        current_kumo_color="BULLISH_GREEN",
        future_kumo_color="BULLISH_GREEN",
        tk_signal="BULLISH_ALIGNED",
        chikou_clear=True,
        distance_to_kijun_pct=0.03,
    )

    # 1. HIGH_CONVICTION_SETUP
    rating1, _ = classify_confluence(
        cycle=bull_cycle,
        ichimoku=bull_ichi,
        setup=valid_setup,
        sector_quadrant="LEADING",
        fa_result=_healthy_fa(),
    )
    assert rating1 == "HIGH_CONVICTION_SETUP"

    # 2. WAIT_FOR_PULLBACK (overextended > 8% above Kijun)
    stretched_ichi = bull_ichi.model_copy(update={"distance_to_kijun_pct": 0.105})
    rating2, _ = classify_confluence(
        cycle=bull_cycle,
        ichimoku=stretched_ichi,
        setup=valid_setup,
        sector_quadrant="LEADING",
        fa_result=_healthy_fa(),
    )
    assert rating2 == "WAIT_FOR_PULLBACK"

    # 3. SPECULATIVE_TRAP_WARNING (FA HIGH red flag + Bullish TA)
    rating3, _ = classify_confluence(
        cycle=bull_cycle,
        ichimoku=bull_ichi,
        setup=valid_setup,
        sector_quadrant="LEADING",
        fa_result=_high_risk_fa(),
    )
    assert rating3 == "SPECULATIVE_TRAP_WARNING"

    # 4. AVOID_OR_DEFENSIVE (Stage 4 downtrend)
    bear_cycle = bull_cycle.model_copy(update={"weekly_stage": "STAGE_4_DOWNTREND"})
    rating4, _ = classify_confluence(
        cycle=bear_cycle,
        ichimoku=bull_ichi.model_copy(update={"price_vs_kumo": "BELOW_CLOUD"}),
        setup=valid_setup,
        sector_quadrant="LAGGING",
        fa_result=_healthy_fa(),
    )
    assert rating4 == "AVOID_OR_DEFENSIVE"

    # 5. CONSTRUCTIVE_WATCHLIST (Stage 1 base + healthy FA)
    base_cycle = bull_cycle.model_copy(update={"weekly_stage": "STAGE_1_BASE"})
    rating5, _ = classify_confluence(
        cycle=base_cycle,
        ichimoku=bull_ichi.model_copy(update={"price_vs_kumo": "INSIDE_CLOUD"}),
        setup=valid_setup,
        sector_quadrant="IMPROVING",
        fa_result=_healthy_fa(),
    )
    assert rating5 == "CONSTRUCTIVE_WATCHLIST"


@pytest.mark.unit
def test_run_technical_analysis_facade_produces_complete_report() -> None:
    """Unified facade runs Cycle + Ichimoku + VSA + ATR Setup + Confluence end-to-end."""
    bars = _make_trend_bars("FPT", 230)
    report = run_technical_analysis(
        "FPT",
        bars,
        sector_quadrant="LEADING",
        fa_result=_healthy_fa("FPT"),
    )
    assert report.ticker == "FPT"
    assert report.cycle.weekly_stage == "STAGE_2_UPTREND"
    assert report.ichimoku.price_vs_kumo == "ABOVE_CLOUD"
    assert report.trade_setup.stop_loss < report.trade_setup.entry_low < report.trade_setup.target_1
    assert "không phải khuyến nghị mua/bán" in report.disclaimer
