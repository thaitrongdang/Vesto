"""Deterministic Quantitative ICB Peer Comparator built on `financial_snapshots` (zero LLM math)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median

from sqlalchemy import select

from src.core.database import DatabaseManager
from src.core.models import Company, FinancialSnapshot
from src.data_sync.market_adapter import is_financial_sector_name
from src.forensic.schemas import (
    MetricCategory,
    MetricUnit,
    PeerCompanySnapshot,
    PeerCompanySummary,
    PeerComparisonReport,
    PeerMetricRow,
)

MIN_PEERS = 2
MAX_PEERS = 5


class PeerComparisonError(ValueError):
    """Raised when peer comparison inputs are structurally invalid or missing required DB data."""


@dataclass(frozen=True, slots=True)
class PeerMetricSpec:
    metric: str
    label_vi: str
    category: MetricCategory
    unit: MetricUnit
    higher_is_better: bool


PEER_METRIC_SPECS: tuple[PeerMetricSpec, ...] = (
    PeerMetricSpec("gross_margin", "Biên lợi nhuận gộp", "profitability", "percent", True),
    PeerMetricSpec("operating_margin", "Biên EBIT", "profitability", "percent", True),
    PeerMetricSpec("net_profit_margin", "Biên lợi nhuận ròng", "profitability", "percent", True),
    PeerMetricSpec("roe", "ROE", "profitability", "percent", True),
    PeerMetricSpec("roa", "ROA", "profitability", "percent", True),
    PeerMetricSpec("current_ratio", "Thanh toán hiện hành", "liquidity", "times", True),
    PeerMetricSpec("quick_ratio", "Thanh toán nhanh", "liquidity", "times", True),
    PeerMetricSpec("cash_ratio", "Thanh toán tiền mặt", "liquidity", "times", True),
    PeerMetricSpec("debt_to_equity", "Nợ vay / VCSH (D/E)", "leverage", "times", False),
    PeerMetricSpec("interest_coverage", "Khả năng trả lãi (EBIT/Lãi)", "leverage", "times", True),
    PeerMetricSpec("net_debt_to_ebitda", "Nợ ròng / EBITDA", "leverage", "times", False),
    PeerMetricSpec("free_cash_flow", "Dòng tiền tự do (FCF)", "cash_flow", "billion_vnd", True),
    PeerMetricSpec("fcf_conversion", "Tỷ lệ chuyển hóa FCF/LNST", "cash_flow", "percent", True),
    PeerMetricSpec("revenue_yoy_growth", "Tăng trưởng Doanh thu YoY", "growth", "percent", True),
    PeerMetricSpec("net_income_yoy_growth", "Tăng trưởng LNST YoY", "growth", "percent", True),
)


def _extract_finite_float(raw: object) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return round(val, 4) if math.isfinite(val) else None
    return None


def _summarize_peer(record: PeerCompanySnapshot) -> PeerCompanySummary:
    codes: list[str] = []
    high_count = 0
    for flag in record.red_flags:
        code = str(flag.get("code", "")).strip()
        if code:
            codes.append(code)
        if str(flag.get("severity", "")).upper() == "HIGH":
            high_count += 1
    is_fin = record.is_financial_sector or is_financial_sector_name(record.icb_sector)
    return PeerCompanySummary(
        ticker=record.ticker.strip().upper(),
        company_name=record.company_name,
        icb_sector=record.icb_sector,
        is_financial_sector=is_fin,
        red_flags_count=len(record.red_flags),
        high_severity_flags_count=high_count,
        red_flag_codes=codes,
    )


def _format_metric_value(val: float, unit: MetricUnit) -> str:
    if unit == "percent":
        return f"{val * 100:.2f}%"
    if unit == "times":
        return f"{val:.2f}x"
    if unit == "billion_vnd":
        return f"{val:,.1f} tỷ VND"
    return f"{val:.2f}"


def _build_highlights(
    primary_ticker: str,
    rows: list[PeerMetricRow],
    peers: list[PeerCompanySummary],
) -> list[str]:
    """Generate 100% deterministic Vietnamese quantitative takeaways (zero LLM math)."""
    by_metric = {row.metric: row for row in rows}
    highlights: list[str] = []

    for metric_key in (
        "roe",
        "gross_margin",
        "debt_to_equity",
        "fcf_conversion",
        "revenue_yoy_growth",
    ):
        row = by_metric.get(metric_key)
        if row is None or row.peer_median is None:
            continue
        primary_val = row.values.get(primary_ticker)
        if primary_val is None or row.primary_delta_vs_median is None:
            continue

        is_favorable = (
            row.primary_delta_vs_median >= 0
            if row.higher_is_better
            else row.primary_delta_vs_median <= 0
        )
        stance = "vượt trội hơn" if is_favorable else "kém hơn"
        direction = "cao hơn" if row.primary_delta_vs_median >= 0 else "thấp hơn"
        highlights.append(
            f"{primary_ticker} đạt {row.label_vi} {_format_metric_value(primary_val, row.unit)} "
            f"({direction} trung vị nhóm {_format_metric_value(row.peer_median, row.unit)} — "
            f"{stance} mặt bằng peer; dẫn đầu: {row.leader_ticker})."
        )

    flagged_peers = [p for p in peers if p.red_flags_count > 0]
    if flagged_peers:
        details = ", ".join(
            f"{p.ticker} ({p.red_flags_count} cờ: {', '.join(p.red_flag_codes)})"
            for p in flagged_peers
        )
        highlights.append(f"Cảnh báo cờ đỏ VAS trong nhóm so sánh: {details}.")
    else:
        highlights.append(
            "Không ghi nhận cờ đỏ VAS nghiêm trọng trong kỳ báo cáo của nhóm so sánh."
        )

    return highlights


def build_peer_comparison_matrix(records: list[PeerCompanySnapshot]) -> PeerComparisonReport:
    """Build a deterministic VAS ratio comparison matrix with strict Bank vs Non-Financial guards."""
    # Deduplicate by uppercase ticker while preserving caller order (first ticker = primary)
    deduped: list[PeerCompanySnapshot] = []
    seen: set[str] = set()
    for rec in records:
        tk = rec.ticker.strip().upper()
        if tk and tk not in seen:
            seen.add(tk)
            deduped.append(rec.model_copy(update={"ticker": tk}))

    if len(deduped) < MIN_PEERS or len(deduped) > MAX_PEERS:
        raise PeerComparisonError(
            f"Peer comparison requires between {MIN_PEERS} and {MAX_PEERS} distinct tickers "
            f"(got {len(deduped)})."
        )

    primary = deduped[0]
    peer_summaries = [_summarize_peer(rec) for rec in deduped]
    financial_peers = [p.ticker for p in peer_summaries if p.is_financial_sector]
    non_financial_peers = [p.ticker for p in peer_summaries if not p.is_financial_sector]

    # Guard 1: Never mix Banks/Financials with Non-Financial VAS statements
    if financial_peers and non_financial_peers:
        return PeerComparisonReport(
            primary_ticker=primary.ticker,
            fiscal_year=primary.fiscal_year,
            fiscal_period=primary.fiscal_period,
            is_valid_comparison=False,
            same_icb_sector=False,
            blocked_reason=(
                f"Không thể so sánh chéo nhóm Ngân hàng/Tài chính ({', '.join(financial_peers)}) "
                f"với doanh nghiệp Phi tài chính ({', '.join(non_financial_peers)}) vì khác cấu trúc "
                "chuẩn mực BCTC VAS (Current Ratio, D/E và Biên LNG không áp dụng cho Ngân hàng)."
            ),
            warnings=["BLOCKED_MIXED_FINANCIAL_NON_FINANCIAL"],
            peers=peer_summaries,
            metrics=[],
            quantitative_highlights=[],
        )

    # Guard 2: Bank-to-Bank comparison deferred to V2 BankVASStrategy (NIM/CASA/CIR/NPL)
    if financial_peers and not non_financial_peers:
        return PeerComparisonReport(
            primary_ticker=primary.ticker,
            fiscal_year=primary.fiscal_year,
            fiscal_period=primary.fiscal_period,
            is_valid_comparison=False,
            same_icb_sector=len({p.icb_sector.strip().lower() for p in peer_summaries}) == 1,
            blocked_reason=(
                f"Nhóm mã {', '.join(financial_peers)} thuộc lĩnh vực Ngân hàng / Tài chính — "
                "bộ so sánh chuyên biệt (NIM, CASA, CIR, NPL, LLR) được quy hoạch cho V2 BankVASStrategy."
            ),
            warnings=["UNSUPPORTED_FINANCIAL_SECTOR"],
            peers=peer_summaries,
            metrics=[],
            quantitative_highlights=[],
        )

    sectors_normalized = {
        p.icb_sector.strip().lower() for p in peer_summaries if p.icb_sector.strip()
    }
    same_icb_sector = len(sectors_normalized) <= 1
    warnings: list[str] = []
    if not same_icb_sector:
        warnings.append("CROSS_ICB_SECTOR_WARNING")

    rows: list[PeerMetricRow] = []
    for spec in PEER_METRIC_SPECS:
        values: dict[str, float | None] = {
            rec.ticker: _extract_finite_float(rec.computed_ratios.get(spec.metric))
            for rec in deduped
        }
        valid_pairs = [(tk, val) for tk, val in values.items() if val is not None]
        if not valid_pairs:
            continue

        numeric_vals = [val for _, val in valid_pairs]
        med_val = round(float(median(numeric_vals)), 4)

        sorted_pairs = sorted(valid_pairs, key=lambda pair: pair[1], reverse=spec.higher_is_better)
        leader_ticker, leader_val = sorted_pairs[0]
        laggard_ticker, laggard_val = sorted_pairs[-1]
        spread = round(abs(leader_val - laggard_val), 4)

        primary_val = values.get(primary.ticker)
        primary_delta = round(primary_val - med_val, 4) if primary_val is not None else None

        rows.append(
            PeerMetricRow(
                metric=spec.metric,
                label_vi=spec.label_vi,
                category=spec.category,
                unit=spec.unit,
                higher_is_better=spec.higher_is_better,
                values=values,
                peer_median=med_val,
                leader_ticker=leader_ticker,
                laggard_ticker=laggard_ticker,
                spread=spread,
                primary_delta_vs_median=primary_delta,
            )
        )

    highlights = _build_highlights(primary.ticker, rows, peer_summaries)
    return PeerComparisonReport(
        primary_ticker=primary.ticker,
        fiscal_year=primary.fiscal_year,
        fiscal_period=primary.fiscal_period,
        is_valid_comparison=True,
        same_icb_sector=same_icb_sector,
        blocked_reason=None,
        warnings=warnings,
        peers=peer_summaries,
        metrics=rows,
        quantitative_highlights=highlights,
    )


async def compare_peers_from_db(
    *,
    db: DatabaseManager,
    tickers: list[str],
    fiscal_year: int,
    fiscal_period: str = "FY",
) -> PeerComparisonReport:
    """Load persisted `companies` + `financial_snapshots` rows and build the peer matrix."""
    clean_tickers: list[str] = []
    seen: set[str] = set()
    for raw in tickers:
        tk = raw.strip().upper()
        if tk and tk not in seen:
            seen.add(tk)
            clean_tickers.append(tk)

    if len(clean_tickers) < MIN_PEERS or len(clean_tickers) > MAX_PEERS:
        raise PeerComparisonError(
            f"Peer comparison requires between {MIN_PEERS} and {MAX_PEERS} distinct tickers "
            f"(got {len(clean_tickers)})."
        )

    async with db.session() as session:
        company_rows = (
            (await session.execute(select(Company).where(Company.ticker.in_(clean_tickers))))
            .scalars()
            .all()
        )
        snapshot_rows = (
            (
                await session.execute(
                    select(FinancialSnapshot).where(
                        FinancialSnapshot.ticker.in_(clean_tickers),
                        FinancialSnapshot.fiscal_year == fiscal_year,
                        FinancialSnapshot.fiscal_period == fiscal_period,
                    )
                )
            )
            .scalars()
            .all()
        )

    company_by_ticker = {c.ticker.upper(): c for c in company_rows}
    snapshot_by_ticker = {s.ticker.upper(): s for s in snapshot_rows}

    missing_companies = [tk for tk in clean_tickers if tk not in company_by_ticker]
    if missing_companies:
        raise PeerComparisonError(
            f"Unknown tickers not found in companies table: {', '.join(missing_companies)}"
        )

    records: list[PeerCompanySnapshot] = []
    missing_snapshots: list[str] = []
    for tk in clean_tickers:
        comp = company_by_ticker[tk]
        snap = snapshot_by_ticker.get(tk)
        is_fin = comp.is_financial_sector or is_financial_sector_name(comp.icb_sector)
        if snap is None and not is_fin:
            missing_snapshots.append(tk)
            continue
        records.append(
            PeerCompanySnapshot(
                ticker=tk,
                company_name=comp.name,
                icb_sector=comp.icb_sector,
                is_financial_sector=is_fin,
                fiscal_year=fiscal_year,
                fiscal_period=fiscal_period,
                computed_ratios=(dict(snap.computed_ratios) if snap else {}),
                red_flags=(list(snap.red_flags) if snap else []),
            )
        )

    if missing_snapshots:
        raise PeerComparisonError(
            f"Missing {fiscal_period} {fiscal_year} financial snapshots for: "
            f"{', '.join(missing_snapshots)}"
        )

    return build_peer_comparison_matrix(records)
