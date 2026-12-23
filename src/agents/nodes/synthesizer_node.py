"""FA x TA Confluence Synthesizer node with deterministic legal disclaimer & retry self-correction."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.synthesizer import LEGAL_DISCLAIMER_VI, SYNTHESIZER_SYSTEM_PROMPT
from src.agents.state import AgentState, SynthesisPayload

_CITE_PATTERN = re.compile(r"\[CITE:([A-Za-z0-9_.\-]+)\]")


def _format_retrieved_chunks(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "(Không có đoạn trích BCTC PDF nào được truy xuất trong lượt này)"
    blocks: list[str] = []
    for chunk in chunks[:8]:
        cid = chunk.get("chunk_id", "UNKNOWN")
        page = chunk.get("page_number", "?")
        section = chunk.get("section_title", "")
        content = str(chunk.get("content_markdown", ""))[:1200]
        blocks.append(f"### [CITE:{cid}] (Trang {page} — {section})\n{content}")
    return "\n\n".join(blocks)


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
        f"--- Bản nháp cũ cần sửa ---\n{previous_draft[:2500]}"
    )


def _ensure_disclaimer(markdown: str) -> str:
    cleaned = markdown.strip()
    lower = cleaned.lower()
    if "không phải khuyến nghị" in lower or "lưu ý pháp lý" in lower:
        return cleaned
    return f"{cleaned}\n\n---\n{LEGAL_DISCLAIMER_VI}"


def build_synthesizer_user_prompt(state: AgentState) -> str:
    """Assemble verified ground-truth JSON context (FA, TA, RAG, News) + retry feedback."""
    ticker = state.get("ticker", "").strip().upper()
    target_year = int(state.get("target_year", 2025))
    mode = state.get("mode", "FULL_REPORT")
    user_query = state.get("user_query", "").strip()
    retry_count = int(state.get("retry_count", 0))

    fa_json = json.dumps(state.get("fa_metrics") or {}, ensure_ascii=False, indent=2)
    ta_raw = dict(state.get("ta_analysis") or {})
    # Strip verbose per-bar chart series before sending to LLM to keep tokens lean
    if isinstance(ta_raw.get("ichimoku"), dict):
        ichimoku_copy = dict(ta_raw["ichimoku"])
        ichimoku_copy.pop("series", None)
        ta_raw["ichimoku"] = ichimoku_copy
    ta_json = json.dumps(ta_raw, ensure_ascii=False, indent=2)
    news_json = json.dumps(state.get("news_sentiment") or {}, ensure_ascii=False, indent=2)
    chunks_text = _format_retrieved_chunks(state.get("retrieved_chunks") or [])

    recent_history = (state.get("messages") or [])[-6:]
    history_text = "\n".join(
        f"- {m.get('role', 'user')}: {m.get('content', '')[:300]}" for m in recent_history
    )

    prompt = (
        f"Chế độ: {mode} | Mã CP: {ticker} | Năm tài chính: FY{target_year}\n"
        f"Câu hỏi / Yêu cầu người dùng: {user_query}\n\n"
        f"=== LỊCH SỬ HỘI THOẠI GẦN ĐÂY ===\n{history_text or '(trống)'}\n\n"
        f"=== 1. GROUND TRUTH TÀI CHÍNH VAS (fa_metrics — 100% XÁC ĐỊNH) ===\n{fa_json}\n\n"
        f"=== 2. GROUND TRUTH KỸ THUẬT POLARS (ta_analysis — 100% XÁC ĐỊNH) ===\n{ta_json}\n\n"
        f"=== 3. THUYẾT MINH BCTC ĐÃ RERANK (retrieved_chunks — DÙNG ĐÚNG chunk_id) ===\n{chunks_text}\n\n"
        f"=== 4. TÂM LÝ TIN TỨC MỚI NHẤT (news_sentiment) ===\n{news_json}"
    )

    critic_issues = state.get("critic_issues") or []
    if retry_count > 0 and critic_issues:
        prompt += _format_critic_corrections(state.get("draft_markdown", ""), critic_issues)

    return prompt


def make_synthesizer_node(
    *,
    tier2_invoker: StructuredInvoker,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the LangGraph FA x TA Confluence Synthesizer node."""

    async def synthesizer_node(state: AgentState) -> dict[str, Any]:
        retry_count = int(state.get("retry_count", 0))
        user_prompt = build_synthesizer_user_prompt(state)
        payload = await tier2_invoker.ainvoke_structured(
            SynthesisPayload,
            system_prompt=SYNTHESIZER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )

        final_markdown = _ensure_disclaimer(payload.draft_markdown)
        inline_cites = _CITE_PATTERN.findall(final_markdown)
        merged_cites = list(dict.fromkeys([*payload.used_citation_ids, *inline_cites]))

        claimed_fa = [item.model_dump(mode="json") for item in payload.claimed_fa_metrics]
        claimed_ta = (
            payload.claimed_ta_setup.model_dump(mode="json")
            if payload.claimed_ta_setup is not None
            else None
        )

        log_entry = (
            f"synthesizer: draft #{retry_count + 1} generated "
            f"(fa_claims={len(claimed_fa)}, has_ta={claimed_ta is not None}, cites={len(merged_cites)})"
        )
        return {
            "draft_markdown": final_markdown,
            "claimed_fa_metrics": claimed_fa,
            "claimed_ta_setup": claimed_ta,
            "used_citation_ids": merged_cites,
            "execution_logs": [log_entry],
        }

    return synthesizer_node
