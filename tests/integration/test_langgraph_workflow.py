"""End-to-end integration tests for Vesto's Cyclic LangGraph Workflow & Checkpointer (Task 24)."""

from __future__ import annotations

from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from src.agents.graph import (
    UNVERIFIED_BANNER_VI,
    build_vesto_graph,
    create_checkpointer,
    normalize_psycopg_url,
)
from src.agents.nodes.workers import WorkerDependencies
from src.agents.state import (
    ClaimedFAMetric,
    ClaimedTASetup,
    CriticEvaluation,
    NewsBatchSentiment,
    SynthesisPayload,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class _SelfCorrectingSynthesizerInvoker:
    """Draft #1 injects FA math + fake citation errors; Draft #2 fixes them after reading critic_issues."""

    def __init__(self) -> None:
        self.call_count = 0
        self.prompts_seen: list[str] = []

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        assert schema is SynthesisPayload
        self.call_count += 1
        self.prompts_seen.append(user_prompt)

        if self.call_count == 1:
            # Draft #1: Deliberately inject wrong VAS gross_margin (42.5% vs 38.6%) & fake cite
            return SynthesisPayload(
                draft_markdown=(
                    "Biên LNG FPT đạt 42.5% [CITE:FA_VAS], không có kiện tụng [CITE:TM_31_FAKE]. "
                    "Entry 128-130, SL 122, TP1 143 [CITE:TA_POLARS]."
                ),
                claimed_fa_metrics=[
                    ClaimedFAMetric(
                        metric="gross_margin",
                        claimed_value=42.5,
                        unit="percent",
                        claim_text="Biên LNG FPT đạt 42.5%",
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
                used_citation_ids=["FA_VAS", "TM_31_FAKE", "TA_POLARS"],
            )  # type: ignore[return-value]

        # Draft #2: Must have received exact Stage 1 correction mandate
        assert "YÊU CẦU SỬA LỖI BẮT BUỘC" in user_prompt
        assert "TM_31_FAKE" in user_prompt
        return SynthesisPayload(
            draft_markdown=(
                "Biên LNG FPT đạt chính xác 38.6% [CITE:FA_VAS]. "
                "Vay ngắn hạn tại Thuyết minh 18 là 14.210 tỷ VND [CITE:FPT_2025_P034_TBL18]. "
                "Vùng tham chiếu kỹ thuật: Entry 128-130, SL 122, TP1 143 [CITE:TA_POLARS]."
            ),
            claimed_fa_metrics=[
                ClaimedFAMetric(
                    metric="gross_margin",
                    claimed_value=38.6,
                    unit="percent",
                    claim_text="Biên LNG FPT đạt 38.6%",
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
        )  # type: ignore[return-value]


class _SpyCriticInvoker:
    def __init__(self) -> None:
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
        return CriticEvaluation(
            passed=True,
            issues=[],
            audit_summary="Báo cáo nhất quán FA x TA và tuân thủ đầy đủ chuẩn VAS.",
        )  # type: ignore[return-value]


class _StubNewsInvoker:
    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        assert schema is NewsBatchSentiment
        return NewsBatchSentiment(
            overall_sentiment="POSITIVE",
            sentiment_score=0.6,
            key_catalysts=["Tăng trưởng hợp đồng AI Factory"],
            key_risks=[],
            items=[],
        )  # type: ignore[return-value]


def _make_worker_deps(call_tracker: dict[str, int]) -> WorkerDependencies:
    async def fa_provider(ticker: str, year: int) -> dict[str, Any]:
        call_tracker["quant_fa"] = call_tracker.get("quant_fa", 0) + 1
        return {
            "ticker": ticker,
            "fiscal_year": year,
            "ratios": {"gross_margin": 0.386, "roe": 0.285},
            "red_flags": [],
        }

    async def rag_provider(queries: list[str], ticker: str, year: int) -> list[dict[str, Any]]:
        call_tracker["hybrid_rag"] = call_tracker.get("hybrid_rag", 0) + 1
        return [
            {
                "chunk_id": f"{ticker}_{year}_P034_TBL18",
                "page_number": 34,
                "section_title": "Thuyết minh 18 - Vay ngắn hạn",
                "content_markdown": "| Vay ngắn hạn | 14.210 tỷ |",
                "rerank_score": 0.94,
            }
        ]

    async def news_provider(ticker: str, limit: int) -> list[dict[str, Any]]:
        call_tracker["news"] = call_tracker.get("news", 0) + 1
        return [{"title": f"{ticker} mở rộng mảng AI", "source": "CafeF", "summary": "Tích cực."}]

    async def ta_provider(ticker: str) -> dict[str, Any]:
        call_tracker["quant_ta"] = call_tracker.get("quant_ta", 0) + 1
        return {
            "ticker": ticker,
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
        }

    return WorkerDependencies(
        fa_provider=fa_provider,
        rag_provider=rag_provider,
        news_provider=news_provider,
        ta_provider=ta_provider,
        tier1_invoker=_StubNewsInvoker(),
    )


@pytest.mark.integration
async def test_cyclic_langgraph_full_report_catches_stage1_errors_and_self_corrects() -> None:
    """Full graph runs 4 workers in parallel, short-circuits Draft #1, self-corrects Draft #2 -> END."""
    tracker: dict[str, int] = {}
    synth = _SelfCorrectingSynthesizerInvoker()
    critic_spy = _SpyCriticInvoker()

    async with create_checkpointer("sqlite+aiosqlite:///:memory:") as checkpointer:
        graph = build_vesto_graph(
            worker_deps=_make_worker_deps(tracker),
            router_invoker=None,
            synthesizer_invoker=synth,
            critic_invoker=critic_spy,
            checkpointer=checkpointer,
            max_retries=2,
        )

        config = {"configurable": {"thread_id": "thread-full-report-01"}}
        final_state = await graph.ainvoke(
            {
                "job_id": "job-e2e-1",
                "thread_id": "thread-full-report-01",
                "mode": "FULL_REPORT",
                "ticker": "FPT",
                "target_year": 2025,
                "user_query": "Tạo báo cáo thẩm định toàn diện FPT FY2025",
            },
            config=config,
        )

    # All 4 parallel workers executed exactly once
    assert tracker == {"quant_fa": 1, "hybrid_rag": 1, "news": 1, "quant_ta": 1}
    # Self-correction loop ran Draft #1 -> Stage 1 short-circuit -> Draft #2 -> Stage 1 & 2 PASS
    assert synth.call_count == 2
    assert critic_spy.call_count == 1  # Stage 2 skipped on Draft #1, called only on clean Draft #2!
    assert final_state["stage1_passed"] is True
    assert final_state["critic_passed"] is True
    assert final_state["retry_count"] == 1
    assert final_state["stage1_errors_caught"] >= 2
    assert "38.6%" in final_state["draft_markdown"]
    assert final_state["messages"][-1]["role"] == "assistant"


@pytest.mark.integration
async def test_multi_turn_copilot_chat_preserves_thread_memory_and_minimizes_workers() -> None:
    """Turn 2 on the same thread_id inherits Turn 1 context & runs ONLY quant_ta for stop-loss query."""
    tracker: dict[str, int] = {}
    synth = _SelfCorrectingSynthesizerInvoker()
    # Skip intentional Draft #1 failure on Turn 1 by starting at clean draft
    synth.call_count = 1
    critic_spy = _SpyCriticInvoker()

    class _CleanSynthesizer:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        async def ainvoke_structured(
            self,
            schema: type[SchemaT],
            *,
            system_prompt: str,
            user_prompt: str,
        ) -> SchemaT:
            self.prompts.append(user_prompt)
            return SynthesisPayload(
                draft_markdown=(
                    "Biên LNG FPT 38.6% [CITE:FA_VAS]. Mốc cắt lỗ kỹ thuật là 122.0 [CITE:TA_POLARS]. "
                    "Nguồn Thuyết minh 18 [CITE:FPT_2025_P034_TBL18]."
                ),
                claimed_fa_metrics=[
                    ClaimedFAMetric(metric="gross_margin", claimed_value=38.6, unit="percent")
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
                used_citation_ids=["FA_VAS", "TA_POLARS", "FPT_2025_P034_TBL18"],
            )  # type: ignore[return-value]

    clean_synth = _CleanSynthesizer()

    async with create_checkpointer("sqlite+aiosqlite:///:memory:") as checkpointer:
        graph = build_vesto_graph(
            worker_deps=_make_worker_deps(tracker),
            router_invoker=None,
            synthesizer_invoker=clean_synth,
            critic_invoker=critic_spy,
            checkpointer=checkpointer,
        )
        config = {"configurable": {"thread_id": "thread-chat-01"}}

        # Turn 1: Full report on FPT
        await graph.ainvoke(
            {
                "job_id": "job-t1",
                "thread_id": "thread-chat-01",
                "mode": "FULL_REPORT",
                "ticker": "FPT",
                "target_year": 2025,
                "user_query": "Thẩm định toàn diện FPT",
            },
            config=config,
        )
        assert tracker == {"quant_fa": 1, "hybrid_rag": 1, "news": 1, "quant_ta": 1}

        # Turn 2: Follow-up technical stop-loss question on SAME thread_id
        turn2_state = await graph.ainvoke(
            {
                "job_id": "job-t2",
                "thread_id": "thread-chat-01",
                "mode": "COPILOT_CHAT",
                "user_query": "Nếu giá thủng mây Kumo thì mốc cắt lỗ ATR ở đâu?",
            },
            config=config,
        )

    # Turn 2 inherited ticker="FPT" and executed ONLY quant_ta!
    assert turn2_state["ticker"] == "FPT"
    assert tracker == {"quant_fa": 1, "hybrid_rag": 1, "news": 1, "quant_ta": 2}
    # Checkpointer accumulated all 4 conversation messages (2 user + 2 assistant)
    assert len(turn2_state["messages"]) == 4
    # Turn 2 prompt received Turn 1's conversation history!
    assert "Thẩm định toàn diện FPT" in clean_synth.prompts[1]


@pytest.mark.integration
async def test_graph_terminates_cleanly_at_max_retries_without_infinite_loop() -> None:
    """When Synthesizer fails repeatedly, graph halts strictly at max_retries=2."""

    class _AlwaysWrongSynthesizer:
        def __init__(self) -> None:
            self.calls = 0

        async def ainvoke_structured(
            self,
            schema: type[SchemaT],
            *,
            system_prompt: str,
            user_prompt: str,
        ) -> SchemaT:
            self.calls += 1
            return SynthesisPayload(
                draft_markdown="Sai số mãi mãi 99.9% [CITE:FAKE_ID].",
                claimed_fa_metrics=[
                    ClaimedFAMetric(metric="gross_margin", claimed_value=99.9, unit="percent")
                ],
                used_citation_ids=["FAKE_ID"],
            )  # type: ignore[return-value]

    bad_synth = _AlwaysWrongSynthesizer()
    critic_spy = _SpyCriticInvoker()

    async with create_checkpointer("sqlite+aiosqlite:///:memory:") as checkpointer:
        graph = build_vesto_graph(
            worker_deps=_make_worker_deps({}),
            router_invoker=None,
            synthesizer_invoker=bad_synth,
            critic_invoker=critic_spy,
            checkpointer=checkpointer,
            max_retries=2,
        )
        final_state = await graph.ainvoke(
            {
                "job_id": "job-loop-guard",
                "thread_id": "thread-loop-guard",
                "mode": "FULL_REPORT",
                "ticker": "FPT",
                "target_year": 2025,
                "user_query": "Test loop guard",
            },
            config={"configurable": {"thread_id": "thread-loop-guard"}},
        )

    assert final_state["critic_passed"] is False
    assert final_state["retry_count"] == 2
    assert (
        bad_synth.calls == 3
    )  # Draft #1 (retry=0) + Retry #1 (retry=1) + Retry #2 (retry=2 -> END)
    assert critic_spy.call_count == 0  # Stage 2 never wasted a single token!
    # Unverified fallback strips fake citations, prepends warning banner, and does not poison memory
    assert final_state["draft_markdown"].startswith(UNVERIFIED_BANNER_VI)
    assert "[CITE:FAKE_ID]" not in final_state["draft_markdown"]
    assert "99.9%" not in final_state["messages"][-1]["content"]


@pytest.mark.integration
async def test_cross_ticker_turn2_switch_isolates_state_and_url_normalization() -> None:
    """Turn 2 switching from FPT -> HPG (TA-only) wipes FPT's FA/RAG/News from state."""
    tracker: dict[str, int] = {}

    class _TickerAwareSynth:
        async def ainvoke_structured(
            self, schema: type[SchemaT], *, system_prompt: str, user_prompt: str
        ) -> SchemaT:
            is_hpg = "Mã CP: HPG" in user_prompt
            if is_hpg:
                chunks_block = user_prompt.split("<retrieved_chunks>")[1].split(
                    "</retrieved_chunks>"
                )[0]
                fa_block = user_prompt.split("<fa_metrics_ground_truth>")[1].split(
                    "</fa_metrics_ground_truth>"
                )[0]
                assert "FPT_2025_P034_TBL18" not in chunks_block
                assert "0.386" not in fa_block
                return SynthesisPayload(
                    draft_markdown="HPG cắt lỗ kỹ thuật tại 122.0 [CITE:TA_POLARS].",
                    claimed_fa_metrics=[],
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
                    used_citation_ids=["TA_POLARS"],
                )  # type: ignore[return-value]
            return SynthesisPayload(
                draft_markdown=(
                    "Biên LNG FPT 38.6% [CITE:FA_VAS]. Thuyết minh 18 [CITE:FPT_2025_P034_TBL18]. "
                    "Entry 128-130, SL 122, TP1 143 [CITE:TA_POLARS]."
                ),
                claimed_fa_metrics=[
                    ClaimedFAMetric(metric="gross_margin", claimed_value=38.6, unit="percent")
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
            )  # type: ignore[return-value]

    async with create_checkpointer("sqlite+aiosqlite:///:memory:") as checkpointer:
        graph = build_vesto_graph(
            worker_deps=_make_worker_deps(tracker),
            router_invoker=None,
            synthesizer_invoker=_TickerAwareSynth(),
            critic_invoker=_SpyCriticInvoker(),
            checkpointer=checkpointer,
        )
        cfg = {"configurable": {"thread_id": "thread-switch-01"}}
        await graph.ainvoke(
            {
                "job_id": "job-sw-1",
                "thread_id": "thread-switch-01",
                "mode": "FULL_REPORT",
                "ticker": "FPT",
                "target_year": 2025,
                "user_query": "Thẩm định toàn diện FPT",
            },
            config=cfg,
        )
        turn2 = await graph.ainvoke(
            {
                "job_id": "job-sw-2",
                "thread_id": "thread-switch-01",
                "mode": "COPILOT_CHAT",
                "user_query": "Xem mốc cắt lỗ mây Kumo của HPG",
            },
            config=cfg,
        )

    assert turn2["ticker"] == "HPG"
    assert turn2["fa_metrics"] == {}
    assert turn2["retrieved_chunks"] == []
    assert turn2["news_sentiment"] == {}
    assert turn2["critic_passed"] is True

    assert (
        normalize_psycopg_url("postgresql+asyncpg://u:p@ep.neon.tech/db?ssl=require")
        == "postgresql://u:p@ep.neon.tech/db?sslmode=require"
    )
    assert (
        normalize_psycopg_url("postgresql+psycopg://u:p@localhost/db")
        == "postgresql://u:p@localhost/db"
    )
