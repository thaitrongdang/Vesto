"""Unit tests for VAS account normalization and NonFinancial/Bank strategy boundary."""

from __future__ import annotations

import pytest

from src.data_sync.schemas import RawVASPeriodData
from src.quant_fa.strategies import (
    BankVASStrategy,
    NonFinancialVASStrategy,
    select_financial_strategy,
)
from src.quant_fa.vas_mapper import map_raw_vas_statement


@pytest.mark.unit
def test_map_real_fpt_vietcap_vas_statement_normalizes_units_and_signs() -> None:
    """Raw VND figures and negative COGS/Interest/CapEx from Vietcap IQ normalize to positive Bn VND."""
    raw = RawVASPeriodData(
        ticker="FPT",
        fiscal_year=2025,
        fiscal_period="FY",
        source="VCI",
        income_statement={
            "isa3": 70_112_825_100_710.0,
            "isa4": -44_224_295_588_297.0,
            "isa5": 25_888_529_512_413.0,
            "isa8": -809_759_601_156.0,
            "isa11": 12_951_675_964_776.0,
            "isa16": 13_050_000_000_000.0,
            "isa20": 11_232_339_450_734.0,
            "isa22": 9_376_127_629_501.0,
        },
        balance_sheet={
            "bsa1": 58_137_438_254_908.0,
            "bsa2": 10_522_105_729_992.0,
            "bsa5": 29_630_986_737_440.0,
            "bsa8": 14_402_017_450_105.0,
            "bsa15": 2_193_769_802_339.0,
            "bsa53": 88_141_991_634_625.0,
            "bsa55": 41_524_928_721_230.0,
            "bsa56": 19_169_697_497_955.0,
            "bsa71": 1_903_789_988_184.0,
            "bsa78": 43_748_040_747_539.0,
        },
        cash_flow={
            "cfa2": 2_914_178_360_732.0,
            "cfa18": 10_136_043_915_911.0,
            "cfa19": -5_097_919_349_856.0,
        },
    )

    stmt = map_raw_vas_statement(raw)

    assert stmt.ticker == "FPT"
    assert stmt.unit == "billion_vnd"
    assert stmt.revenue == pytest.approx(70_112.8251, rel=1e-4)
    assert stmt.cogs == pytest.approx(44_224.2956, rel=1e-4)
    assert stmt.gross_profit == pytest.approx(25_888.5295, rel=1e-4)
    assert stmt.interest_expense == pytest.approx(809.7596, rel=1e-4)
    # EBIT = Profit Before Tax + Interest Expense
    assert stmt.ebit == pytest.approx(13_859.7596, rel=1e-4)
    # EBITDA = EBIT + D&A
    assert stmt.ebitda == pytest.approx(16_773.9380, rel=1e-4)
    assert stmt.net_income == pytest.approx(11_232.3395, rel=1e-4)
    assert stmt.capex == pytest.approx(5_097.9193, rel=1e-4)
    assert stmt.cash_and_short_term_investments == pytest.approx(40_153.0925, rel=1e-4)
    assert stmt.total_debt == pytest.approx(21_073.4875, rel=1e-4)


@pytest.mark.unit
def test_map_already_billion_vnd_vietnamese_aliases() -> None:
    """Already-scaled Billion VND Vietnamese keys should not be divided by 1e9 again."""
    raw = RawVASPeriodData(
        ticker="HPG",
        fiscal_year=2025,
        fiscal_period="FY",
        source="CUSTOM",
        income_statement={
            "Doanh thu thuần": 154_210.0,
            "Giá vốn hàng bán": 132_930.0,
            "Chi phí lãi vay": 3_100.0,
            "Lợi nhuận trước thuế": 17_800.0,
            "Lợi nhuận sau thuế": 15_480.0,
        },
        balance_sheet={
            "Tài sản ngắn hạn": 92_000.0,
            "Tiền và tương đương tiền": 14_500.0,
            "Đầu tư tài chính ngắn hạn": 12_000.0,
            "Các khoản phải thu ngắn hạn": 11_200.0,
            "Hàng tồn kho": 41_800.0,
            "Tổng tài sản": 225_000.0,
            "Nợ ngắn hạn": 74_000.0,
            "Vay ngắn hạn": 48_000.0,
            "Vay dài hạn": 34_000.0,
            "Vốn chủ sở hữu": 111_000.0,
        },
        cash_flow={
            "Khấu hao TSCĐ": 7_400.0,
            "Lưu chuyển tiền thuần từ hoạt động kinh doanh": 16_200.0,
            "Mua sắm TSCĐ": -27_600.0,
        },
    )

    stmt = map_raw_vas_statement(raw)
    assert stmt.revenue == pytest.approx(154_210.0)
    assert stmt.gross_profit == pytest.approx(21_280.0)
    assert stmt.capex == pytest.approx(27_600.0)
    assert stmt.total_debt == pytest.approx(82_000.0)


@pytest.mark.unit
def test_strategy_selector_guards_banks_from_non_financial_formulas() -> None:
    """Banks must route to BankVASStrategy and refuse non-financial Current Ratio calculations."""
    non_fin = select_financial_strategy(is_financial_sector=False, icb_sector="Công nghệ")
    assert isinstance(non_fin, NonFinancialVASStrategy)

    bank_by_flag = select_financial_strategy(is_financial_sector=True, icb_sector="Ngân hàng")
    assert isinstance(bank_by_flag, BankVASStrategy)

    bank_by_name = select_financial_strategy(is_financial_sector=False, icb_sector="Ngân hàng TMCP")
    assert isinstance(bank_by_name, BankVASStrategy)

    bank_by_broad_sector = select_financial_strategy(
        is_financial_sector=False, icb_sector="Tài chính"
    )
    assert isinstance(bank_by_broad_sector, BankVASStrategy)

    dummy_raw = RawVASPeriodData(ticker="VCB", fiscal_year=2025, fiscal_period="FY")
    result = bank_by_flag.evaluate(map_raw_vas_statement(dummy_raw))
    assert result.is_supported is False
    assert result.ratios is None
    assert "NIM" in (result.unsupported_reason or "")
    assert "NPL" in (result.unsupported_reason or "")
