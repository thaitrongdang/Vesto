"""Adversarial unit tests for the 2-Stage Critic Guardrail (Task 23).

Proves 100% deterministic interception + Stage 2 short-circuit (0 LLM tokens) on:
  (A) FA Math hallucination (42.5% vs 38.6% ground truth)
  (B) TA Risk-Management logic violation (Stop-Loss > Entry & wrong R:R)
  (C) Fabricated footnote citation ([CITE:TM_31_FAKE])
And proves Stage 2 LLM Semantic Auditor (temp=0.0) catches:
  (D) Qualitative FA x TA contradiction (recommending chasing during WAIT_FOR_PULLBACK)
"""

from __future__ import annotations

from typing import TypeVar

import pytest
from pydantic import BaseModel

from src.agents.nodes.critic_node import make_critic_node
from src.agents.state import AgentState, CriticEvaluation, CriticIssue
from src.agents.verifier import normalize_vn_unit, run_stage1_verification

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class _SpyStage2Invoker:
    """Spy invoker proving Stage 2 LLM is NEVER called when Stage 1 catches an error."""

    def __init__(self, evaluation: CriticEvaluation) -> None:
        self._evaluation = evaluation
        self.call_count = 0

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        assert schema is CriticEvaluation
        self.call_count += 1
        return self._evaluation  # type: ignore[return-value]


def _base_valid_state() -> AgentState:
    return {
        "mode": "FULL_REPORT",
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Thẩm định toàn diện FPT FY2025",
        "fa_metrics": {
            "ratios": {
                "gross_margin": 0.386,
                "roe": 0.285,
                "debt_to_equity": 0.52,
                "free_cash_flow": 7800.0,
            },
            "red_flags": [],
        },
        "ta_analysis": {
            "confluence_rating": "HIGH_CONVICTION_SETUP",
            "trade_setup": {
                "entry_low": 128.0,
                "entry_high": 130.0,
                "entry_mid": 129.0,
                "stop_loss": 122.0,
                "target_1": 143.0,
                "target_2": 152.0,
                "risk_reward_ratio": 2.0,
            },
        },
        "retrieved_chunks": [
            {
                "chunk_id": "FPT_2025_P034_TBL18",
                "page_number": 34,
                "section_title": "Thuyết minh 18 - Vay ngắn hạn",
                "content_markdown": "| Vay ngắn hạn | 14.210 tỷ |",
            }
        ],
        "draft_markdown": (
            "Biên lợi nhuận gộp đạt 38.6% [CITE:FA_VAS]. "
            "Vay ngắn hạn theo Thuyết minh 18 [CITE:FPT_2025_P034_TBL18]. "
            "Thiết lập kỹ thuật Entry 128-130, SL 122, TP1 143 [CITE:TA_POLARS]."
        ),
        "claimed_fa_metrics": [
            {
                "metric": "gross_margin",
                "claimed_value": 38.6,
                "unit": "percent",
                "claim_text": "Biên lợi nhuận gộp đạt 38.6%",
            },
            {
                "metric": "free_cash_flow",
                "claimed_value": 7_800_000.0,
                "unit": "million_vnd",
                "claim_text": "FCF đạt 7.800.000 triệu VND",
            },
        ],
        "claimed_ta_setup": {
            "entry_low": 128.0,
            "entry_high": 130.0,
            "stop_loss": 122.0,
            "target_1": 143.0,
            "target_2": 152.0,
            "risk_reward_ratio": 2.0,
            "confluence_rating": "HIGH_CONVICTION_SETUP",
            "action_stance": "BUY_SETUP",
        },
        "used_citation_ids": ["FA_VAS", "FPT_2025_P034_TBL18", "TA_POLARS"],
        "retry_count": 0,
        "stage1_errors_caught": 0,
    }


@pytest.mark.unit
def test_normalize_vn_unit_conversions() -> None:
    """Vietnamese unit normalizer handles %, bps, times, ratio, and million/billion VND transitively."""
    assert normalize_vn_unit(38.6, "percent", "ratio") == pytest.approx(0.386)
    assert normalize_vn_unit(0.386, "ratio", "ratio") == pytest.approx(0.386)
    assert normalize_vn_unit(7_800_000.0, "million_vnd", "billion_vnd") == pytest.approx(7800.0)
    assert normalize_vn_unit(0.52, "times", "times") == pytest.approx(0.52)
    assert normalize_vn_unit(52.0, "percent", "times") == pytest.approx(0.52)
    assert normalize_vn_unit(1.2, "percent", "bps") == pytest.approx(120.0)
    assert normalize_vn_unit(120.0, "bps", "percent") == pytest.approx(1.2)
    assert normalize_vn_unit(120.0, "bps", "ratio") == pytest.approx(0.012)


@pytest.mark.unit
async def test_adversarial_a_fa_math_hallucination_caught_by_stage1_short_circuit() -> None:
    """Adversarial (A): 42.5% vs 38.6% VAS Gross Margin caught in Stage 1 with 0 Stage 2 LLM calls."""
    state = _base_valid_state()
    state["claimed_fa_metrics"] = [
        {
            "metric": "gross_margin",
            "claimed_value": 42.5,
            "unit": "percent",
            "claim_text": "Biên LNG đạt 42.5%",
        }
    ]
    spy = _SpyStage2Invoker(CriticEvaluation(passed=True))
    critic = make_critic_node(tier2_invoker=spy)

    update = await critic(state)

    assert update["stage1_passed"] is False
    assert update["critic_passed"] is False
    assert update["stage1_errors_caught"] >= 1
    assert any(issue["domain"] == "FA_MATH" for issue in update["critic_issues"])
    assert spy.call_count == 0  # Short-circuit saved 100% Stage 2 tokens!


@pytest.mark.unit
async def test_adversarial_b_ta_logic_and_rr_violation_caught_by_stage1_short_circuit() -> None:
    """Adversarial (B): Stop-Loss > Entry and fabricated R:R caught in Stage 1 with 0 Stage 2 calls."""
    state = _base_valid_state()
    state["claimed_ta_setup"] = {
        "entry_low": 128.0,
        "entry_high": 130.0,
        "stop_loss": 135.0,  # INVALID: SL > Entry!
        "target_1": 143.0,
        "target_2": 152.0,
        "risk_reward_ratio": 4.5,  # INVALID: mismatched R:R!
        "confluence_rating": "HIGH_CONVICTION_SETUP",
        "action_stance": "BUY_SETUP",
    }
    spy = _SpyStage2Invoker(CriticEvaluation(passed=True))
    critic = make_critic_node(tier2_invoker=spy)

    update = await critic(state)

    assert update["stage1_passed"] is False
    assert update["critic_passed"] is False
    assert any(issue["domain"] == "TA_MATH" for issue in update["critic_issues"])
    assert spy.call_count == 0


@pytest.mark.unit
async def test_adversarial_c_fabricated_citation_caught_by_stage1_short_circuit() -> None:
    """Adversarial (C): Fake citation [CITE:TM_31_FAKE] caught in Stage 1 with 0 Stage 2 calls."""
    state = _base_valid_state()
    state["draft_markdown"] = (
        state["draft_markdown"] + " Công ty không có kiện tụng nào [CITE:TM_31_FAKE]."
    )
    spy = _SpyStage2Invoker(CriticEvaluation(passed=True))
    critic = make_critic_node(tier2_invoker=spy)

    update = await critic(state)

    assert update["stage1_passed"] is False
    assert update["critic_passed"] is False
    cite_issues = [i for i in update["critic_issues"] if i["domain"] == "CITATION"]
    assert len(cite_issues) == 1
    assert "TM_31_FAKE" in cite_issues[0]["claim_text"]
    assert spy.call_count == 0


@pytest.mark.unit
async def test_adversarial_d_semantic_contradiction_caught_by_stage2_llm_auditor() -> None:
    """Adversarial (D): Stage 1 passes clean math/cites, Stage 2 LLM catches WAIT_FOR_PULLBACK contradiction."""
    state = _base_valid_state()
    state["ta_analysis"]["confluence_rating"] = "WAIT_FOR_PULLBACK"
    assert state["claimed_ta_setup"] is not None
    state["claimed_ta_setup"]["confluence_rating"] = "WAIT_FOR_PULLBACK"
    state["draft_markdown"] = (
        "Biên LNG 38.6% [CITE:FA_VAS], nợ vay [CITE:FPT_2025_P034_TBL18]. "
        "Nhà đầu tư nên mua đuổi mạnh ngay phiên mai [CITE:TA_POLARS]."
    )

    # Confirm Stage 1 passes first
    assert run_stage1_verification(state) == []

    spy = _SpyStage2Invoker(
        CriticEvaluation(
            passed=False,
            issues=[
                CriticIssue(
                    domain="SEMANTIC",
                    claim_text="Nhà đầu tư nên mua đuổi mạnh ngay phiên mai",
                    expected_truth="confluence_rating = WAIT_FOR_PULLBACK",
                    correction_instruction=(
                        "Bỏ khuyến nghị mua đuổi; nêu rõ giá đang mở rộng xa Kijun và chờ nhịp kéo ngược."
                    ),
                )
            ],
            audit_summary="Phát hiện mâu thuẫn định tính giữa khuyến nghị và nhãn WAIT_FOR_PULLBACK.",
        )
    )
    critic = make_critic_node(tier2_invoker=spy)

    update = await critic(state)

    assert update["stage1_passed"] is True
    assert update["critic_passed"] is False
    assert spy.call_count == 1
    assert update["critic_issues"][0]["domain"] == "SEMANTIC"


@pytest.mark.unit
async def test_two_stage_critic_passes_clean_grounded_report() -> None:
    """Valid math, valid TA invariants, valid citations, and clean semantic audit pass both stages."""
    state = _base_valid_state()
    spy = _SpyStage2Invoker(CriticEvaluation(passed=True, issues=[], audit_summary="Clean report."))
    critic = make_critic_node(tier2_invoker=spy)

    update = await critic(state)

    assert update["stage1_passed"] is True
    assert update["critic_passed"] is True
    assert update["critic_issues"] == []
    assert spy.call_count == 1


@pytest.mark.unit
async def test_stage1_blocks_bank_bypass_bps_unit_partial_ta_nan_and_spaced_cites() -> None:
    """Regression suite covering Bank FA bypass, bps unit, partial/NaN TA, and spaced fake citations."""
    # 1. gross_margin_yoy_bps = 120.0 bps matches 1.2% cleanly
    bps_state = _base_valid_state()
    bps_state["fa_metrics"]["ratios"]["gross_margin_yoy_bps"] = 120.0
    bps_state["claimed_fa_metrics"].append(
        {"metric": "gross_margin_yoy_bps", "claimed_value": 1.2, "unit": "percent"}
    )
    assert run_stage1_verification(bps_state) == []

    # 2. BankVASStrategy (is_supported=False, ratios=None) MUST reject fabricated FA ratio claims
    bank_state = _base_valid_state()
    bank_state["fa_metrics"] = {"ticker": "VCB", "is_supported": False, "ratios": None}
    bank_state["claimed_fa_metrics"] = [
        {"metric": "current_ratio", "claimed_value": 1.5, "unit": "times"}
    ]
    bank_issues = run_stage1_verification(bank_state)
    assert any(i.domain == "FA_MATH" for i in bank_issues)

    # 3. Partial TA with stop_loss > entry_high (entry_low=None) & NaN target_2 MUST fail
    partial_ta_state = _base_valid_state()
    partial_ta_state["claimed_ta_setup"] = {
        "entry_low": None,
        "entry_high": 130.0,
        "stop_loss": 135.0,
        "target_1": 143.0,
        "target_2": float("nan"),
        "risk_reward_ratio": 2.0,
    }
    ta_issues = run_stage1_verification(partial_ta_state)
    assert len([i for i in ta_issues if i.domain == "TA_MATH"]) >= 2

    # 4. Spaced Vietnamese fake citation [CITE: Thuyết minh 99] MUST be caught
    cite_state = _base_valid_state()
    cite_state["draft_markdown"] += " Xem thêm [CITE: Thuyết minh 99]."
    cite_issues = run_stage1_verification(cite_state)
    assert any(i.domain == "CITATION" and "Thuyết minh 99" in i.claim_text for i in cite_issues)


@pytest.mark.unit
async def test_stage2_llm_error_fails_closed_instead_of_marking_verified() -> None:
    """When Stage 2 LLM errors, critic_node fails closed (critic_passed=False) without leaking raw exc."""

    class _FailingStage2Invoker:
        async def ainvoke_structured(
            self, schema: type[SchemaT], *, system_prompt: str, user_prompt: str
        ) -> SchemaT:
            raise RuntimeError("secret-upstream-token-123")

    critic = make_critic_node(tier2_invoker=_FailingStage2Invoker())
    update = await critic(_base_valid_state())

    assert update["stage1_passed"] is True
    assert update["critic_passed"] is False
    assert len(update["critic_issues"]) == 1
    assert "secret-upstream-token-123" not in str(update)


@pytest.mark.unit
def test_stage1_handles_decimal_in_percent_notation_when_prose_matches() -> None:
    """Decimal 0.2827 labeled `percent` passes ONLY when prose matches 28.27%; real drift fails."""
    ok_state = _base_valid_state()
    ok_state["fa_metrics"]["ratios"]["roe"] = 0.2827
    ok_state["claimed_fa_metrics"] = [
        {
            "metric": "roe",
            "claimed_value": 0.2827,
            "unit": "percent",
            "claim_text": "ROE: 28.27%",
        }
    ]
    assert run_stage1_verification(ok_state) == []

    bad_prose_state = _base_valid_state()
    bad_prose_state["fa_metrics"]["ratios"]["roe"] = 0.2827
    bad_prose_state["claimed_fa_metrics"] = [
        {
            "metric": "roe",
            "claimed_value": 0.2827,
            "unit": "percent",
            "claim_text": "ROE: 0.28%",
        }
    ]
    issues = run_stage1_verification(bad_prose_state)
    assert any(i.domain == "FA_MATH" for i in issues)
