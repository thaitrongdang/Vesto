"""Stage 1 Deterministic Python Verifier (<20ms, $0) auditing FA Math, TA Invariants & Citations."""

from __future__ import annotations

import math
import re
from typing import Any

from src.agents.state import AgentState, CriticIssue

_CITE_REGEX = re.compile(r"\[CITE:([A-Za-z0-9_.\-]+)\]")

SYSTEM_CITATION_WHITELIST: frozenset[str] = frozenset({"FA_VAS", "TA_POLARS", "NEWS_FEED"})

FA_RELATIVE_TOLERANCE = 0.0001  # <= 0.01% relative error tolerance
FA_ZERO_ABS_TOLERANCE = 1e-4
TA_PRICE_RELATIVE_TOLERANCE = 0.005  # <= 0.5% tolerance for display rounding
TA_RR_TOLERANCE = 0.05

CANONICAL_FA_UNITS: dict[str, str] = {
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
    "gross_margin_yoy_bps": "ratio",
}


def normalize_vn_unit(value: float, from_unit: str, target_unit: str) -> float:
    """Convert Vietnamese financial claim units deterministically to canonical ground-truth units."""
    src = from_unit.strip().lower()
    dst = target_unit.strip().lower()
    if src == dst:
        return float(value)

    if src == "percent" and dst == "ratio":
        return float(value) / 100.0
    if src == "ratio" and dst == "percent":
        return float(value) * 100.0
    if src == "million_vnd" and dst == "billion_vnd":
        return float(value) / 1_000.0
    if src == "billion_vnd" and dst == "million_vnd":
        return float(value) * 1_000.0
    if {src, dst} == {"times", "ratio"}:
        return float(value)

    raise ValueError(f"Unsupported unit conversion from '{from_unit}' to '{target_unit}'")


def _extract_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) else None
    return None


def _verify_fa_claims(state: AgentState) -> list[CriticIssue]:
    issues: list[CriticIssue] = []
    claimed_list = state.get("claimed_fa_metrics") or []
    if not claimed_list:
        return issues

    fa_metrics = state.get("fa_metrics") or {}
    raw_ratios = fa_metrics.get("ratios") if isinstance(fa_metrics, dict) else None
    if isinstance(raw_ratios, dict):
        ratios: dict[str, Any] = raw_ratios
    elif isinstance(fa_metrics, dict):
        ratios = fa_metrics
    else:
        ratios = {}

    for claim in claimed_list:
        metric = str(claim.get("metric", "")).strip()
        if not metric:
            continue
        raw_claimed = _extract_finite_float(claim.get("claimed_value"))
        unit = str(claim.get("unit", "ratio")).strip()
        claim_text = str(claim.get("claim_text") or f"{metric}={raw_claimed} ({unit})")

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

        if metric not in ratios:
            continue

        truth_val = _extract_finite_float(ratios.get(metric))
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
            issues.append(
                CriticIssue(
                    domain="FA_MATH",
                    claim_text=claim_text,
                    expected_truth=f"{metric} đơn vị chuẩn `{target_unit}` = {truth_val}",
                    correction_instruction=(
                        f"Chuẩn hóa đơn vị của `{metric}` khớp giá trị xác định {truth_val} ({target_unit})."
                    ),
                )
            )
            continue

        if abs(truth_val) <= 1e-6:
            is_match = abs(normalized - truth_val) <= FA_ZERO_ABS_TOLERANCE
        else:
            rel_err = abs(normalized - truth_val) / abs(truth_val)
            is_match = rel_err <= FA_RELATIVE_TOLERANCE

        if not is_match:
            display_truth = (
                f"{truth_val * 100:.2f}% ({truth_val})"
                if target_unit == "ratio"
                else f"{truth_val} ({target_unit})"
            )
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
    if not claimed or not isinstance(claimed, dict):
        return issues

    entry_low = _extract_finite_float(claimed.get("entry_low"))
    entry_high = _extract_finite_float(claimed.get("entry_high"))
    stop_loss = _extract_finite_float(claimed.get("stop_loss"))
    target_1 = _extract_finite_float(claimed.get("target_1"))
    target_2 = _extract_finite_float(claimed.get("target_2"))
    claimed_rr = _extract_finite_float(claimed.get("risk_reward_ratio"))
    claimed_rating = claimed.get("confluence_rating")

    # 1. Core Risk-Management Inequalities: 0 < SL < Entry_low <= Entry_high < TP1 < TP2
    if stop_loss is not None and stop_loss <= 0:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"stop_loss={stop_loss}",
                expected_truth="stop_loss > 0",
                correction_instruction="Mốc cắt lỗ (Stop-Loss) phải dương và lấy từ ta_analysis.trade_setup.",
            )
        )

    if stop_loss is not None and entry_low is not None and stop_loss >= entry_low:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"stop_loss ({stop_loss}) >= entry_low ({entry_low})",
                expected_truth="0 < stop_loss < entry_low <= entry_high < target_1",
                correction_instruction=(
                    "Sửa ngay lỗi quản trị rủi ro: Stop-Loss PHẢI nhỏ hơn Entry Low, "
                    "lấy đúng giá trị từ ta_analysis.trade_setup."
                ),
            )
        )

    if entry_low is not None and entry_high is not None and entry_low > entry_high:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"entry_low ({entry_low}) > entry_high ({entry_high})",
                expected_truth="entry_low <= entry_high",
                correction_instruction="Đảm bảo entry_low <= entry_high khớp ta_analysis.trade_setup.",
            )
        )

    if entry_high is not None and target_1 is not None and entry_high >= target_1:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"entry_high ({entry_high}) >= target_1 ({target_1})",
                expected_truth="entry_high < target_1",
                correction_instruction="Mốc chốt lời Target 1 phải cao hơn vùng Entry.",
            )
        )

    if target_1 is not None and target_2 is not None and target_1 >= target_2:
        issues.append(
            CriticIssue(
                domain="TA_MATH",
                claim_text=f"target_1 ({target_1}) >= target_2 ({target_2})",
                expected_truth="target_1 < target_2",
                correction_instruction="Mốc Target 2 phải cao hơn Target 1.",
            )
        )

    # 2. Internal Risk:Reward Formula Consistency
    if (
        claimed_rr is not None
        and stop_loss is not None
        and entry_low is not None
        and entry_high is not None
        and target_1 is not None
        and stop_loss < entry_low <= entry_high < target_1
    ):
        entry_mid = (entry_low + entry_high) / 2.0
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

    # 3. Cross-check against ground truth ta_analysis.trade_setup & confluence_rating
    ta_analysis = state.get("ta_analysis") or {}
    truth_setup = ta_analysis.get("trade_setup") if isinstance(ta_analysis, dict) else None
    if isinstance(truth_setup, dict):
        for field_name in ("entry_low", "entry_high", "stop_loss", "target_1", "target_2"):
            c_val = _extract_finite_float(claimed.get(field_name))
            t_val = _extract_finite_float(truth_setup.get(field_name))
            if c_val is None or t_val is None or abs(t_val) <= 1e-6:
                continue
            rel_diff = abs(c_val - t_val) / abs(t_val)
            if rel_diff > TA_PRICE_RELATIVE_TOLERANCE:
                issues.append(
                    CriticIssue(
                        domain="TA_MATH",
                        claim_text=f"{field_name}={c_val}",
                        expected_truth=f"{field_name}={t_val}",
                        correction_instruction=(
                            f"Sửa mốc kỹ thuật `{field_name}` từ {c_val} thành đúng ground truth {t_val}."
                        ),
                    )
                )

        t_rr = _extract_finite_float(truth_setup.get("risk_reward_ratio"))
        if claimed_rr is not None and t_rr is not None and abs(claimed_rr - t_rr) > TA_RR_TOLERANCE:
            issues.append(
                CriticIssue(
                    domain="TA_MATH",
                    claim_text=f"risk_reward_ratio={claimed_rr}",
                    expected_truth=f"risk_reward_ratio={t_rr}",
                    correction_instruction=(
                        f"Sửa tỷ lệ R:R từ {claimed_rr} thành đúng ground truth {t_rr}."
                    ),
                )
            )

    truth_rating = ta_analysis.get("confluence_rating") if isinstance(ta_analysis, dict) else None
    if claimed_rating and truth_rating and str(claimed_rating) != str(truth_rating):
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


def _verify_citations(state: AgentState) -> list[CriticIssue]:
    issues: list[CriticIssue] = []
    draft = state.get("draft_markdown", "")
    retrieved_chunks = state.get("retrieved_chunks") or []
    retrieved_ids = {
        str(chunk["chunk_id"]).strip()
        for chunk in retrieved_chunks
        if isinstance(chunk, dict) and chunk.get("chunk_id")
    }
    whitelist = retrieved_ids | SYSTEM_CITATION_WHITELIST

    inline_ids = _CITE_REGEX.findall(draft)
    declared_ids = [str(cid).strip() for cid in (state.get("used_citation_ids") or []) if cid]
    all_used = list(dict.fromkeys([*inline_ids, *declared_ids]))

    for cid in all_used:
        if cid not in whitelist:
            issues.append(
                CriticIssue(
                    domain="CITATION",
                    claim_text=f"[CITE:{cid}]",
                    expected_truth=(f"Chỉ được phép trích dẫn các ID tồn tại: {sorted(whitelist)}"),
                    correction_instruction=(
                        f"Xóa ngay thẻ trích dẫn ảo `[CITE:{cid}]` và chỉ trích dẫn nguồn có thật."
                    ),
                )
            )

    if (
        state.get("mode") == "FULL_REPORT"
        and retrieved_ids
        and not any(cid in retrieved_ids for cid in all_used)
    ):
        issues.append(
            CriticIssue(
                domain="CITATION",
                claim_text="Không có thẻ trích dẫn [CITE:<chunk_id>] từ BCTC PDF",
                expected_truth=f"Có {len(retrieved_ids)} đoạn thuyết minh BCTC đã truy xuất",
                correction_instruction=(
                    "Bổ sung ít nhất 1 thẻ `[CITE:<chunk_id>]` gắn trực tiếp với bằng chứng Thuyết minh BCTC."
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
