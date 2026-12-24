"""FA x TA Confluence Synthesizer node with deterministic legal disclaimer & retry self-correction."""

from __future__ import annotations

from typing import Any

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.context import (
    CITE_TAG_REGEX,
    MAX_RETRY_DRAFT_CHARS,
    format_ground_truth_context,
)
from src.agents.prompts.synthesizer import LEGAL_DISCLAIMER_VI, SYNTHESIZER_SYSTEM_PROMPT
from src.agents.state import DEFAULT_TARGET_YEAR, AgentState, GraphNode, SynthesisPayload


def _format_critic_corrections(
    previous_draft: str,
    critic_issues: list[dict[str, Any]],
) -> str:
    issue_lines = "\n".join(
        f"{idx}. [{issue.get('domain', 'AUDIT')}] Lỗi đã nêu: `{issue.get('claim_text', '')}` | "
        f"Sự thật xác định: `{issue.get('expected_truth', '')}` | "
        f"Hướng dẫn sửa BẮT BUỘC: {issue.get('correction_instruction', '')}"
        for idx, issue in enumerate(critic_issues, start=1)
    )
    return (
        "\n\n=== YÊU CẦU SỬA LỖI BẮT BUỘC TỪ 2-STAGE CRITIC ===\n"
        "Bản nháp trước đó KHÔNG ĐẠT kiểm toán. Hãy viết lại bản báo cáo sạch lỗi, "
        "sửa TRIỆT ĐỂ từng mục dưới đây và cập nhật đồng bộ `claimed_fa_metrics`, "
        "`claimed_ta_setup`, `used_citation_ids`:\n"
        f"{issue_lines}\n\n"
        f"<previous_draft>\n{previous_draft[:MAX_RETRY_DRAFT_CHARS]}\n</previous_draft>"
    )


def _ensure_disclaimer(markdown: str) -> str:
    cleaned = markdown.strip()
    lower = cleaned.lower()
    if any(
        marker in lower
        for marker in (
            "không phải khuyến nghị",
            "lưu ý pháp lý",
            "không phải lời khuyên đầu tư",
        )
    ):
        return cleaned
    return f"{cleaned}\n\n---\n{LEGAL_DISCLAIMER_VI}"


def build_synthesizer_user_prompt(state: AgentState) -> str:
    """Assemble XML-delimited verified ground-truth context + retry feedback."""
    ticker = (state.get("ticker") or "").strip().upper()
    year_raw = state.get("target_year")
    target_year = int(year_raw) if year_raw is not None else DEFAULT_TARGET_YEAR
    mode = state.get("mode") or "FULL_REPORT"
    critic_issues = state.get("critic_issues") or []

    prompt = (
        f"Chế độ: {mode} | Mã CP: {ticker} | Năm tài chính: FY{target_year}\n\n"
        f"{format_ground_truth_context(state)}"
    )

    if critic_issues and not state.get("critic_passed", False):
        prompt += _format_critic_corrections(state.get("draft_markdown") or "", critic_issues)

    return prompt


def make_synthesizer_node(
    *,
    tier2_invoker: StructuredInvoker,
) -> GraphNode:
    """Create the LangGraph FA x TA Confluence Synthesizer node."""

    async def synthesizer_node(state: AgentState) -> dict[str, Any]:
        prev_retry = int(state.get("retry_count") or 0)
        critic_issues = state.get("critic_issues") or []
        is_retry = bool(critic_issues) and not state.get("critic_passed", False)
        new_retry_count = prev_retry + 1 if is_retry else prev_retry

        user_prompt = build_synthesizer_user_prompt(state)
        payload = await tier2_invoker.ainvoke_structured(
            SynthesisPayload,
            system_prompt=SYNTHESIZER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )

        final_markdown = _ensure_disclaimer(payload.draft_markdown)
        inline_cites = [m.strip() for m in CITE_TAG_REGEX.findall(final_markdown) if m.strip()]
        merged_cites = list(dict.fromkeys([*payload.used_citation_ids, *inline_cites]))

        claimed_fa = [item.model_dump(mode="json") for item in payload.claimed_fa_metrics]
        claimed_ta = (
            payload.claimed_ta_setup.model_dump(mode="json")
            if payload.claimed_ta_setup is not None
            else None
        )

        log_entry = (
            f"synthesizer: draft #{new_retry_count + 1} generated "
            f"(retry={new_retry_count}, fa_claims={len(claimed_fa)}, "
            f"has_ta={claimed_ta is not None}, cites={len(merged_cites)})"
        )
        return {
            "draft_markdown": final_markdown,
            "claimed_fa_metrics": claimed_fa,
            "claimed_ta_setup": claimed_ta,
            "used_citation_ids": merged_cites,
            "retry_count": new_retry_count,
            "execution_logs": [log_entry],
        }

    return synthesizer_node
