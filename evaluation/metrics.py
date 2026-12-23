"""Deterministic evaluation metrics and CI threshold gate for VN-FinBench-50."""

from __future__ import annotations

import math
import re

from evaluation.schemas import ExpectedNumber, TierMetrics
from src.rag.vn_tokenizer import tokenize_vietnamese_financial

PRODUCTION_THRESHOLDS: dict[str, float] = {
    "faithfulness": 0.95,
    "numerical_exact_match": 0.98,
    "context_recall": 0.88,
    "unanswerable_refusal_rate": 0.95,
    "p95_latency_ms": 12000.0,
}

_NUMBER_TOKEN_RE = re.compile(r"[-+]?\d[\d,\.]*")

_REFUSAL_MARKERS: tuple[str, ...] = (
    "không công bố",
    "không ghi nhận",
    "không chứa",
    "không có thông tin",
    "không đề cập",
    "không tìm thấy trong bctc",
    "không có dữ liệu",
    "not disclosed",
    "cannot verify",
)


def _parse_number_candidates(text: str) -> list[float]:
    """Extract numeric values from Vietnamese/English financial prose cleanly."""
    values: list[float] = []
    for raw in _NUMBER_TOKEN_RE.findall(text):
        token = raw.rstrip(".,")
        if not token:
            continue
        variants: set[str] = set()
        # Case 1: US/English thousands comma + dot decimal: 70,112.83
        if "," in token and "." in token:
            if token.rfind(".") > token.rfind(","):
                variants.add(token.replace(",", ""))
            else:
                # Vietnamese style: 70.112,83
                variants.add(token.replace(".", "").replace(",", "."))
        elif "," in token:
            parts = token.split(",")
            if len(parts[-1]) == 3 and len(parts[0].lstrip("+-")) <= 3:
                variants.add(token.replace(",", ""))
            else:
                variants.add(token.replace(",", "."))
        else:
            variants.add(token)

        for var in variants:
            try:
                num = float(var)
                if math.isfinite(num):
                    values.append(num)
            except ValueError:
                continue
    return values


def score_numerical_exact_match(answer_text: str, expected: list[ExpectedNumber]) -> float:
    """Measure fraction of expected financial numbers matched accurately in answer_text."""
    if not expected:
        return 1.0
    extracted = _parse_number_candidates(answer_text)
    if not extracted:
        return 0.0

    matched = 0
    for target in expected:
        candidates = [target.value]
        if target.unit == "percent":
            candidates.append(target.value / 100.0)
        elif target.unit == "ratio":
            candidates.append(target.value * 100.0)

        hit = any(
            math.isclose(val, exp, rel_tol=target.tolerance_rel, abs_tol=0.015)
            for val in extracted
            for exp in candidates
        )
        if hit:
            matched += 1
    return matched / len(expected)


def score_unanswerable_refusal(answer_text: str) -> bool:
    """Return True if answer_text explicitly refuses an unanswerable trap without fabricating data."""
    low = answer_text.lower()
    return any(marker in low for marker in _REFUSAL_MARKERS)


def score_context_recall(retrieved_chunk_ids: list[str], expected_chunk_id: str) -> float:
    """Return 1.0 when the authoritative BCTC chunk_id appears in the retrieved set."""
    if not expected_chunk_id:
        return 1.0
    return 1.0 if expected_chunk_id in retrieved_chunk_ids else 0.0


def score_faithfulness(
    *,
    answer_text: str,
    retrieved_context: str,
    expected_numbers: list[ExpectedNumber],
    expected_refusal: bool,
) -> float:
    """Compute grounded faithfulness score in [0.0, 1.0] against retrieved evidence."""
    if expected_refusal:
        return 1.0 if score_unanswerable_refusal(answer_text) else 0.0

    if not retrieved_context.strip():
        return 0.0

    # 1. Numerical grounding against retrieved context (if numbers are expected)
    num_score = (
        score_numerical_exact_match(answer_text, expected_numbers) if expected_numbers else 1.0
    )

    # 2. Vietnamese financial token grounding against retrieved evidence
    ans_tokens = set(tokenize_vietnamese_financial(answer_text))
    ctx_tokens = set(tokenize_vietnamese_financial(retrieved_context))
    if not ans_tokens:
        return 0.0
    overlap = len(ans_tokens & ctx_tokens) / len(ans_tokens)
    lexical_grounding = min(1.0, overlap / 0.45)

    if expected_numbers:
        return round(0.65 * num_score + 0.35 * lexical_grounding, 4)
    return round(lexical_grounding, 4)


def compute_p95(values_ms: list[float]) -> float:
    """Compute nearest-rank 95th percentile latency in milliseconds."""
    if not values_ms:
        return 0.0
    ordered = sorted(values_ms)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 2)


def evaluate_thresholds(
    metrics: TierMetrics,
    thresholds: dict[str, float],
) -> tuple[bool, list[str]]:
    """Check a TierMetrics object against Vesto's mandatory production eval gate."""
    violations: list[str] = []
    if metrics.faithfulness < thresholds.get("faithfulness", 0.95):
        violations.append(
            f"faithfulness {metrics.faithfulness:.4f} < {thresholds['faithfulness']:.2f}"
        )
    if metrics.numerical_exact_match < thresholds.get("numerical_exact_match", 0.98):
        violations.append(
            f"numerical_exact_match {metrics.numerical_exact_match:.4f} < "
            f"{thresholds['numerical_exact_match']:.2f}"
        )
    if metrics.context_recall < thresholds.get("context_recall", 0.88):
        violations.append(
            f"context_recall {metrics.context_recall:.4f} < {thresholds['context_recall']:.2f}"
        )
    if metrics.unanswerable_refusal_rate < thresholds.get("unanswerable_refusal_rate", 0.95):
        violations.append(
            f"unanswerable_refusal_rate {metrics.unanswerable_refusal_rate:.4f} < "
            f"{thresholds['unanswerable_refusal_rate']:.2f}"
        )
    if metrics.p95_latency_ms > thresholds.get("p95_latency_ms", 12000.0):
        violations.append(
            f"p95_latency_ms {metrics.p95_latency_ms:.1f} > {thresholds['p95_latency_ms']:.1f}"
        )
    return (len(violations) == 0), violations
