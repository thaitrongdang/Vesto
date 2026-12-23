"""Unit tests for Hybrid Router/Planner and 4 Parallel Worker Nodes (Task 21)."""

from __future__ import annotations

import asyncio
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from src.agents.nodes.router_node import make_router_node
from src.agents.nodes.workers import WorkerDependencies, make_worker_nodes
from src.agents.state import (
    AgentState,
    NewsBatchSentiment,
    NewsHeadlineItem,
    RouterDecision,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class _StubInvoker:
    """Deterministic stub implementing StructuredInvoker with call counting."""

    def __init__(self, responses: dict[type[BaseModel], BaseModel]) -> None:
        self._responses = responses
        self.calls: list[tuple[type[BaseModel], str]] = []

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        self.calls.append((schema, user_prompt))
        result = self._responses[schema]
        return result  # type: ignore[return-value]


@pytest.mark.unit
async def test_router_full_report_always_enables_all_4_workers_and_3_sub_queries() -> None:
    """FULL_REPORT mode guarantees all 4 workers and >=3 targeted Vietnamese sub_queries."""
    stub = _StubInvoker(
        {
            RouterDecision: RouterDecision(
                ticker="FPT",
                peer_ticker="CMG",
                routed_workers=["quant_fa"],  # Even if LLM picks subset, FULL_REPORT overrides!
                sub_queries=[
                    "Thuyết minh cơ cấu vay ngắn hạn và trái phiếu FPT FY2025",
                    "Chi tiết doanh thu mảng CNTT nước ngoài và hợp đồng AI FPT FY2025",
                    "Các khoản phải thu khó đòi và rủi ro tỷ giá FPT FY2025",
                ],
                focus_areas=["Chất lượng dòng tiền", "Cấu trúc kỹ thuật Ichimoku"],
                reasoning="Báo cáo thẩm định toàn diện FPT.",
            )
        }
    )
    router_node = make_router_node(tier1_invoker=stub)
    state: AgentState = {
        "job_id": "job-1",
        "thread_id": "thread-1",
        "mode": "FULL_REPORT",
        "ticker": "fpt",
        "target_year": 2025,
        "user_query": "Tạo báo cáo thẩm định toàn diện FPT FY2025",
        "retry_count": 2,
        "critic_passed": True,
        "critic_issues": [{"domain": "FA_MATH"}],
    }

    update = await router_node(state)

    assert update["ticker"] == "FPT"
    assert set(update["routed_workers"]) == {"quant_fa", "hybrid_rag", "news", "quant_ta"}
    assert len(update["sub_queries"]) >= 3
    # Per-turn transient audit state must be reset cleanly
    assert update["retry_count"] == 0
    assert update["critic_issues"] == []
    assert update["critic_passed"] is False
    assert update["stage1_passed"] is False


@pytest.mark.unit
async def test_router_copilot_chat_routes_ta_only_and_switches_ticker() -> None:
    """COPILOT_CHAT technical/stop-loss question routes strictly to quant_ta and switches ticker."""
    # Test deterministic heuristic router (tier1_invoker=None) to prove reliable offline routing
    router_node = make_router_node(tier1_invoker=None)
    state: AgentState = {
        "job_id": "job-2",
        "thread_id": "thread-1",
        "mode": "COPILOT_CHAT",
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Nếu giá HPG thủng mây Kumo thì mốc cắt lỗ ATR ở đâu?",
        "messages": [{"role": "user", "content": "Phân tích FPT trước đó"}],
    }

    update = await router_node(state)

    assert update["ticker"] == "HPG"
    assert update["routed_workers"] == ["quant_ta"]
    assert update["messages"] == [{"role": "user", "content": state["user_query"]}]


@pytest.mark.unit
async def test_router_copilot_chat_footnote_query_routes_to_hybrid_rag() -> None:
    """COPILOT_CHAT footnote question routes to hybrid_rag without running TA or News."""
    router_node = make_router_node(tier1_invoker=None)
    state: AgentState = {
        "job_id": "job-3",
        "thread_id": "thread-1",
        "mode": "COPILOT_CHAT",
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Thuyết minh 18 của FPT có khoản vay ngoại tệ nào không?",
    }

    update = await router_node(state)

    assert update["ticker"] == "FPT"
    assert update["routed_workers"] == ["hybrid_rag"]
    assert len(update["sub_queries"]) >= 1


@pytest.mark.unit
async def test_four_parallel_workers_run_concurrently_and_batch_15_news_in_1_call() -> None:
    """All 4 workers execute cleanly in parallel, with News batching 15 headlines in 1 LLM call."""
    news_invoker = _StubInvoker(
        {
            NewsBatchSentiment: NewsBatchSentiment(
                overall_sentiment="POSITIVE",
                sentiment_score=0.72,
                key_catalysts=["Trúng thầu dự án AI Nhật Bản"],
                key_risks=["Áp lực tỷ giá JPY"],
                items=[
                    NewsHeadlineItem(
                        title="Tin số 1 FPT",
                        sentiment="POSITIVE",
                        impact_summary="Tích cực cho tăng trưởng doanh thu.",
                    )
                ],
            )
        }
    )

    async def fake_fa(ticker: str, year: int) -> dict[str, Any]:
        return {"ticker": ticker, "fiscal_year": year, "ratios": {"roe": 0.285}, "red_flags": []}

    async def fake_rag(queries: list[str], ticker: str, year: int) -> list[dict[str, Any]]:
        assert len(queries) >= 1
        return [
            {
                "chunk_id": f"{ticker}_{year}_P034_TBL18",
                "page_number": 34,
                "section_title": "Thuyết minh 18 - Vay ngắn hạn",
                "content_markdown": "| Vay ngắn hạn | 14.210 tỷ |",
                "bbox": [40.0, 120.0, 520.0, 310.0],
                "rerank_score": 0.94,
            }
        ]

    async def fake_news(ticker: str, limit: int) -> list[dict[str, Any]]:
        return [
            {"title": f"Tin số {i} {ticker}", "source": "CafeF", "summary": f"Tóm tắt {i}"}
            for i in range(1, limit + 5)  # More than 15 -> must cap cleanly at 15!
        ]

    async def fake_ta(ticker: str) -> dict[str, Any]:
        return {
            "ticker": ticker,
            "confluence_rating": "HIGH_CONVICTION_SETUP",
            "trade_setup": {"entry_low": 128.0, "entry_high": 130.0, "stop_loss": 122.0},
        }

    deps = WorkerDependencies(
        fa_provider=fake_fa,
        rag_provider=fake_rag,
        news_provider=fake_news,
        ta_provider=fake_ta,
        tier1_invoker=news_invoker,
    )
    workers = make_worker_nodes(deps)
    state: AgentState = {
        "ticker": "FPT",
        "target_year": 2025,
        "user_query": "Thẩm định FPT",
        "sub_queries": ["Thuyết minh 18 vay ngắn hạn FPT"],
    }

    fa_res, rag_res, news_res, ta_res = await asyncio.gather(
        workers["quant_fa"](state),
        workers["hybrid_rag"](state),
        workers["news"](state),
        workers["quant_ta"](state),
    )

    # Disjoint state keys written by each worker
    assert set(fa_res.keys()) == {"fa_metrics", "execution_logs"}
    assert set(rag_res.keys()) == {"retrieved_chunks", "execution_logs"}
    assert set(news_res.keys()) == {"news_sentiment", "execution_logs"}
    assert set(ta_res.keys()) == {"ta_analysis", "execution_logs"}

    assert fa_res["fa_metrics"]["ratios"]["roe"] == pytest.approx(0.285)
    assert rag_res["retrieved_chunks"][0]["chunk_id"] == "FPT_2025_P034_TBL18"
    assert ta_res["ta_analysis"]["confluence_rating"] == "HIGH_CONVICTION_SETUP"
    assert news_res["news_sentiment"]["overall_sentiment"] == "POSITIVE"
    assert news_res["news_sentiment"]["headline_count"] == 15
    assert len(news_invoker.calls) == 1  # Strictly 1 batch call for 15 Vietnamese headlines!


@pytest.mark.unit
async def test_worker_fault_isolation_degrades_gracefully_on_provider_error() -> None:
    """If a worker dependency raises, the worker returns a structured fallback instead of crashing."""

    async def broken_news(ticker: str, limit: int) -> list[dict[str, Any]]:
        raise RuntimeError("CafeF RSS unreachable")

    workers = make_worker_nodes(WorkerDependencies(news_provider=broken_news))
    res = await workers["news"]({"ticker": "HPG", "target_year": 2025})

    assert res["news_sentiment"]["overall_sentiment"] == "NEUTRAL"
    assert res["news_sentiment"]["error_code"] == "RuntimeError"
    assert "CafeF RSS unreachable" not in str(res["execution_logs"])
    assert any("news_worker" in log for log in res["execution_logs"])


@pytest.mark.unit
async def test_router_clears_stale_ground_truth_on_cross_ticker_switch_and_ignores_mua() -> None:
    """Switching ticker in COPILOT_CHAT clears prior ticker's FA/RAG/News/peer state and ignores MUA."""
    router_node = make_router_node(tier1_invoker=None)
    state: AgentState = {
        "mode": "COPILOT_CHAT",
        "ticker": "FPT",
        "peer_ticker": "CMG",
        "target_year": 2025,
        "user_query": "Có nên MUA HPG khi giá vượt mây Kumo không?",
        "fa_metrics": {"ticker": "FPT", "ratios": {"roe": 0.285}},
        "retrieved_chunks": [{"chunk_id": "FPT_2025_P034_TBL18"}],
        "news_sentiment": {"ticker": "FPT", "overall_sentiment": "POSITIVE"},
        "draft_markdown": "Old FPT draft",
    }

    update = await router_node(state)

    assert update["ticker"] == "HPG"  # Ignored uppercase Vietnamese word 'MUA'
    assert update["peer_ticker"] is None  # Did NOT inherit FPT's peer CMG
    assert update["fa_metrics"] == {}
    assert update["ta_analysis"] == {}
    assert update["retrieved_chunks"] == []
    assert update["news_sentiment"] == {}
    assert update["draft_markdown"] == ""


@pytest.mark.unit
async def test_news_worker_preserves_headlines_on_llm_error_and_sanitizes_urls() -> None:
    """When Tier 1 sentiment LLM errors, news_worker keeps fetched headlines and strips bad URLs."""

    class _BrokenInvoker:
        async def ainvoke_structured(
            self, schema: type[SchemaT], *, system_prompt: str, user_prompt: str
        ) -> SchemaT:
            raise TimeoutError("Gemini rate limit")

    async def fake_news(ticker: str, limit: int) -> list[dict[str, Any]]:
        return [
            {"title": "Tin 1", "source": "CafeF", "url": "https://cafef.vn/tin-1.chn"},
            {"title": "Tin 2", "source": "Bad", "url": "javascript:alert(1)"},
        ]

    workers = make_worker_nodes(
        WorkerDependencies(news_provider=fake_news, tier1_invoker=_BrokenInvoker())
    )
    res = await workers["news"]({"ticker": "FPT", "target_year": 2025})

    assert res["news_sentiment"]["headline_count"] == 2
    assert res["news_sentiment"]["overall_sentiment"] == "NEUTRAL"
    assert res["news_sentiment"]["headlines"][0]["url"] == "https://cafef.vn/tin-1.chn"
    assert res["news_sentiment"]["headlines"][1]["url"] == ""
