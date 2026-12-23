"""Two-Stage Critic Guardrail node (Stage 1 Python <20ms Short-Circuit -> Stage 2 LLM temp=0.0)."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.critic import STAGE2_CRITIC_SYSTEM_PROMPT
from src.agents.state import AgentState, CriticEvaluation
from src.agents.verifier import run_stage1_verification

logger = structlog.get_logger(__name__)


def _build_stage2_prompt(state: AgentState) -> str:
    fa_summary = json.dumps(state.get("fa_metrics") or {}, ensure_ascii=False, indent=2)
    ta_raw = dict(state.get("ta_analysis") or {})
    if isinstance(ta_raw.get("ichimoku"), dict):
        ichi_copy = dict(ta_raw["ichimoku"])
        ichi_copy.pop("series", None)
        ta_raw["ichimoku"] = ichi_copy
    ta_summary = json.dumps(ta_raw, ensure_ascii=False, indent=2)
    chunks_summary = "\n\n".join(
        f"[{c.get('chunk_id')}] (Trang {c.get('page_number')}): {str(c.get('content_markdown', ''))[:700]}"
        for c in (state.get("retrieved_chunks") or [])[:6]
    )
    return (
        f"Mã CP: {state.get('ticker', '')} | Câu hỏi người dùng: {state.get('user_query', '')}\n\n"
        f"=== BẢN NHÁP CẦN KIỂM TOÁN ===\n{state.get('draft_markdown', '')}\n\n"
        f"=== GROUND TRUTH FA (VAS) ===\n{fa_summary}\n\n"
        f"=== GROUND TRUTH TA (POLARS) ===\n{ta_summary}\n\n"
        f"=== BẰNG CHỨNG THUYẾT MINH BCTC ===\n{chunks_summary or '(trống)'}"
    )


def make_critic_node(
    *,
    tier2_invoker: StructuredInvoker | None = None,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the Two-Stage Critic Guardrail node with deterministic Stage 1 short-circuit."""

    async def critic_node(state: AgentState) -> dict[str, Any]:
        prev_retry = int(state.get("retry_count", 0))
        prev_s1_caught = int(state.get("stage1_errors_caught", 0))

        # --- STAGE 1: Deterministic Python Verifier (<20ms, $0) ---
        stage1_issues = run_stage1_verification(state)
        if stage1_issues:
            serialized = [issue.model_dump(mode="json") for issue in stage1_issues]
            domains = sorted({issue.domain for issue in stage1_issues})
            log_entry = (
                f"critic: stage1=FAIL ({len(stage1_issues)} issues: {domains}) "
                f"-> short-circuit skipped stage2 (retry={prev_retry + 1})"
            )
            return {
                "stage1_passed": False,
                "stage1_errors_caught": prev_s1_caught + len(stage1_issues),
                "critic_passed": False,
                "critic_issues": serialized,
                "retry_count": prev_retry + 1,
                "execution_logs": [log_entry],
            }

        # --- STAGE 2: LLM Semantic Auditor (temperature = 0.0) ---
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
            logger.warning(
                "stage2_critic_llm_error",
                ticker=state.get("ticker", ""),
                error=str(exc),
            )
            return {
                "stage1_passed": True,
                "critic_passed": True,
                "critic_issues": [],
                "execution_logs": [
                    f"critic: stage1=PASS, stage2_error={exc} -> fallback PASS on verified math"
                ],
            }

        if not evaluation.passed:
            serialized = [issue.model_dump(mode="json") for issue in evaluation.issues]
            return {
                "stage1_passed": True,
                "critic_passed": False,
                "critic_issues": serialized,
                "retry_count": prev_retry + 1,
                "execution_logs": [
                    f"critic: stage1=PASS, stage2=FAIL ({len(serialized)} semantic issues, "
                    f"retry={prev_retry + 1})"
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
