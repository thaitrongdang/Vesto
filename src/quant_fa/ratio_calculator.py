"""Pure deterministic VAS financial ratio engine and Vietnam-market red-flag detector.

ZERO-HALLUCINATION MATH POLICY:
All numerical ratios and growth rates MUST be computed here in pure Python and injected
into downstream LLM agents as immutable verified JSON facts.
"""

from __future__ import annotations

import math

from src.quant_fa.schemas import ComputedVASRatios, NormalizedVASStatement, RedFlag

EPSILON = 1e-9


def safe_divide(
    numerator: float | None,
    denominator: float | None,
    *,
    require_positive_denominator: bool = False,
    digits: int = 4,
) -> float | None:
    """Safely divide two optional floats, returning None on missing/zero/invalid denominators."""
    if numerator is None or denominator is None:
        return None
    if not (math.isfinite(numerator) and math.isfinite(denominator)):
        return None
    if require_positive_denominator:
        if denominator <= EPSILON:
            return None
    elif abs(denominator) <= EPSILON:
        return None
    return round(numerator / denominator, digits)


def _yoy_growth(current: float | None, previous: float | None) -> float | None:
    """Compute YoY growth using |previous| in denominator so negative prior years behave accurately."""
    if current is None or previous is None or abs(previous) <= EPSILON:
        return None
    return round((current - previous) / abs(previous), 4)


def _average_or_current(current: float | None, previous: float | None) -> float | None:
    if current is None:
        return None
    if previous is None:
        return current
    return (current + previous) / 2.0


def calculate_vas_ratios(
    current: NormalizedVASStatement,
    previous: NormalizedVASStatement | None = None,
) -> tuple[ComputedVASRatios, list[RedFlag]]:
    """Compute 12 mandatory VAS ratios, YoY growth metrics, and Vietnam-specific red flags."""
    # 1. Liquidity Ratios
    current_ratio = safe_divide(
        current.current_assets, current.current_liabilities, require_positive_denominator=True
    )
    quick_numerator = (
        current.current_assets - (current.inventory or 0.0)
        if current.current_assets is not None
        else None
    )
    quick_ratio = safe_divide(
        quick_numerator, current.current_liabilities, require_positive_denominator=True
    )
    cash_basis = (
        current.cash_and_short_term_investments
        if current.cash_and_short_term_investments is not None
        else current.cash_and_equivalents
    )
    cash_ratio = safe_divide(
        cash_basis, current.current_liabilities, require_positive_denominator=True
    )

    # 2. Profitability Ratios
    gross_profit = current.gross_profit
    if gross_profit is None and current.revenue is not None and current.cogs is not None:
        gross_profit = current.revenue - current.cogs

    gross_margin = safe_divide(gross_profit, current.revenue, require_positive_denominator=True)
    operating_margin = safe_divide(current.ebit, current.revenue, require_positive_denominator=True)
    net_profit_margin = safe_divide(
        current.net_income, current.revenue, require_positive_denominator=True
    )

    avg_equity = _average_or_current(
        current.total_equity, previous.total_equity if previous else None
    )
    avg_assets = _average_or_current(
        current.total_assets, previous.total_assets if previous else None
    )
    # Guard: if current or average equity <= 0, ROE is mathematically meaningless (avoid -/- = +)
    roe = (
        safe_divide(current.net_income, avg_equity, require_positive_denominator=True)
        if (current.total_equity is not None and current.total_equity > EPSILON)
        else None
    )
    roa = safe_divide(current.net_income, avg_assets, require_positive_denominator=True)

    # 3. Leverage & Solvency Ratios
    debt_to_equity = safe_divide(
        current.total_debt, current.total_equity, require_positive_denominator=True
    )
    interest_coverage = safe_divide(
        current.ebit, current.interest_expense, require_positive_denominator=True
    )
    net_debt = current.total_debt - (cash_basis or 0.0) if current.total_debt is not None else None
    net_debt_to_ebitda = safe_divide(net_debt, current.ebitda, require_positive_denominator=True)

    # 4. Cash Flow Quality
    free_cash_flow: float | None = None
    if current.operating_cash_flow is not None:
        free_cash_flow = round(current.operating_cash_flow - (current.capex or 0.0), 4)
    fcf_conversion = safe_divide(
        free_cash_flow, current.net_income, require_positive_denominator=True
    )

    # 5. YoY Growth Metrics
    revenue_yoy = _yoy_growth(current.revenue, previous.revenue if previous else None)
    net_income_yoy = _yoy_growth(current.net_income, previous.net_income if previous else None)
    gross_margin_yoy_bps: float | None = None
    if previous is not None and gross_margin is not None:
        prev_gp = previous.gross_profit
        if prev_gp is None and previous.revenue is not None and previous.cogs is not None:
            prev_gp = previous.revenue - previous.cogs
        prev_gm = safe_divide(prev_gp, previous.revenue, require_positive_denominator=True)
        if prev_gm is not None:
            gross_margin_yoy_bps = round((gross_margin - prev_gm) * 10_000, 1)

    ratios = ComputedVASRatios(
        current_ratio=current_ratio,
        quick_ratio=quick_ratio,
        cash_ratio=cash_ratio,
        gross_margin=gross_margin,
        operating_margin=operating_margin,
        net_profit_margin=net_profit_margin,
        roe=roe,
        roa=roa,
        debt_to_equity=debt_to_equity,
        interest_coverage=interest_coverage,
        net_debt_to_ebitda=net_debt_to_ebitda,
        free_cash_flow=free_cash_flow,
        fcf_conversion=fcf_conversion,
        revenue_yoy_growth=revenue_yoy,
        net_income_yoy_growth=net_income_yoy,
        gross_margin_yoy_bps=gross_margin_yoy_bps,
    )

    red_flags = _detect_vietnam_red_flags(
        current=current,
        previous=previous,
        ratios=ratios,
        cash_basis=cash_basis,
    )
    return ratios, red_flags


def _detect_vietnam_red_flags(
    *,
    current: NormalizedVASStatement,
    previous: NormalizedVASStatement | None,
    ratios: ComputedVASRatios,
    cash_basis: float | None,
) -> list[RedFlag]:
    """Evaluate 5 deterministic Vietnam-market financial warning rules."""
    flags: list[RedFlag] = []

    # Rule 1: LIQUIDITY_RISK (Current Ratio < 1.0 AND Cash+ST Investments < Short-Term Debt)
    if (
        ratios.current_ratio is not None
        and ratios.current_ratio < 1.0
        and current.short_term_debt is not None
        and cash_basis is not None
        and cash_basis < current.short_term_debt
    ):
        flags.append(
            RedFlag(
                code="LIQUIDITY_RISK",
                severity="HIGH",
                metric="current_ratio",
                value=ratios.current_ratio,
                threshold=1.0,
                message=(
                    f"Hệ số thanh toán hiện hành {ratios.current_ratio:.2f}x < 1.0x và "
                    f"tiền + ĐTTC ngắn hạn ({cash_basis:,.1f} tỷ) thấp hơn vay ngắn hạn "
                    f"({current.short_term_debt:,.1f} tỷ)."
                ),
            )
        )

    # Rule 2: FCF_DIVERGENCE vs CAPEX_DRIVEN_FCF_NEGATIVE
    if current.net_income is not None and current.net_income > EPSILON:
        if current.operating_cash_flow is not None and current.operating_cash_flow < 0:
            flags.append(
                RedFlag(
                    code="FCF_DIVERGENCE",
                    severity="HIGH",
                    metric="operating_cash_flow",
                    value=current.operating_cash_flow,
                    threshold=0.0,
                    message=(
                        f"Lợi nhuận sau thuế dương ({current.net_income:,.1f} tỷ) nhưng dòng tiền "
                        f"kinh doanh thực (OCF) âm ({current.operating_cash_flow:,.1f} tỷ) — "
                        "cảnh báo chất lượng lợi nhuận."
                    ),
                )
            )
        elif (
            ratios.free_cash_flow is not None
            and ratios.free_cash_flow < 0
            and current.operating_cash_flow is not None
            and current.operating_cash_flow > 0
        ):
            flags.append(
                RedFlag(
                    code="CAPEX_DRIVEN_FCF_NEGATIVE",
                    severity="MEDIUM",
                    metric="free_cash_flow",
                    value=ratios.free_cash_flow,
                    threshold=0.0,
                    message=(
                        f"OCF dương ({current.operating_cash_flow:,.1f} tỷ) nhưng FCF âm "
                        f"({ratios.free_cash_flow:,.1f} tỷ) do đầu tư CapEx lớn "
                        f"({current.capex or 0.0:,.1f} tỷ) — cần kiểm tra tiến độ dự án trong Thuyết minh."
                    ),
                )
            )
        elif ratios.fcf_conversion is not None and ratios.fcf_conversion < 0.5:
            flags.append(
                RedFlag(
                    code="FCF_DIVERGENCE",
                    severity="LOW",
                    metric="fcf_conversion",
                    value=ratios.fcf_conversion,
                    threshold=0.5,
                    message=(
                        f"Tỷ lệ chuyển đổi FCF/LNST ở mức {ratios.fcf_conversion:.2%} (< 50%) — "
                        "cần theo dõi dòng tiền thu thực tế và nhu cầu vốn lưu động."
                    ),
                )
            )

    # Rule 3: RECEIVABLES_SURGE (Receivables YoY - Revenue YoY >= 25% when receivables >= 5% assets)
    if (
        previous is not None
        and ratios.revenue_yoy_growth is not None
        and current.short_term_receivables is not None
        and previous.short_term_receivables is not None
        and current.total_assets is not None
        and current.total_assets > EPSILON
    ):
        rec_share = current.short_term_receivables / current.total_assets
        rec_yoy = _yoy_growth(current.short_term_receivables, previous.short_term_receivables)
        if (
            rec_share >= 0.05
            and rec_yoy is not None
            and (rec_yoy - ratios.revenue_yoy_growth) >= 0.25
        ):
            flags.append(
                RedFlag(
                    code="RECEIVABLES_SURGE",
                    severity="MEDIUM",
                    metric="short_term_receivables_yoy",
                    value=rec_yoy,
                    threshold=round(ratios.revenue_yoy_growth + 0.25, 4),
                    message=(
                        f"Phải thu ngắn hạn tăng {rec_yoy:.1%} YoY, vượt tốc độ tăng doanh thu "
                        f"({ratios.revenue_yoy_growth:.1%}) trên 25 điểm % — rủi ro chiếm dụng vốn/trích lập."
                    ),
                )
            )

    # Rule 4: INVENTORY_BLOAT (Inventory/Assets rises >= 5pp while Revenue YoY <= 2%)
    if (
        previous is not None
        and ratios.revenue_yoy_growth is not None
        and ratios.revenue_yoy_growth <= 0.02
        and current.inventory is not None
        and previous.inventory is not None
        and current.total_assets is not None
        and previous.total_assets is not None
        and current.total_assets > EPSILON
        and previous.total_assets > EPSILON
    ):
        inv_share_curr = current.inventory / current.total_assets
        inv_share_prev = previous.inventory / previous.total_assets
        if (inv_share_curr - inv_share_prev) >= 0.05:
            flags.append(
                RedFlag(
                    code="INVENTORY_BLOAT",
                    severity="MEDIUM",
                    metric="inventory_to_assets_delta",
                    value=round(inv_share_curr - inv_share_prev, 4),
                    threshold=0.05,
                    message=(
                        f"Tỷ trọng hàng tồn kho/Tổng tài sản tăng từ {inv_share_prev:.1%} lên "
                        f"{inv_share_curr:.1%} trong khi doanh thu đi ngang ({ratios.revenue_yoy_growth:.1%})."
                    ),
                )
            )

    # Rule 5: NEGATIVE_EQUITY & LEVERAGE_STRESS
    if current.total_equity is not None and current.total_equity <= EPSILON:
        flags.append(
            RedFlag(
                code="NEGATIVE_EQUITY",
                severity="HIGH",
                metric="total_equity",
                value=current.total_equity,
                threshold=0.0,
                message=f"Vốn chủ sở hữu âm hoặc bằng 0 ({current.total_equity:,.1f} tỷ) — rủi ro kiệt quệ tài chính.",
            )
        )

    leverage_reasons: list[str] = []
    if ratios.debt_to_equity is not None and ratios.debt_to_equity > 2.0:
        leverage_reasons.append(f"D/E = {ratios.debt_to_equity:.2f}x (> 2.0x)")
    if (
        current.interest_expense is not None
        and current.interest_expense > EPSILON
        and ratios.interest_coverage is not None
        and ratios.interest_coverage < 2.0
    ):
        leverage_reasons.append(f"Interest Coverage = {ratios.interest_coverage:.2f}x (< 2.0x)")

    if leverage_reasons:
        flags.append(
            RedFlag(
                code="LEVERAGE_STRESS",
                severity="HIGH",
                metric="debt_to_equity_or_interest_coverage",
                value=ratios.debt_to_equity,
                threshold=2.0,
                message="Áp lực đòn bẩy tài chính cao: " + "; ".join(leverage_reasons) + ".",
            )
        )

    return flags
