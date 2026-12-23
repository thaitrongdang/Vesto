"""VAS accounting line-item mapper normalizing Vietcap IQ and Vietnamese/English schemas."""

from __future__ import annotations

import math
from typing import Any

from src.data_sync.schemas import RawVASPeriodData
from src.quant_fa.schemas import NormalizedVASStatement

BILLION = 1_000_000_000.0
RAW_VND_DETECTION_THRESHOLD = 10_000_000.0

# Ordered alias tables: official Vietcap IQ codes first, then Vietnamese & English labels.
IS_ALIASES: dict[str, tuple[str, ...]] = {
    "revenue": ("isa3", "Doanh thu thuần", "Net sales", "revenue", "Revenue"),
    "cogs": ("isa4", "Giá vốn hàng bán", "Cost of sales", "cogs", "COGS"),
    "gross_profit": ("isa5", "Lợi nhuận gộp", "Gross Profit", "gross_profit"),
    "interest_expense": ("isa8", "Chi phí lãi vay", "Interest expenses", "interest_expense"),
    "operating_profit": (
        "isa11",
        "Lợi nhuận thuần từ hoạt động kinh doanh",
        "Operating profit/(loss)",
        "operating_profit",
    ),
    "profit_before_tax": (
        "isa16",
        "Lợi nhuận trước thuế",
        "Tổng lợi nhuận kế toán trước thuế",
        "Net accounting profit/(loss) before tax",
        "profit_before_tax",
    ),
    "net_income": (
        "isa20",
        "Lợi nhuận sau thuế",
        "Lợi nhuận sau thuế thu nhập doanh nghiệp",
        "Net profit/(loss) after tax",
        "net_income",
    ),
    "parent_net_income": (
        "isa22",
        "Lợi nhuận sau thuế của cổ đông công ty mẹ",
        "Attributable to parent company",
        "parent_net_income",
    ),
}

BS_ALIASES: dict[str, tuple[str, ...]] = {
    "current_assets": ("bsa1", "Tài sản ngắn hạn", "CURRENT ASSETS", "current_assets"),
    "cash_and_equivalents": (
        "bsa2",
        "Tiền và tương đương tiền",
        "Cash and cash equivalents",
        "cash_and_equivalents",
    ),
    "short_term_investments": (
        "bsa5",
        "Đầu tư tài chính ngắn hạn",
        "Short-term investments",
        "short_term_investments",
    ),
    "short_term_receivables": (
        "bsa8",
        "Các khoản phải thu ngắn hạn",
        "Accounts receivable",
        "short_term_receivables",
    ),
    "inventory": ("bsa15", "Hàng tồn kho", "Inventories, Net", "inventory"),
    "total_assets": ("bsa53", "Tổng tài sản", "Tổng cộng tài sản", "Total Assets", "total_assets"),
    "current_liabilities": (
        "bsa55",
        "Nợ ngắn hạn",
        "Current liabilities",
        "current_liabilities",
    ),
    "short_term_debt": (
        "bsa56",
        "Vay ngắn hạn",
        "Vay và nợ thuê tài chính ngắn hạn",
        "Short-term borrowings",
        "short_term_debt",
    ),
    "long_term_debt": (
        "bsa71",
        "Vay dài hạn",
        "Vay và nợ thuê tài chính dài hạn",
        "Long-term borrowings",
        "long_term_debt",
    ),
    "total_equity": ("bsa78", "Vốn chủ sở hữu", "Owner's Equity", "total_equity"),
}

CF_ALIASES: dict[str, tuple[str, ...]] = {
    "depreciation_and_amortization": (
        "cfa2",
        "Khấu hao TSCĐ",
        "Depreciation and amortization",
        "depreciation_and_amortization",
    ),
    "operating_cash_flow": (
        "cfa18",
        "Lưu chuyển tiền thuần từ hoạt động kinh doanh",
        "Lưu chuyển tiền tệ ròng từ các hoạt động SXKD",
        "Net cash inflows/(outflows) from operating activities",
        "operating_cash_flow",
    ),
    "capex": (
        "cfa19",
        "Mua sắm TSCĐ",
        "Tiền chi để mua sắm, xây dựng TSCĐ và các tài sản dài hạn khác",
        "Purchases of fixed assets and other long term assets",
        "capex",
    ),
}


def _extract_numeric(source: dict[str, Any], aliases: tuple[str, ...]) -> float | None:
    """Return the first finite numeric value matching any alias key (case-insensitive fallback)."""
    lowered_map = {str(k).strip().lower(): v for k, v in source.items()}
    for alias in aliases:
        raw = source.get(alias)
        if raw is None:
            raw = lowered_map.get(alias.strip().lower())
        if raw is None or isinstance(raw, bool):
            continue
        try:
            num = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(num):
            return num
    return None


def _detect_scale_divisor(extracted: dict[str, float | None]) -> float:
    """Detect whether raw values are denominated in VND (divide by 1e9) or already Billion VND."""
    anchors = [
        extracted.get("revenue"),
        extracted.get("total_assets"),
        extracted.get("total_equity"),
        extracted.get("current_assets"),
    ]
    max_abs = max((abs(v) for v in anchors if v is not None), default=0.0)
    return BILLION if max_abs >= RAW_VND_DETECTION_THRESHOLD else 1.0


def _scale(value: float | None, divisor: float) -> float | None:
    if value is None:
        return None
    return round(value / divisor, 4)


def map_raw_vas_statement(raw: RawVASPeriodData) -> NormalizedVASStatement:
    """Normalize raw VAS statements into Billion VND with consistent positive expense signs."""
    extracted: dict[str, float | None] = {}
    for field, aliases in IS_ALIASES.items():
        extracted[field] = _extract_numeric(raw.income_statement, aliases)
    for field, aliases in BS_ALIASES.items():
        extracted[field] = _extract_numeric(raw.balance_sheet, aliases)
    for field, aliases in CF_ALIASES.items():
        extracted[field] = _extract_numeric(raw.cash_flow, aliases)

    divisor = _detect_scale_divisor(extracted)
    scaled = {k: _scale(v, divisor) for k, v in extracted.items()}

    # Normalize expense/outflow sign conventions to positive magnitudes
    cogs = abs(scaled["cogs"]) if scaled["cogs"] is not None else None
    interest_expense = (
        abs(scaled["interest_expense"]) if scaled["interest_expense"] is not None else None
    )
    capex = abs(scaled["capex"]) if scaled["capex"] is not None else None
    depreciation = (
        abs(scaled["depreciation_and_amortization"])
        if scaled["depreciation_and_amortization"] is not None
        else None
    )

    revenue = scaled["revenue"]
    gross_profit = scaled["gross_profit"]
    if gross_profit is None and revenue is not None and cogs is not None:
        gross_profit = round(revenue - cogs, 4)

    pbt = scaled["profit_before_tax"]
    op_profit = scaled["operating_profit"]
    ebit: float | None = None
    if pbt is not None:
        ebit = round(pbt + (interest_expense or 0.0), 4)
    elif op_profit is not None:
        ebit = round(op_profit + (interest_expense or 0.0), 4)

    ebitda = (
        round(ebit + depreciation, 4) if (ebit is not None and depreciation is not None) else None
    )

    cash = scaled["cash_and_equivalents"]
    st_inv = scaled["short_term_investments"]
    cash_and_st: float | None = None
    if cash is not None or st_inv is not None:
        cash_and_st = round((cash or 0.0) + (st_inv or 0.0), 4)

    st_debt = scaled["short_term_debt"]
    lt_debt = scaled["long_term_debt"]
    total_debt: float | None = None
    if st_debt is not None or lt_debt is not None:
        total_debt = round((st_debt or 0.0) + (lt_debt or 0.0), 4)

    return NormalizedVASStatement(
        ticker=raw.ticker.strip().upper(),
        fiscal_year=raw.fiscal_year,
        fiscal_period=raw.fiscal_period,
        source=raw.source,
        revenue=revenue,
        cogs=cogs,
        gross_profit=gross_profit,
        operating_profit=op_profit,
        interest_expense=interest_expense,
        profit_before_tax=pbt,
        ebit=ebit,
        ebitda=ebitda,
        net_income=scaled["net_income"],
        parent_net_income=scaled["parent_net_income"],
        current_assets=scaled["current_assets"],
        cash_and_equivalents=cash,
        short_term_investments=st_inv,
        cash_and_short_term_investments=cash_and_st,
        short_term_receivables=scaled["short_term_receivables"],
        inventory=scaled["inventory"],
        total_assets=scaled["total_assets"],
        current_liabilities=scaled["current_liabilities"],
        short_term_debt=st_debt,
        long_term_debt=lt_debt,
        total_debt=total_debt,
        total_equity=scaled["total_equity"],
        depreciation_and_amortization=depreciation,
        operating_cash_flow=scaled["operating_cash_flow"],
        capex=capex,
    )
