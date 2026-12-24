"""Stage 1 Deterministic Python Verifier (<20ms, $0) auditing FA Math, TA Invariants & Citations."""

from __future__ import annotations

import math
import re
from typing import Any

from src.agents.prompts.context import CITE_TAG_REGEX
from src.agents.state import AgentState, CriticIssue

FA_RELATIVE_TOLERANCE = 0.0001  # <= 0.01% relative error tolerance
FA_ZERO_ABS_TOLERANCE = 1e-4
TA_PRICE_RELATIVE_TOLERANCE = 0.005  # <= 0.5% tolerance for display rounding
TA_RR_TOLERANCE = 0.05

CANONICAL_FA_UNITS: dict[str, str] = {
    # Ratios (ComputedVASRatios)
    "current_ratio": "times",
    "quick_ratio": "times",
    "cash_ratio": "times",
    "gross_margin": "ratio",
    "operating_margin": "ratio",
    "net_profit_margin": "ratio",
    "roe": "ratio",
    "roa": "ratio",
    "debt_to_equity": "times",
    "interest_coverage": "times",
    "net_debt_to_ebitda": "times",
    "free_cash_flow": "billion_vnd",
    "fcf_conversion": "ratio",
    "revenue_yoy_growth": "ratio",
    "net_income_yoy_growth": "ratio",
    "gross_margin_yoy_bps": "bps",
    # Normalized VAS Statement lines (all in Billion VND)
    "revenue": "billion_vnd",
    "cogs": "billion_vnd",
    "gross_profit": "billion_vnd",
    "operating_profit": "billion_vnd",
    "interest_expense": "billion_vnd",
    "profit_before_tax": "billion_vnd",
    "ebit": "billion_vnd",
    "ebitda": "billion_vnd",
    "net_income": "billion_vnd",
    "parent_net_income": "billion_vnd",
    "current_assets": "billion_vnd",
    "cash_and_equivalents": "billion_vnd",
    "short_term_investments": "billion_vnd",
    "cash_and_short_term_investments": "billion_vnd",
    "short_term_receivables": "billion_vnd",
    "inventory": "billion_vnd",
    "total_assets": "billion_vnd",
    "current_liabilities": "billion_vnd",
    "short_term_debt": "billion_vnd",
    "long_term_debt": "billion_vnd",
    "total_debt": "billion_vnd",
    "total_equity": "billion_vnd",
    "depreciation_and_amortization": "billion_vnd",
    "operating_cash_flow": "billion_vnd",
    "capex": "billion_vnd",
}

# Scale factors to convert ratio-family units to canonical decimal ratio (1.0 == 100% == 10,000 bps)
_DIMENSIONLESS_TO_RATIO: dict[str, float] = {
    "ratio": 1.0,
    "times": 1.0,
    "percent": 1e-2,
    "bps": 1e-4,
}

# Scale factors to convert VND currency units to Billion VND
_CURRENCY_TO_BILLION_VND: dict[str, float] = {
    "billion_vnd": 1.0,
    "million_vnd": 1e-3,
}


def normalize_vn_unit(value: float, from_unit: str, target_unit: str) -> float:
    """Convert Vietnamese financial claim units deterministically with full transitivity."""
    src = from_unit.strip().lower()
    dst = target_unit.strip().lower()
    if src == dst:
        return float(value)

    if src in _DIMENSIONLESS_TO_RATIO and dst in _DIMENSIONLESS_TO_RATIO:
        as_ratio = float(value) * _DIMENSIONLESS_TO_RATIO[src]
        return as_ratio / _DIMENSIONLESS_TO_RATIO[dst]

    if src in _CURRENCY_TO_BILLION_VND and dst in _CURRENCY_TO_BILLION_VND:
        as_billion = float(value) * _CURRENCY_TO_BILLION_VND[src]
        return as_billion / _CURRENCY_TO_BILLION_VND[dst]

    raise ValueError(f"Unsupported unit conversion from '{from_unit}' to '{target_unit}'")


_PROSE_PCT_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)\s*%")


def _matches_decimal_labeled_as_percent(
    raw_claimed: float,
    unit: str,
    target_unit: str,
    truth_val: float,
    claim_text: str,
) -> bool:
    """Allow LLM JSON decimal-in-percent notation ONLY when prose confirms true % magnitude.

    Example: prose states "ROE: 28.27%" while structured JSON records `0.2827, unit="percent"`.
    Rejects real 100x prose hallucinations like "ROE: 0.28%" or wrong decimal values.
    """
    if unit.strip().lower() != "percent" or target_unit != "ratio":
        return False
    if not math.isclose(
        raw_claimed,
        truth_val,
        rel_tol=FA_RELATIVE_TOLERANCE,
        abs_tol=FA_ZERO_ABS_TOLERANCE,
    ):
        return False

    prose_pcts = [float(m) for m in _PROSE_PCT_RE.findall(claim_text)]
    if not prose_pcts:
        return True
    expected_pct = truth_val * 100.0
    return any(math.isclose(p, expected_pct, rel_tol=0.002, abs_tol=0.02) for p in prose_pcts)


def _extract_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) else None
    return None


def _format_display_truth(truth_val: float, target_unit: str) -> str:
    """Format exact non-lossy ground truth for Synthesizer correction instructions."""
    if target_unit == "ratio":
        pct = f"{truth_val * 100:.6f}".rstrip("0").rstrip(".")
        return f"{pct}% ({truth_val})"
    if target_unit == "bps":
        return f"{truth_val} bps"
    return f"{truth_val} ({target_unit})"


def _collect_fa_ground_truth(fa_metrics: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Extract authoritative FA truth map and report whether FA analysis is available/supported.

    Never falls back to outer metadata dict when `ratios` is absent/None, errored, or unsupported
    (e.g. BankVASStrategy returning `is_supported=False, ratios=None`).
    """
    if not isinstance(fa_metrics, dict) or not fa_metrics:
        return {}, False
    if fa_metrics.get("error") or fa_metrics.get("error_code"):
        return {}, False
    if fa_metrics.get("is_supported") is False:
        return {}, False

    truth_map: dict[str, Any] = {}
    has_structured_envelope = "ratios" in fa_metrics or "statement" in fa_metrics
    if has_structured_envelope:
        raw_ratios = fa_metrics.get("ratios")
        if isinstance(raw_ratios, dict):
            truth_map.update({str(k).strip().lower(): v for k, v in raw_ratios.items()})
        raw_stmt = fa_metrics.get("statement")
        if isinstance(raw_stmt, dict):
            for k, v in raw_stmt.items():
                key = str(k).strip().lower()
                if key in CANONICAL_FA_UNITS and key not in truth_map:
                    truth_map[key] = v
    else:
        for k, v in fa_metrics.items():
            key = str(k).strip().lower()
            if key in CANONICAL_FA_UNITS:
                truth_map[key] = v

    return truth_map, bool(truth_map)


def _verify_fa_claims(state: AgentState) -> list[CriticIssue]:
    issues: list[CriticIssue] = []
    claimed_list = state.get("claimed_fa_metrics") or []
    fa_metrics = state.get("fa_metrics") or {}
    truth_map, fa_available = _collect_fa_ground_truth(fa_metrics)

    # Guard against omission bypass in FULL_REPORT when real numeric VAS ratios exist
    has_numeric_truth = any(_extract_finite_float(v) is not None for v in truth_map.values())
    if (
        state.get("mode") == "FULL_REPORT"
        and fa_available
        and has_numeric_truth
        and not claimed_list
    ):
        issues.append(
            CriticIssue(
                domain="FA_MATH",
                claim_text="claimed_fa_metrics rỗng trong chế độ FULL_REPORT",
                expected_truth="Phải liệt kê các tỷ số VAS định lượng đã trích trong báo cáo",
                correction_instruction=(
                    "Bổ sung đầy đủ các chỉ số tài chính VAS đã nêu trong báo cáo vào `claimed_fa_metrics` "
                    "khớp chính xác `fa_metrics.ratios` để Stage 1 kiểm toán."
                ),
            )
        )
        return issues

    if not claimed_list:
        return issues

    for claim in claimed_list:
        metric = str(claim.get("metric", "")).strip().lower()
        if not metric:
            continue
        raw_claimed = _extract_finite_float(claim.get("claimed_value"))
        unit = str(claim.get("unit", "ratio")).strip()
        claim_text = str(
            claim.get("claim_text") or f"{metric}={claim.get('claimed_value')} ({unit})"
        )

        if raw_claimed is None:
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=f"{metric} phải là số hữu hạn hợp lệ",
                    correction_instruction=f"Sửa giá trị không hợp lệ của chỉ số `{metric}`.",
                )
            )
            continue

        if not fa_available:
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth="Không có dữ liệu tỷ số VAS hợp lệ (mã Ngân hàng chưa hỗ trợ hoặc lỗi nguồn dữ liệu)",
                    correction_instruction=(
                        f"Xóa con số tự suy diễn cho `{metric}` và nêu rõ dữ liệu chuẩn VAS chưa khả dụng/không áp dụng."
                    ),
                )
            )
            continue

        if metric not in truth_map:
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=(
                        f"Chỉ số `{metric}` không tồn tại trong ground truth `fa_metrics` "
                        f"(các khóa hợp lệ: {sorted(truth_map.keys())})"
                    ),
                    correction_instruction=(
                        f"Dùng đúng tên khóa chuẩn trong `fa_metrics.ratios` hoặc xóa chỉ số `{metric}` chưa được xác minh."
                    ),
                )
            )
            continue

        truth_val = _extract_finite_float(truth_map.get(metric))
        if truth_val is None:
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=f"{metric} = None (không xác định trong BCTC chuẩn VAS)",
                    correction_instruction=(
                        f"Xóa con số tự bịa cho `{metric}` và ghi rõ chỉ số không áp dụng/không xác định."
                    ),
                )
            )
            continue

        target_unit = CANONICAL_FA_UNITS.get(metric, "ratio")
        try:
            normalized = normalize_vn_unit(raw_claimed, unit, target_unit)
        except ValueError:
            display_truth = _format_display_truth(truth_val, target_unit)
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=f"{metric} = {display_truth}",
                    correction_instruction=(
                        f"Chuẩn hóa đơn vị của `{metric}` khớp giá trị xác định {display_truth}."
                    ),
                )
            )
            continue

        if not math.isclose(
            normalized,
            truth_val,
            rel_tol=FA_RELATIVE_TOLERANCE,
            abs_tol=FA_ZERO_ABS_TOLERANCE,
        ) and not _matches_decimal_labeled_as_percent(
            raw_claimed, unit, target_unit, truth_val, claim_text
        ):
            display_truth = _format_display_truth(truth_val, target_unit)
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=f"{metric} = {display_truth}",
                    correction_instruction=(
                        f"Sửa chính xác chỉ số `{metric}` từ `{raw_claimed} {unit}` "
                        f"thành đúng ground truth `{display_truth}`."
                    ),
                )
            )

    return issues


def _verify_ta_setup(state: AgentState) -> list[CriticIssue]:
    issues: list[CriticIssue] = []
    claimed = state.get("claimed_ta_setup")
    ta_analysis = state.get("ta_analysis") or {}
    truth_setup = (
        ta_analysis.get("trade_setup")
        if isinstance(ta_analysis, dict) and not ta_analysis.get("error_code")
        else None
    )
    has_truth_setup = isinstance(truth_setup, dict) and bool(truth_setup)

    if state.get("mode") == "FULL_REPORT" and has_truth_setup and claimed is None:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text="claimed_ta_setup bị bỏ trống trong chế độ FULL_REPORT",
                expected_truth="Phải cung cấp đầy đủ các mốc giá từ ta_analysis.trade_setup",
                correction_instruction=(
                    "Điền đầy đủ `claimed_ta_setup` (entry_low, entry_high, stop_loss, target_1, "
                    "target_2, risk_reward_ratio, confluence_rating) khớp `ta_analysis.trade_setup`."
                ),
            )
        )
        return issues

    if not claimed or not isinstance(claimed, dict):
        return issues

    # Reject any explicitly non-finite or non-numeric TA values (e.g. NaN / Inf)
    price_fields = ("stop_loss", "entry_low", "entry_high", "target_1", "target_2")
    parsed_levels: dict[str, float | None] = {}
    for fname in (*price_fields, "risk_reward_ratio"):
        raw_val = claimed.get(fname)
        if raw_val is None:
            parsed_levels[fname] = None
            continue
        finite_val = _extract_finite_float(raw_val)
        if finite_val is None:
            issues.append(
                CriticIssue(
                    domain="TA_MATH",
                    claim_text=f"{fname}={raw_val}",
                    expected_truth=f"{fname} phải là số hữu hạn dương hợp lệ",
                    correction_instruction=f"Sửa giá trị không hợp lệ `{fname}` khớp `ta_analysis.trade_setup`.",
                )
            )
            parsed_levels[fname] = None
        else:
            parsed_levels[fname] = finite_val

    stop_loss = parsed_levels["stop_loss"]
    entry_low = parsed_levels["entry_low"]
    entry_high = parsed_levels["entry_high"]
    target_1 = parsed_levels["target_1"]
    claimed_rr = parsed_levels["risk_reward_ratio"]
    claimed_rating = claimed.get("confluence_rating")

    # Reject fabricated TA levels if ground-truth trade_setup does not exist
    if not has_truth_setup and any(
        parsed_levels[f] is not None for f in (*price_fields, "risk_reward_ratio")
    ):
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text="Đưa ra mốc giá Entry/SL/Target khi không có dữ liệu ta_analysis.trade_setup",
                expected_truth="ta_analysis.trade_setup không khả dụng",
                correction_instruction=(
                    "Xóa các mốc giá kỹ thuật tự suy diễn và đặt `claimed_ta_setup = None`."
                ),
            )
        )
        return issues

    # 1. Positivity check on ALL present price levels
    for fname in price_fields:
        val = parsed_levels[fname]
        if val is not None and val <= 0:
            issues.append(
                CriticIssue(
                    domain="TA_MATH",
                    claim_text=f"{fname}={val}",
                    expected_truth=f"{fname} > 0",
                    correction_instruction=f"Mốc giá `{fname}` phải dương và khớp `ta_analysis.trade_setup`.",
                )
            )

    # 2. Pairwise transitive risk-management ordering across ALL present levels:
    #    stop_loss < entry_low <= entry_high < target_1 < target_2
    ordered_constraints: tuple[tuple[str, str, bool], ...] = (
        ("stop_loss", "entry_low", True),
        ("stop_loss", "entry_high", True),
        ("stop_loss", "target_1", True),
        ("stop_loss", "target_2", True),
        ("entry_low", "entry_high", False),  # <= allowed
        ("entry_low", "target_1", True),
        ("entry_low", "target_2", True),
        ("entry_high", "target_1", True),
        ("entry_high", "target_2", True),
        ("target_1", "target_2", True),
    )
    order_violated = False
    for left_name, right_name, strict in ordered_constraints:
        left_val = parsed_levels[left_name]
        right_val = parsed_levels[right_name]
        if left_val is None or right_val is None:
            continue
        bad = (left_val >= right_val) if strict else (left_val > right_val)
        if bad:
            order_violated = True
            op_txt = "<" if strict else "<="
            issues.append(
                CriticIssue(
                    domain="TA_MATH",
                    claim_text=f"{left_name} ({left_val}) vi phạm thứ tự với {right_name} ({right_val})",
                    expected_truth=f"0 < stop_loss < entry_low <= entry_high < target_1 < target_2 ({left_name} {op_txt} {right_name})",
                    correction_instruction=(
                        f"Sửa ngay bất đẳng thức quản trị rủi ro `{left_name} {op_txt} {right_name}` "
                        "khớp `ta_analysis.trade_setup`."
                    ),
                )
            )

    # 3. Cross-check price levels & R:R against ground truth `ta_analysis.trade_setup` (deduplicated)
    truth_rr: float | None = None
    if isinstance(truth_setup, dict):
        for fname in price_fields:
            c_val = parsed_levels[fname]
            t_val = _extract_finite_float(truth_setup.get(fname))
            if c_val is None or t_val is None or abs(t_val) <= 1e-6:
                continue
            rel_diff = abs(c_val - t_val) / abs(t_val)
            if rel_diff > TA_PRICE_RELATIVE_TOLERANCE:
                issues.append(
                    CriticIssue(
                        domain="TA_MATH",
                        claim_text=f"{fname}={c_val}",
                        expected_truth=f"{fname}={t_val}",
                        correction_instruction=(
                            f"Sửa mốc kỹ thuật `{fname}` từ {c_val} thành đúng ground truth {t_val}."
                        ),
                    )
                )
        truth_rr = _extract_finite_float(truth_setup.get("risk_reward_ratio"))

    if claimed_rr is not None:
        if truth_rr is not None:
            if abs(claimed_rr - truth_rr) > TA_RR_TOLERANCE:
                issues.append(
                    CriticIssue(
                        domain="TA_MATH",
                        claim_text=f"risk_reward_ratio={claimed_rr}",
                        expected_truth=f"risk_reward_ratio={truth_rr}",
                        correction_instruction=(
                            f"Sửa tỷ lệ R:R từ {claimed_rr} thành đúng ground truth {truth_rr}."
                        ),
                    )
                )
        elif (
            not order_violated
            and stop_loss is not None
            and entry_low is not None
            and entry_high is not None
            and target_1 is not None
        ):
            entry_mid = round((entry_low + entry_high) / 2.0, 2)
            risk = entry_mid - stop_loss
            if risk > 1e-6:
                expected_rr = round((target_1 - entry_mid) / risk, 2)
                if abs(claimed_rr - expected_rr) > TA_RR_TOLERANCE:
                    issues.append(
                        CriticIssue(
                            domain="TA_MATH",
                            claim_text=f"risk_reward_ratio={claimed_rr}",
                            expected_truth=f"R:R xác định = {expected_rr:.2f}",
                            correction_instruction=(
                                f"Sửa tỷ lệ R:R từ {claimed_rr} thành đúng {expected_rr:.2f}."
                            ),
                        )
                    )

    truth_rating = ta_analysis.get("confluence_rating") if isinstance(ta_analysis, dict) else None
    if (
        claimed_rating
        and truth_rating
        and str(claimed_rating).strip().upper() != str(truth_rating).strip().upper()
    ):
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"confluence_rating={claimed_rating}",
                expected_truth=f"confluence_rating={truth_rating}",
                correction_instruction=(
                    f"Sửa nhãn Hợp lưu FA x TA từ `{claimed_rating}` thành đúng `{truth_rating}`."
                ),
            )
        )

    return issues


def build_allowed_citation_ids(state: AgentState) -> set[str]:
    """Build exact whitelist of valid citation IDs from non-error workers & retrieved chunks."""
    retrieved_chunks = state.get("retrieved_chunks") or []
    allowed = {
        str(chunk["chunk_id"]).strip()
        for chunk in retrieved_chunks
        if isinstance(chunk, dict) and chunk.get("chunk_id")
    }

    fa_metrics = state.get("fa_metrics") or {}
    if (
        isinstance(fa_metrics, dict)
        and not fa_metrics.get("error_code")
        and not fa_metrics.get("error")
    ):
        allowed.add("FA_VAS")

    ta_analysis = state.get("ta_analysis") or {}
    if (
        isinstance(ta_analysis, dict)
        and not ta_analysis.get("error_code")
        and not ta_analysis.get("error")
    ):
        allowed.add("TA_POLARS")

    news = state.get("news_sentiment") or {}
    if isinstance(news, dict) and not news.get("error_code") and not news.get("error"):
        allowed.add("NEWS_FEED")

    return allowed


def _verify_citations(state: AgentState) -> list[CriticIssue]:
    issues: list[CriticIssue] = []
    draft = state.get("draft_markdown", "")
    retrieved_chunks = state.get("retrieved_chunks") or []
    retrieved_ids = {
        str(chunk["chunk_id"]).strip()
        for chunk in retrieved_chunks
        if isinstance(chunk, dict) and chunk.get("chunk_id")
    }
    whitelist = build_allowed_citation_ids(state)

    inline_ids = [match.strip() for match in CITE_TAG_REGEX.findall(draft) if match.strip()]
    declared_ids = [
        str(cid).strip() for cid in (state.get("used_citation_ids") or []) if str(cid).strip()
    ]
    all_used = list(dict.fromkeys([*inline_ids, *declared_ids]))

    for cid in all_used:
        if cid not in whitelist:
            issues.append(
                CriticIssue(
                    domain="CITATION",
                    claim_text=f"[CITE:{cid}]",
                    expected_truth=f"Chỉ được phép trích dẫn các ID tồn tại: {sorted(whitelist)}",
                    correction_instruction=(
                        f"Xóa ngay thẻ trích dẫn ảo `[CITE:{cid}]` và chỉ trích dẫn nguồn có thật."
                    ),
                )
            )

    # Check inline_ids directly so LLM cannot hide a citation solely in `used_citation_ids`
    if (
        state.get("mode") == "FULL_REPORT"
        and retrieved_ids
        and not any(cid in retrieved_ids for cid in inline_ids)
    ):
        issues.append(
            CriticIssue(
                domain="CITATION",
                claim_text="Không có thẻ trích dẫn [CITE:<chunk_id>] từ BCTC PDF trong nội dung bài viết",
                expected_truth=f"Có {len(retrieved_ids)} đoạn thuyết minh BCTC đã truy xuất",
                correction_instruction=(
                    "Bổ sung trực tiếp ít nhất 1 thẻ `[CITE:<chunk_id>]` vào nội dung `draft_markdown` "
                    "gắn với bằng chứng Thuyết minh BCTC."
                ),
            )
        )

    return issues


def run_stage1_verification(state: AgentState) -> list[CriticIssue]:
    """Run all 3 deterministic Python Stage 1 audits (<20ms, $0) and return all violations."""
    return [
        *_verify_fa_claims(state),
        *_verify_ta_setup(state),
        *_verify_citations(state),
    ]
