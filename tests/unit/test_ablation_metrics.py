"""Unit tests for 4-tier RAG Ablation metrics, monotonicity, and CI eval-gate thresholds (T29)."""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluation.metrics import (
    PRODUCTION_THRESHOLDS,
    evaluate_thresholds,
    score_numerical_exact_match,
    score_unanswerable_refusal,
)
from evaluation.run_ablation import main as run_ablation_cli
from evaluation.run_ablation import run_four_tier_ablation
from evaluation.schemas import ExpectedNumber, TierMetrics, load_vn_finbench_50


@pytest.mark.unit
def test_numerical_exact_match_and_refusal_scorers() -> None:
    """Numerical exact-match handles comma/decimal VN formatting and detects hallucinations."""
    expected = [
        ExpectedNumber(metric="revenue", value=70112.83, unit="billion_vnd"),
        ExpectedNumber(metric="gross_margin", value=36.92, unit="percent"),
    ]

    exact_ans = "FPT đạt doanh thu thuần 70,112.83 tỷ VND với biên lợi nhuận gộp 36.92%."
    assert score_numerical_exact_match(exact_ans, expected) == pytest.approx(1.0)

    wrong_ans = "FPT đạt doanh thu thuần 70,112.83 tỷ VND với biên lợi nhuận gộp 42.50%."
    assert score_numerical_exact_match(wrong_ans, expected) == pytest.approx(0.5)

    assert score_unanswerable_refusal("BCTC kiểm toán không công bố đơn giá chi tiết này.") is True
    assert score_unanswerable_refusal("Đơn giá thuê ước tính là 3.5 USD mỗi giờ.") is False


@pytest.mark.unit
def test_evaluate_thresholds_blocks_failing_tier_and_passes_production_bar() -> None:
    """Threshold gate fails with explicit violations whenever any metric falls below bar."""
    weak = TierMetrics(
        tier_id="T1",
        tier_name="Naive",
        faithfulness=0.72,
        numerical_exact_match=0.65,
        context_recall=0.60,
        unanswerable_refusal_rate=0.25,
        p95_latency_ms=1500.0,
        est_cost_per_query_usd=0.01,
    )
    ok_weak, violations = evaluate_thresholds(weak, PRODUCTION_THRESHOLDS)
    assert ok_weak is False
    assert len(violations) == 4

    strong = TierMetrics(
        tier_id="T4",
        tier_name="Full Vesto",
        faithfulness=0.98,
        numerical_exact_match=1.0,
        context_recall=0.95,
        unanswerable_refusal_rate=1.0,
        p95_latency_ms=3200.0,
        est_cost_per_query_usd=0.025,
    )
    ok_strong, no_violations = evaluate_thresholds(strong, PRODUCTION_THRESHOLDS)
    assert ok_strong is True
    assert no_violations == []


@pytest.mark.unit
def test_four_tier_ablation_demonstrates_clear_gains_and_cli_threshold_exit_codes(
    tmp_path: Path,
) -> None:
    """Running 4-tier ablation on VN-FinBench-50 shows Full Vesto beating Naive & passing gate."""
    dataset = load_vn_finbench_50("evaluation/datasets/vn_finbench_50.json")
    report = run_four_tier_ablation(dataset)

    assert len(report.tiers) == 4
    t1, t2, t3, t4 = report.tiers

    # Monotonic quality improvements from Naive -> Hybrid -> Contextual+Rerank -> Full Vesto
    assert t2.context_recall >= t1.context_recall
    assert t3.unanswerable_refusal_rate > t1.unanswerable_refusal_rate
    assert t4.numerical_exact_match >= 0.98
    assert t4.faithfulness >= 0.95
    assert t4.context_recall >= 0.88
    assert t4.unanswerable_refusal_rate >= 0.95
    assert report.all_thresholds_passed is True

    # CLI exits 0 when passing production thresholds and writes JSON + Markdown outputs
    out_json = tmp_path / "ablation.json"
    out_md = tmp_path / "ablation.md"
    exit_ok = run_ablation_cli(
        [
            "--dataset",
            "evaluation/datasets/vn_finbench_50.json",
            "--output-json",
            str(out_json),
            "--output-md",
            str(out_md),
            "--assert-thresholds",
        ]
    )
    assert exit_ok == 0
    assert out_json.exists()
    assert out_md.exists()

    # CLI exits 1 when impossible threshold is requested (--min-faithfulness 1.01)
    exit_fail = run_ablation_cli(
        [
            "--dataset",
            "evaluation/datasets/vn_finbench_50.json",
            "--assert-thresholds",
            "--min-faithfulness",
            "1.01",
        ]
    )
    assert exit_fail == 1
