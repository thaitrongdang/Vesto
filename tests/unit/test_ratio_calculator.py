"""Hand-verified unit tests for deterministic VAS financial ratios and 5 Vietnam red flags."""

from __future__ import annotations

import pytest

from src.quant_fa.ratio_calculator import calculate_vas_ratios, safe_divide
from src.quant_fa.schemas import NormalizedVASStatement
from src.quant_fa.strategies import select_financial_strategy


@pytest.mark.unit
def test_safe_divide_handles_zero_and_none() -> None:
    """Division by zero or None returns None without raising ZeroDivisionError."""
    assert safe_divide(100.0, 0.0) is None
    assert safe_divide(100.0, 1e-12) is None
    assert safe_divide(None, 50.0) is None
    assert safe_divide(100.0, None) is None
    assert safe_divide(25.0, 100.0) == 0.25


@pytest.mark.unit
def test_hand_verified_healthy_fpt_ratios_and_yoy_growth() -> None:
    """Verify all 12 ratios and YoY metrics against hand-calculated FPT figures."""
    prev = NormalizedVASStatement(
        ticker="FPT",
        fiscal_year=2024,
        revenue=62_849.0,
        gross_profit=23_694.0,
        net_income=9_420.0,
        total_assets=72_000.0,
        total_equity=36_000.0,
        short_term_receivables=12_000.0,
        inventory=2_000.0,
    )
    curr = NormalizedVASStatement(
        ticker="FPT",
        fiscal_year=2025,
        revenue=70_112.83,
        cogs=44_224.30,
        gross_profit=25_888.53,
        interest_expense=809.76,
        ebit=13_859.76,
        ebitda=16_773.94,
        net_income=11_232.34,
        current_assets=58_137.44,
        cash_and_equivalents=10_522.11,
        short_term_investments=29_630.99,
        cash_and_short_term_investments=40_153.10,
        short_term_receivables=14_402.02,
        inventory=2_193.77,
        total_assets=88_141.99,
        current_liabilities=41_524.93,
        short_term_debt=19_169.70,
        long_term_debt=1_903.79,
        total_debt=21_073.49,
        total_equity=43_748.04,
        depreciation_and_amortization=2_914.18,
        operating_cash_flow=10_136.04,
        capex=5_097.92,
    )

    ratios, flags = calculate_vas_ratios(curr, prev)

    # Liquidity
    assert ratios.current_ratio == pytest.approx(58_137.44 / 41_524.93, abs=1e-4)
    assert ratios.quick_ratio == pytest.approx((58_137.44 - 2_193.77) / 41_524.93, abs=1e-4)
    assert ratios.cash_ratio == pytest.approx(40_153.10 / 41_524.93, abs=1e-4)

    # Profitability (ROE & ROA use average equity/assets when prior year available)
    assert ratios.gross_margin == pytest.approx(25_888.53 / 70_112.83, abs=1e-4)
    assert ratios.operating_margin == pytest.approx(13_859.76 / 70_112.83, abs=1e-4)
    assert ratios.net_profit_margin == pytest.approx(11_232.34 / 70_112.83, abs=1e-4)
    avg_equity = (36_000.0 + 43_748.04) / 2
    avg_assets = (72_000.0 + 88_141.99) / 2
    assert ratios.roe == pytest.approx(11_232.34 / avg_equity, abs=1e-4)
    assert ratios.roa == pytest.approx(11_232.34 / avg_assets, abs=1e-4)

    # Leverage & Solvency
    assert ratios.debt_to_equity == pytest.approx(21_073.49 / 43_748.04, abs=1e-4)
    assert ratios.interest_coverage == pytest.approx(13_859.76 / 809.76, abs=1e-4)
    net_debt = 21_073.49 - 40_153.10
    assert ratios.net_debt_to_ebitda == pytest.approx(net_debt / 16_773.94, abs=1e-4)

    # Cash Flow Quality
    assert ratios.free_cash_flow == pytest.approx(10_136.04 - 5_097.92, abs=1e-3)
    assert ratios.fcf_conversion == pytest.approx((10_136.04 - 5_097.92) / 11_232.34, abs=1e-4)

    # YoY Growth
    assert ratios.revenue_yoy_growth == pytest.approx((70_112.83 - 62_849.0) / 62_849.0, abs=1e-4)
    assert ratios.net_income_yoy_growth == pytest.approx((11_232.34 - 9_420.0) / 9_420.0, abs=1e-4)

    # FPT has strong cash, healthy OCF, modest CapEx — only mild FCF conversion < 0.5 check
    flag_codes = {f.code for f in flags}
    assert "LIQUIDITY_RISK" not in flag_codes
    assert "LEVERAGE_STRESS" not in flag_codes
    assert "NEGATIVE_EQUITY" not in flag_codes


@pytest.mark.unit
def test_distinguishes_capex_expansion_fcf_negative_from_ocf_divergence() -> None:
    """Positive OCF with heavy CapEx (HPG Dung Quat 2) yields MEDIUM CapEx flag, not HIGH OCF fraud flag."""
    hpg_capex = NormalizedVASStatement(
        ticker="HPG",
        fiscal_year=2025,
        revenue=154_210.0,
        net_income=15_480.0,
        operating_cash_flow=16_200.0,
        capex=27_600.0,
        current_assets=92_000.0,
        current_liabilities=74_000.0,
        total_equity=111_000.0,
        total_debt=82_000.0,
    )
    ratios, flags = calculate_vas_ratios(hpg_capex)
    assert ratios.free_cash_flow == pytest.approx(-11_400.0)
    codes = {f.code: f.severity for f in flags}
    assert codes["CAPEX_DRIVEN_FCF_NEGATIVE"] == "MEDIUM"
    assert "FCF_DIVERGENCE" not in codes

    # True earnings-quality divergence: Net Income > 0 while OCF < 0 -> HIGH severity
    paper_profit = NormalizedVASStatement(
        ticker="FAKE",
        fiscal_year=2025,
        revenue=10_000.0,
        net_income=1_200.0,
        operating_cash_flow=-300.0,
        capex=500.0,
    )
    _, bad_flags = calculate_vas_ratios(paper_profit)
    bad_codes = {f.code: f.severity for f in bad_flags}
    assert bad_codes["FCF_DIVERGENCE"] == "HIGH"


@pytest.mark.unit
def test_liquidity_receivables_inventory_and_leverage_red_flags() -> None:
    """Verify LIQUIDITY_RISK, RECEIVABLES_SURGE, INVENTORY_BLOAT, and LEVERAGE_STRESS triggers."""
    prev = NormalizedVASStatement(
        ticker="RISK",
        fiscal_year=2024,
        revenue=10_000.0,
        short_term_receivables=1_000.0,
        inventory=1_500.0,
        total_assets=10_000.0,
    )
    curr = NormalizedVASStatement(
        ticker="RISK",
        fiscal_year=2025,
        revenue=10_100.0,  # +1% YoY (flat)
        ebit=400.0,
        interest_expense=350.0,  # Interest coverage = 1.14 < 2.0
        current_assets=4_000.0,
        cash_and_short_term_investments=600.0,
        short_term_receivables=1_500.0,  # +50% YoY vs +1% rev -> surge!
        inventory=2_600.0,  # 26% of assets vs 15% prev (+11pp) while rev flat -> bloat!
        total_assets=10_000.0,
        current_liabilities=5_000.0,  # Current Ratio = 0.80 < 1.0
        short_term_debt=2_000.0,  # Cash 600 < ST debt 2000 -> liquidity risk!
        total_debt=7_500.0,
        total_equity=3_000.0,  # D/E = 2.50 > 2.0 -> leverage stress!
    )
    _, flags = calculate_vas_ratios(curr, prev)
    codes = {f.code for f in flags}
    assert {"LIQUIDITY_RISK", "RECEIVABLES_SURGE", "INVENTORY_BLOAT", "LEVERAGE_STRESS"} <= codes


@pytest.mark.unit
def test_negative_equity_zero_debt_and_negative_prior_yoy_edge_cases() -> None:
    """Negative equity must null out ROE and D/E; negative prior net income uses |prev| for YoY."""
    prev = NormalizedVASStatement(ticker="EDGE", fiscal_year=2024, net_income=-200.0)
    curr = NormalizedVASStatement(
        ticker="EDGE",
        fiscal_year=2025,
        net_income=-100.0,  # Loss narrowed by 50% -> YoY = (-100 - (-200)) / |-200| = +0.5
        total_equity=-500.0,
        total_debt=1_000.0,
        current_liabilities=0.0,
        interest_expense=0.0,
        ebitda=-50.0,
    )
    ratios, flags = calculate_vas_ratios(curr, prev)
    assert ratios.roe is None
    assert ratios.debt_to_equity is None
    assert ratios.current_ratio is None
    assert ratios.interest_coverage is None
    assert ratios.net_debt_to_ebitda is None
    assert ratios.net_income_yoy_growth == pytest.approx(0.5)
    assert "NEGATIVE_EQUITY" in {f.code for f in flags}


@pytest.mark.unit
def test_non_financial_strategy_uses_deterministic_calculator_by_default() -> None:
    """select_financial_strategy defaults to running calculate_vas_ratios automatically."""
    strategy = select_financial_strategy(is_financial_sector=False, icb_sector="Thép")
    stmt = NormalizedVASStatement(
        ticker="HPG",
        fiscal_year=2025,
        revenue=100_000.0,
        gross_profit=14_000.0,
        current_assets=60_000.0,
        current_liabilities=40_000.0,
    )
    result = strategy.evaluate(stmt)
    assert result.is_supported is True
    assert result.ratios is not None
    assert result.ratios.gross_margin == pytest.approx(0.14)
    assert result.ratios.current_ratio == pytest.approx(1.5)
