"""Unit tests for Deterministic Quantitative ICB Peer Comparator (Task 19)."""

from __future__ import annotations

import pytest

from src.core.database import DatabaseManager
from src.core.models import Base, Company, FinancialSnapshot
from src.forensic.peer_compare import (
    PeerComparisonError,
    build_peer_comparison_matrix,
    compare_peers_from_db,
)
from src.forensic.schemas import PeerCompanySnapshot


@pytest.mark.unit
def test_peer_compare_builds_exact_deterministic_matrix_and_leaders() -> None:
    """FPT vs CMG vs ELC comparison computes exact medians, leaders, spreads, and red-flag counts."""
    records = [
        PeerCompanySnapshot(
            ticker="FPT",
            company_name="CTCP FPT",
            icb_sector="Công nghệ thông tin",
            is_financial_sector=False,
            fiscal_year=2025,
            computed_ratios={
                "gross_margin": 0.386,
                "operating_margin": 0.175,
                "net_profit_margin": 0.142,
                "roe": 0.285,
                "roa": 0.132,
                "current_ratio": 1.48,
                "debt_to_equity": 0.52,
                "interest_coverage": 18.4,
                "net_debt_to_ebitda": -0.65,
                "free_cash_flow": 7800.0,
                "fcf_conversion": 0.92,
                "revenue_yoy_growth": 0.194,
                "net_income_yoy_growth": 0.215,
            },
            red_flags=[],
        ),
        PeerCompanySnapshot(
            ticker="CMG",
            company_name="CTCP Tập đoàn Công nghệ CMC",
            icb_sector="Công nghệ thông tin",
            is_financial_sector=False,
            fiscal_year=2025,
            computed_ratios={
                "gross_margin": 0.192,
                "operating_margin": 0.068,
                "net_profit_margin": 0.052,
                "roe": 0.145,
                "roa": 0.061,
                "current_ratio": 1.15,
                "debt_to_equity": 0.98,
                "interest_coverage": 6.2,
                "net_debt_to_ebitda": 1.4,
                "free_cash_flow": 420.0,
                "fcf_conversion": 0.78,
                "revenue_yoy_growth": 0.112,
                "net_income_yoy_growth": 0.095,
            },
            red_flags=[{"code": "RECEIVABLES_SURGE", "severity": "MEDIUM"}],
        ),
        PeerCompanySnapshot(
            ticker="ELC",
            company_name="CTCP Công nghệ - Viễn thông Elcom",
            icb_sector="Công nghệ thông tin",
            is_financial_sector=False,
            fiscal_year=2025,
            computed_ratios={
                "gross_margin": 0.245,
                "operating_margin": 0.105,
                "net_profit_margin": 0.088,
                "roe": 0.168,
                "roa": 0.082,
                "current_ratio": 1.82,
                "debt_to_equity": 0.31,
                "interest_coverage": 12.0,
                "net_debt_to_ebitda": -0.2,
                "free_cash_flow": 180.0,
                "fcf_conversion": 0.85,
                "revenue_yoy_growth": 0.145,
                "net_income_yoy_growth": 0.130,
            },
            red_flags=[],
        ),
    ]

    result = build_peer_comparison_matrix(records)

    assert result.is_valid_comparison is True
    assert result.primary_ticker == "FPT"
    assert result.warnings == []
    assert result.same_icb_sector is True

    by_metric = {row.metric: row for row in result.metrics}

    # ROE (higher is better): FPT (0.285) leader, CMG (0.145) laggard, median = 0.168
    assert by_metric["roe"].leader_ticker == "FPT"
    assert by_metric["roe"].laggard_ticker == "CMG"
    assert by_metric["roe"].peer_median == pytest.approx(0.168)
    assert by_metric["roe"].spread == pytest.approx(0.14, abs=1e-4)
    assert by_metric["roe"].primary_delta_vs_median == pytest.approx(0.117, abs=1e-4)

    # Debt/Equity (lower is better!): ELC (0.31) leader, CMG (0.98) laggard, median = 0.52
    assert by_metric["debt_to_equity"].higher_is_better is False
    assert by_metric["debt_to_equity"].leader_ticker == "ELC"
    assert by_metric["debt_to_equity"].laggard_ticker == "CMG"
    assert by_metric["debt_to_equity"].peer_median == pytest.approx(0.52)

    # Red flag summaries preserved deterministically
    cmg_summary = next(p for p in result.peers if p.ticker == "CMG")
    assert cmg_summary.red_flags_count == 1
    assert cmg_summary.red_flag_codes == ["RECEIVABLES_SURGE"]
    assert len(result.quantitative_highlights) >= 2


@pytest.mark.unit
def test_peer_compare_blocks_mixing_banks_with_non_financial_companies() -> None:
    """VAS compliance guard MUST reject comparing a Bank (VCB) against a Non-Financial firm (FPT)."""
    records = [
        PeerCompanySnapshot(
            ticker="FPT",
            company_name="CTCP FPT",
            icb_sector="Công nghệ thông tin",
            is_financial_sector=False,
            fiscal_year=2025,
            computed_ratios={"roe": 0.285, "debt_to_equity": 0.52},
            red_flags=[],
        ),
        PeerCompanySnapshot(
            ticker="VCB",
            company_name="Ngân hàng TMCP Ngoại thương Việt Nam",
            icb_sector="Ngân hàng",
            is_financial_sector=True,
            fiscal_year=2025,
            computed_ratios={},
            red_flags=[],
        ),
    ]

    result = build_peer_comparison_matrix(records)

    assert result.is_valid_comparison is False
    assert result.blocked_reason is not None
    assert "VCB" in result.blocked_reason
    assert "BLOCKED_MIXED_FINANCIAL_NON_FINANCIAL" in result.warnings
    assert result.metrics == []


@pytest.mark.unit
def test_peer_compare_warns_on_cross_icb_sector_and_validates_bounds() -> None:
    """Cross-sector non-financial peers succeed with CROSS_ICB_SECTOR_WARNING; <2 tickers raises."""
    with pytest.raises(PeerComparisonError, match="2"):
        build_peer_comparison_matrix(
            [
                PeerCompanySnapshot(
                    ticker="FPT",
                    company_name="CTCP FPT",
                    icb_sector="Công nghệ thông tin",
                    is_financial_sector=False,
                    fiscal_year=2025,
                    computed_ratios={"roe": 0.28},
                )
            ]
        )

    cross_result = build_peer_comparison_matrix(
        [
            PeerCompanySnapshot(
                ticker="FPT",
                company_name="CTCP FPT",
                icb_sector="Công nghệ thông tin",
                is_financial_sector=False,
                fiscal_year=2025,
                computed_ratios={"roe": 0.285, "gross_margin": 0.386},
            ),
            PeerCompanySnapshot(
                ticker="HPG",
                company_name="CTCP Tập đoàn Hòa Phát",
                icb_sector="Tài nguyên Cơ bản",
                is_financial_sector=False,
                fiscal_year=2025,
                computed_ratios={"roe": 0.135, "gross_margin": 0.148},
            ),
        ]
    )
    assert cross_result.is_valid_comparison is True
    assert cross_result.same_icb_sector is False
    assert "CROSS_ICB_SECTOR_WARNING" in cross_result.warnings


@pytest.mark.unit
async def test_compare_peers_from_db_loads_financial_snapshots_deterministically() -> None:
    """Async DB loader reads `companies` + `financial_snapshots` and computes peer matrix."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add_all(
                [
                    Company(
                        ticker="HPG",
                        exchange="HOSE",
                        name="CTCP Tập đoàn Hòa Phát",
                        icb_sector="Tài nguyên Cơ bản",
                        is_financial_sector=False,
                    ),
                    Company(
                        ticker="HSG",
                        exchange="HOSE",
                        name="CTCP Tập đoàn Hoa Sen",
                        icb_sector="Tài nguyên Cơ bản",
                        is_financial_sector=False,
                    ),
                ]
            )
            session.add_all(
                [
                    FinancialSnapshot(
                        ticker="HPG",
                        fiscal_year=2025,
                        fiscal_period="FY",
                        source="VCI",
                        raw_vas_statements={"revenue": 140000.0},
                        computed_ratios={
                            "gross_margin": 0.148,
                            "roe": 0.135,
                            "debt_to_equity": 0.68,
                            "current_ratio": 1.32,
                        },
                        red_flags=[{"code": "CAPEX_DRIVEN_FCF_NEGATIVE", "severity": "LOW"}],
                    ),
                    FinancialSnapshot(
                        ticker="HSG",
                        fiscal_year=2025,
                        fiscal_period="FY",
                        source="VCI",
                        raw_vas_statements={"revenue": 39000.0},
                        computed_ratios={
                            "gross_margin": 0.112,
                            "roe": 0.088,
                            "debt_to_equity": 0.55,
                            "current_ratio": 1.54,
                        },
                        red_flags=[],
                    ),
                ]
            )

        report = await compare_peers_from_db(db=db, tickers=["hpg", "hsg"], fiscal_year=2025)
        assert report.is_valid_comparison is True
        assert report.primary_ticker == "HPG"
        by_metric = {row.metric: row for row in report.metrics}
        assert by_metric["gross_margin"].leader_ticker == "HPG"
        assert by_metric["debt_to_equity"].leader_ticker == "HSG"
        assert by_metric["current_ratio"].leader_ticker == "HSG"
    finally:
        await db.dispose()
