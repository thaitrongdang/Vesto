"""Four parallel fault-isolated worker nodes (Quant FA, Hybrid RAG, News Batch, Quant TA)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.router import NEWS_BATCH_SYSTEM_PROMPT
from src.agents.state import (
    DEFAULT_TARGET_YEAR,
    AgentState,
    GraphNode,
    NewsBatchSentiment,
    WorkerName,
)

logger = structlog.get_logger(__name__)

MAX_NEWS_HEADLINES = 15

FAProviderFn = Callable[[str, int], Awaitable[dict[str, Any]]]
RAGProviderFn = Callable[[list[str], str, int], Awaitable[list[dict[str, Any]]]]
NewsProviderFn = Callable[[str, int], Awaitable[list[dict[str, Any]]]]
TAProviderFn = Callable[[str], Awaitable[dict[str, Any]]]


def _sanitize_http_url(raw_url: Any) -> str:
    """Permit only explicit http(s) URLs from external RSS feeds."""
    text = str(raw_url or "").strip()
    if text.startswith(("https://", "http://")):
        return text
    return ""


@dataclass(slots=True)
class WorkerDependencies:
    """Injectable async dependencies for Vesto's 4 parallel analytical workers."""

    fa_provider: FAProviderFn | None = None
    rag_provider: RAGProviderFn | None = None
    news_provider: NewsProviderFn | None = None
    ta_provider: TAProviderFn | None = None
    tier1_invoker: StructuredInvoker | None = None


def make_worker_nodes(deps: WorkerDependencies) -> dict[WorkerName, GraphNode]:
    """Build all 4 parallel worker callables writing strictly disjoint AgentState keys."""

    async def quant_fa_worker(state: AgentState) -> dict[str, Any]:
        ticker = (state.get("ticker") or "").strip().upper()
        year_raw = state.get("target_year")
        year = int(year_raw) if year_raw is not None else DEFAULT_TARGET_YEAR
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
            err_code = type(exc).__name__
            logger.warning("quant_fa_worker_failed", ticker=ticker, year=year, exc_info=True)
            return {
                "fa_metrics": {
                    "ticker": ticker,
                    "fiscal_year": year,
                    "error_code": err_code,
                    "is_supported": False,
                },
                "execution_logs": [f"quant_fa_worker: error_code={err_code}"],
            }

    async def hybrid_rag_worker(state: AgentState) -> dict[str, Any]:
        ticker = (state.get("ticker") or "").strip().upper()
        year_raw = state.get("target_year")
        year = int(year_raw) if year_raw is not None else DEFAULT_TARGET_YEAR
        raw_queries = [q.strip() for q in (state.get("sub_queries") or []) if q and q.strip()]
        fallback_q = (
            state.get("user_query") or ""
        ).strip() or f"Thuyết minh BCTC {ticker} FY{year}"
        queries = raw_queries or [fallback_q]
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
            err_code = type(exc).__name__
            logger.warning("hybrid_rag_worker_failed", ticker=ticker, year=year, exc_info=True)
            return {
                "retrieved_chunks": [],
                "execution_logs": [f"hybrid_rag_worker: error_code={err_code}"],
            }

    async def news_worker(state: AgentState) -> dict[str, Any]:
        ticker = (state.get("ticker") or "").strip().upper()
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
        except Exception as exc:
            err_code = type(exc).__name__
            logger.warning("news_worker_fetch_failed", ticker=ticker, exc_info=True)
            return {
                "news_sentiment": {
                    "ticker": ticker,
                    "overall_sentiment": "NEUTRAL",
                    "sentiment_score": 0.0,
                    "headline_count": 0,
                    "key_catalysts": [],
                    "key_risks": [],
                    "items": [],
                    "error_code": err_code,
                },
                "execution_logs": [f"news_worker: error_code={err_code}"],
            }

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

        sanitized_headlines = [
            {
                "title": str(art.get("title", "")).strip()[:300],
                "source": str(art.get("source", "VN")).strip()[:60],
                "url": _sanitize_http_url(art.get("url")),
            }
            for art in capped
        ]

        # Isolate Tier 1 sentiment call so an LLM hiccup still preserves fetched headlines
        llm_fallback_note = ""
        if deps.tier1_invoker is not None:
            formatted = "\n".join(
                f"{idx}. [{art.get('source', 'VN')}] {str(art.get('title', ''))[:300]} — "
                f"{str(art.get('summary') or '')[:180]}"
                for idx, art in enumerate(capped, start=1)
            )
            user_prompt = (
                f"Mã cổ phiếu: {ticker}\n"
                f'<news_headlines count="{len(capped)}">\n{formatted}\n</news_headlines>'
            )
            try:
                batch_result = await deps.tier1_invoker.ainvoke_structured(
                    NewsBatchSentiment,
                    system_prompt=NEWS_BATCH_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            except Exception as exc:
                llm_fallback_note = f" (sentiment_fallback={type(exc).__name__})"
                logger.warning("news_worker_sentiment_fallback", ticker=ticker, exc_info=True)
                batch_result = NewsBatchSentiment(overall_sentiment="NEUTRAL", sentiment_score=0.0)
        else:
            batch_result = NewsBatchSentiment(overall_sentiment="NEUTRAL", sentiment_score=0.0)

        payload = batch_result.model_dump(mode="json")
        payload["ticker"] = ticker
        payload["headline_count"] = len(capped)
        payload["headlines"] = sanitized_headlines
        return {
            "news_sentiment": payload,
            "execution_logs": [
                f"news_worker: {ticker} scored {len(capped)} headlines "
                f"({batch_result.overall_sentiment}, score={batch_result.sentiment_score}){llm_fallback_note}"
            ],
        }

    async def quant_ta_worker(state: AgentState) -> dict[str, Any]:
        ticker = (state.get("ticker") or "").strip().upper()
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
            err_code = type(exc).__name__
            logger.warning("quant_ta_worker_failed", ticker=ticker, exc_info=True)
            return {
                "ta_analysis": {"ticker": ticker, "error_code": err_code},
                "execution_logs": [f"quant_ta_worker: error_code={err_code}"],
            }

    return {
        "quant_fa": quant_fa_worker,
        "hybrid_rag": hybrid_rag_worker,
        "news": news_worker,
        "quant_ta": quant_ta_worker,
    }
