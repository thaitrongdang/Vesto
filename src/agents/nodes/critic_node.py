"""Two-Stage Critic Guardrail node (Stage 1 Python <20ms Short-Circuit -> Stage 2 LLM temp=0.0)."""

from __future__ import annotations

from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.context import format_ground_truth_context
from src.agents.prompts.critic import STAGE2_CRITIC_SYSTEM_PROMPT
from src.agents.state import AgentState, CriticEvaluation, CriticIssue, GraphNode
from src.agents.verifier import run_stage1_verification

logger = structlog.get_logger(__name__)


def _build_stage2_prompt(state: AgentState) -> str:
    ticker = (state.get("ticker") or "").strip().upper()
    draft = state.get("draft_markdown") or ""
    return (
        f"Mã CP: {ticker}\n\n"
        f"<draft_to_audit>\n{draft}\n</draft_to_audit>\n\n"
        f"{format_ground_truth_context(state)}"
    )


def make_critic_node(
    *,
    tier2_invoker: StructuredInvoker | None = None,
) -> GraphNode:
    """Create the Two-Stage Critic Guardrail node with deterministic Stage 1 short-circuit."""

    async def critic_node(state: AgentState) -> dict[str, Any]:
        prev_s1_caught = int(state.get("stage1_errors_caught") or 0)

        # --- STAGE 1: Deterministic Python Verifier (<20ms, $0) ---
        stage1_issues = run_stage1_verification(state)
        if stage1_issues:
            serialized = [issue.model_dump(mode="json") for issue in stage1_issues]
            domains = sorted({issue.domain for issue in stage1_issues})
            log_entry = (
                f"critic: stage1=FAIL ({len(stage1_issues)} issues: {domains}) "
                "-> short-circuit skipped stage2"
            )
            return {
                "stage1_passed": False,
                "stage1_errors_caught": prev_s1_caught + len(stage1_issues),
                "critic_passed": False,
                "critic_issues": serialized,
                "execution_logs": [log_entry],
            }

        # --- STAGE 2: LLM Semantic Auditor (temperature = 0.0, fail-closed on errors) ---
        if tier2_invoker is None:
            return {
                "stage1_passed": True,
                "critic_passed": True,
                "critic_issues": [],
                "execution_logs": ["critic: stage1=PASS, stage2=SKIPPED (offline mode) -> PASS"],
            }

        try:
            evaluation = await tier2_invoker.ainvoke_structured(
                CriticEvaluation,
                system_prompt=STAGE2_CRITIC_SYSTEM_PROMPT,
                user_prompt=_build_stage2_prompt(state),
            )
        except Exception as exc:
            err_code = type(exc).__name__
            logger.warning(
                "stage2_critic_llm_error",
                ticker=state.get("ticker", ""),
                exc_info=True,
            )
            fail_closed_issue = CriticIssue(
                domain="SEMANTIC",
                claim_text="Kiểm toán ngữ nghĩa Tầng 2 tạm thời gián đoạn.",
                expected_truth="Cần hoàn tất xác minh ngữ nghĩa trước khi gắn nhãn VERIFIED.",
                correction_instruction=(
                    "Rà soát lại tính nhất quán FA x TA, Cờ Đỏ VAS và trích dẫn thuyết minh "
                    "để kiểm toán lại ở lượt tiếp theo."
                ),
            )
            return {
                "stage1_passed": True,
                "critic_passed": False,
                "critic_issues": [fail_closed_issue.model_dump(mode="json")],
                "execution_logs": [
                    f"critic: stage1=PASS, stage2_error_code={err_code} -> fail-closed FAIL"
                ],
            }

        if not evaluation.passed:
            serialized = [issue.model_dump(mode="json") for issue in evaluation.issues]
            return {
                "stage1_passed": True,
                "critic_passed": False,
                "critic_issues": serialized,
                "execution_logs": [
                    f"critic: stage1=PASS, stage2=FAIL ({len(serialized)} semantic issues)"
                ],
            }

        return {
            "stage1_passed": True,
            "critic_passed": True,
            "critic_issues": [],
            "execution_logs": [
                f"critic: stage1=PASS, stage2=PASS ({evaluation.audit_summary or 'clean'})"
            ],
        }

    return critic_node
