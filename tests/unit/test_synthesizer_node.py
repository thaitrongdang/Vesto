"""Unit tests for FA x TA Confluence Synthesizer Node & Institutional Prompts (Task 22)."""

from __future__ import annotations

from typing import TypeVar

import pytest
from pydantic import BaseModel

from src.agents.nodes.synthesizer_node import (
    LEGAL_DISCLAIMER_VI,
    make_synthesizer_node,
)
from src.agents.state import (
    AgentState,
    ClaimedFAMetric,
    ClaimedTASetup,
    SynthesisPayload,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class _RecordingInvoker:
    def __init__(self, payload: SynthesisPayload) -> None:
        self._payload = payload
        self.recorded_prompts: list[tuple[str, str]] = []

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        assert schema is SynthesisPayload
        self.recorded_prompts.append((system_prompt, user_prompt))
        return self._payload  # type: ignore[return-value]


@pytest.mark.unit
async def test_synthesizer_emits_structured_claims_and_enforces_legal_disclaimer() -> None:
    """Synthesizer populates draft_markdown, claimed FA/TA payloads, citations, and disclaimer."""
    invoker = _RecordingInvoker(
        SynthesisPayload(
            draft_markdown=(
                "## Kết luận thẩm định FPT FY2025\n"
                "- Biên lợi nhuận gộp đạt 38.6% [CITE:FA_VAS], ROE đạt 28.5% [CITE:FA_VAS].\n"
                "- Thuyết minh 18 ghi nhận nợ vay ngắn hạn 14.210 tỷ VND [CITE:FPT_2025_P034_TBL18].\n"
                "- Vùng tham chiếu kỹ thuật: Entry 128-130, SL 122, TP1 143 [CITE:TA_POLARS]."
            ),
            claimed_fa_metrics=[
                ClaimedFAMetric(
                    metric="gross_margin",
                    claimed_value=38.6,
                    unit="percent",
                    claim_text="Biên lợi nhuận gộp đạt 38.6%",
                )
            ],
            claimed_ta_setup=ClaimedTASetup(
                entry_low=128.0,
                entry_high=130.0,
                stop_loss=122.0,
                target_1=143.0,
                target_2=152.0,
                risk_reward_ratio=2.0,
                confluence_rating="HIGH_CONVICTION_SETUP",
                action_stance="BUY_SETUP",
            ),
            used_citation_ids=["FA_VAS", "FPT_2025_P034_TBL18", "TA_POLARS"],
        )
    )
    node = make_synthesizer_node(tier2_invoker=invoker)
    state: AgentState = {
        "mode": "FULL_REPORT",
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Thẩm định toàn diện FPT",
        "fa_metrics": {"ratios": {"gross_margin": 0.386, "roe": 0.285}, "red_flags": []},
        "ta_analysis": {
            "confluence_rating": "HIGH_CONVICTION_SETUP",
            "trade_setup": {"entry_low": 128.0, "entry_high": 130.0, "stop_loss": 122.0},
        },
        "retrieved_chunks": [
            {
                "chunk_id": "FPT_2025_P034_TBL18",
                "page_number": 34,
                "section_title": "Thuyết minh 18",
                "content_markdown": "| Vay ngắn hạn | 14.210 tỷ |",
            }
        ],
        "news_sentiment": {"overall_sentiment": "POSITIVE"},
        "retry_count": 0,
        "critic_issues": [],
    }

    update = await node(state)

    assert len(invoker.recorded_prompts) == 1
    sys_prompt, usr_prompt = invoker.recorded_prompts[0]
    assert "không bịa" in sys_prompt.lower() or "tuyệt đối" in sys_prompt.lower()
    assert "FPT_2025_P034_TBL18" in usr_prompt
    assert LEGAL_DISCLAIMER_VI in update["draft_markdown"]
    assert len(update["claimed_fa_metrics"]) == 1
    assert update["claimed_ta_setup"] is not None
    assert "FPT_2025_P034_TBL18" in update["used_citation_ids"]


@pytest.mark.unit
async def test_synthesizer_retry_mode_injects_exact_critic_issues_into_prompt() -> None:
    """When retry_count > 0, Synthesizer prompt includes mandatory correction instructions."""
    invoker = _RecordingInvoker(
        SynthesisPayload(
            draft_markdown=f"Bản sửa lỗi chính xác 38.6% [CITE:FA_VAS].\n\n{LEGAL_DISCLAIMER_VI}",
            claimed_fa_metrics=[
                ClaimedFAMetric(metric="gross_margin", claimed_value=38.6, unit="percent")
            ],
            used_citation_ids=["FA_VAS"],
        )
    )
    node = make_synthesizer_node(tier2_invoker=invoker)
    state: AgentState = {
        "mode": "FULL_REPORT",
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Thẩm định FPT",
        "fa_metrics": {"ratios": {"gross_margin": 0.386}},
        "retry_count": 1,
        "draft_markdown": "Bản nháp cũ sai 42.5% [CITE:TM_31_FAKE].",
        "critic_issues": [
            {
                "domain": "FA_MATH",
                "claim_text": "Biên LNG 42.5%",
                "expected_truth": "gross_margin = 0.386 (38.60%)",
                "correction_instruction": "Sửa Biên LNG từ 42.5% thành đúng 38.60%.",
            },
            {
                "domain": "CITATION",
                "claim_text": "[CITE:TM_31_FAKE]",
                "expected_truth": "Không tồn tại trong retrieved_chunks",
                "correction_instruction": "Xóa thẻ [CITE:TM_31_FAKE].",
            },
        ],
    }

    await node(state)

    _, usr_prompt = invoker.recorded_prompts[0]
    assert "YÊU CẦU SỬA LỖI BẮT BUỘC" in usr_prompt
    assert "Sửa Biên LNG từ 42.5% thành đúng 38.60%" in usr_prompt
    assert "TM_31_FAKE" in usr_prompt
