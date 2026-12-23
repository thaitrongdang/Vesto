"""Four parallel fault-isolated worker nodes (Quant FA, Hybrid RAG, News Batch, Quant TA)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.router import NEWS_BATCH_SYSTEM_PROMPT
from src.agents.state import AgentState, NewsBatchSentiment, WorkerName

logger = structlog.get_logger(__name__)

MAX_NEWS_HEADLINES = 15

FAProviderFn = Callable[[str, int], Awaitable[dict[str, Any]]]
RAGProviderFn = Callable[[list[str], str, int], Awaitable[list[dict[str, Any]]]]
NewsProviderFn = Callable[[str, int], Awaitable[list[dict[str, Any]]]]
TAProviderFn = Callable[[str], Awaitable[dict[str, Any]]]
WorkerNodeFn = Callable[[AgentState], Awaitable[dict[str, Any]]]


@dataclass(slots=True)
class WorkerDependencies:
    """Injectable async dependencies for Vesto's 4 parallel analytical workers."""

    fa_provider: FAProviderFn | None = None
    rag_provider: RAGProviderFn | None = None
    news_provider: NewsProviderFn | None = None
    ta_provider: TAProviderFn | None = None
    tier1_invoker: StructuredInvoker | None = None


def make_worker_nodes(deps: WorkerDependencies) -> dict[WorkerName, WorkerNodeFn]:
    """Build all 4 parallel worker callables writing strictly disjoint AgentState keys."""

    async def quant_fa_worker(state: AgentState) -> dict[str, Any]:
        ticker = state.get("ticker", "").strip().upper()
        year = int(state.get("target_year", 2025))
        if deps.fa_provider is None:
            return {
                "fa_metrics": {
                    "ticker": ticker,
                    "fiscal_year": year,
                    "ratios": {},
                    "red_flags": [],
                },
                "execution_logs": [f"quant_fa_worker: skipped (no provider) for {ticker}"],
            }
        try:
            fa_metrics = await deps.fa_provider(ticker, year)
            ratio_count = len(fa_metrics.get("ratios") or {})
            flag_count = len(fa_metrics.get("red_flags") or [])
            return {
                "fa_metrics": fa_metrics,
                "execution_logs": [
                    f"quant_fa_worker: {ticker} FY{year} loaded ({ratio_count} ratios, {flag_count} red_flags)"
                ],
            }
        except Exception as exc:
            logger.warning("quant_fa_worker_failed", ticker=ticker, year=year, error=str(exc))
            return {
                "fa_metrics": {"ticker": ticker, "fiscal_year": year, "error": str(exc)},
                "execution_logs": [f"quant_fa_worker: error={exc}"],
            }

    async def hybrid_rag_worker(state: AgentState) -> dict[str, Any]:
        ticker = state.get("ticker", "").strip().upper()
        year = int(state.get("target_year", 2025))
        queries = state.get("sub_queries") or [
            state.get("user_query", f"Thuyết minh BCTC {ticker} FY{year}")
        ]
        if deps.rag_provider is None:
            return {
                "retrieved_chunks": [],
                "execution_logs": [f"hybrid_rag_worker: skipped (no provider) for {ticker}"],
            }
        try:
            chunks = await deps.rag_provider(queries, ticker, year)
            return {
                "retrieved_chunks": chunks,
                "execution_logs": [
                    f"hybrid_rag_worker: {ticker} FY{year} retrieved {len(chunks)} verified chunks"
                ],
            }
        except Exception as exc:
            logger.warning("hybrid_rag_worker_failed", ticker=ticker, year=year, error=str(exc))
            return {
                "retrieved_chunks": [],
                "execution_logs": [f"hybrid_rag_worker: error={exc}"],
            }

    async def news_worker(state: AgentState) -> dict[str, Any]:
        ticker = state.get("ticker", "").strip().upper()
        if deps.news_provider is None:
            return {
                "news_sentiment": {
                    "ticker": ticker,
                    "overall_sentiment": "NEUTRAL",
                    "sentiment_score": 0.0,
                    "headline_count": 0,
                    "key_catalysts": [],
                    "key_risks": [],
                    "items": [],
                },
                "execution_logs": [f"news_worker: skipped (no provider) for {ticker}"],
            }

        try:
            raw_articles = await deps.news_provider(ticker, MAX_NEWS_HEADLINES)
            capped = raw_articles[:MAX_NEWS_HEADLINES]
            if not capped:
                return {
                    "news_sentiment": {
                        "ticker": ticker,
                        "overall_sentiment": "NEUTRAL",
                        "sentiment_score": 0.0,
                        "headline_count": 0,
                        "key_catalysts": [],
                        "key_risks": [],
                        "items": [],
                    },
                    "execution_logs": [f"news_worker: 0 recent headlines for {ticker}"],
                }

            batch_result: NewsBatchSentiment
            if deps.tier1_invoker is not None:
                formatted = "\n".join(
                    f"{idx}. [{art.get('source', 'VN')}] {art.get('title', '')} — "
                    f"{str(art.get('summary') or '')[:180]}"
                    for idx, art in enumerate(capped, start=1)
                )
                user_prompt = (
                    f"Mã cổ phiếu: {ticker}\nTổng số tin ({len(capped)} tin gần nhất):\n{formatted}"
                )
                batch_result = await deps.tier1_invoker.ainvoke_structured(
                    NewsBatchSentiment,
                    system_prompt=NEWS_BATCH_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            else:
                batch_result = NewsBatchSentiment(
                    overall_sentiment="NEUTRAL",
                    sentiment_score=0.0,
                )

            payload = batch_result.model_dump(mode="json")
            payload["ticker"] = ticker
            payload["headline_count"] = len(capped)
            payload["headlines"] = [
                {
                    "title": art.get("title", ""),
                    "source": art.get("source", ""),
                    "url": art.get("url", ""),
                }
                for art in capped
            ]
            return {
                "news_sentiment": payload,
                "execution_logs": [
                    f"news_worker: {ticker} scored {len(capped)} headlines "
                    f"({batch_result.overall_sentiment}, score={batch_result.sentiment_score})"
                ],
            }
        except Exception as exc:
            logger.warning("news_worker_failed", ticker=ticker, error=str(exc))
            return {
                "news_sentiment": {
                    "ticker": ticker,
                    "overall_sentiment": "NEUTRAL",
                    "sentiment_score": 0.0,
                    "headline_count": 0,
                    "key_catalysts": [],
                    "key_risks": [],
                    "items": [],
                    "error": str(exc),
                },
                "execution_logs": [f"news_worker: error={exc}"],
            }

    async def quant_ta_worker(state: AgentState) -> dict[str, Any]:
        ticker = state.get("ticker", "").strip().upper()
        if deps.ta_provider is None:
            return {
                "ta_analysis": {"ticker": ticker},
                "execution_logs": [f"quant_ta_worker: skipped (no provider) for {ticker}"],
            }
        try:
            ta_report = await deps.ta_provider(ticker)
            rating = ta_report.get("confluence_rating", "UNKNOWN")
            return {
                "ta_analysis": ta_report,
                "execution_logs": [f"quant_ta_worker: {ticker} confluence={rating}"],
            }
        except Exception as exc:
            logger.warning("quant_ta_worker_failed", ticker=ticker, error=str(exc))
            return {
                "ta_analysis": {"ticker": ticker, "error": str(exc)},
                "execution_logs": [f"quant_ta_worker: error={exc}"],
            }

    return {
        "quant_fa": quant_fa_worker,
        "hybrid_rag": hybrid_rag_worker,
        "news": news_worker,
        "quant_ta": quant_ta_worker,
    }
