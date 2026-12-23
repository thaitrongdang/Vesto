"""Hybrid Router/Planner node handling both FULL_REPORT forms and multi-turn COPILOT_CHAT."""

from __future__ import annotations

import re
from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.context import format_recent_messages, sanitize_user_query
from src.agents.prompts.router import ROUTER_SYSTEM_PROMPT
from src.agents.state import DEFAULT_TARGET_YEAR, AgentState, GraphNode, RouterDecision, WorkerName

logger = structlog.get_logger(__name__)

ALL_WORKERS: list[WorkerName] = ["quant_fa", "hybrid_rag", "news", "quant_ta"]

_ACRONYM_BLACKLIST: frozenset[str] = frozenset(
    {
        "VND",
        "USD",
        "JPY",
        "EUR",
        "ROE",
        "ROA",
        "FCF",
        "OCF",
        "VAS",
        "ICB",
        "RRG",
        "ATR",
        "VSA",
        "EPS",
        "LLM",
        "RAG",
        "PDF",
        "CFO",
        "CEO",
        "BOD",
        "GDP",
        "CPI",
        "FED",
        "HNX",
        "YOY",
        "QOQ",
        "YTD",
        "TTM",
        "BPS",
        "NIM",
        "CIR",
        "NPL",
        "LLR",
        "LDR",
        "RSI",
        "EMA",
        "SMA",
        "PBT",
        "PAT",
        "NAV",
        "IPO",
        "ETF",
        "API",
        "SSE",
        "MUA",
        "BAN",
        "BUY",
        "MAX",
        "MIN",
        "TOP",
        "FDI",
        "ESG",
    }
)

_TA_PHRASES: tuple[str, ...] = (
    "kỹ thuật",
    "biểu đồ",
    "mây kumo",
    "kumo",
    "ichimoku",
    "weinstein",
    "chu kỳ",
    "cắt lỗ",
    "stop-loss",
    "stop loss",
    "entry",
    "target",
    "chốt lời",
    "breakout",
    "kijun",
    "tenkan",
    "pivot",
    "điểm mua",
    "điểm bán",
    "r:r",
    "pocket pivot",
    "upthrust",
)
_TA_WORD_RE = re.compile(r"\b(?:atr|vsa|rrg|ta)\b", re.IGNORECASE)

_RAG_PHRASES: tuple[str, ...] = (
    "thuyết minh",
    "bctc",
    "báo cáo tài chính",
    "kiểm toán",
    "vay",
    "trái phiếu",
    "kiện tụng",
    "tranh chấp",
    "bên liên quan",
    "thế chấp",
    "cầm cố",
    "ngoại tệ",
    "tài sản đảm bảo",
    "dự phòng",
    "hàng tồn kho",
    "phải thu",
)

_NEWS_PHRASES: tuple[str, ...] = (
    "tin tức",
    "sự kiện",
    "cổ tức",
    "đhcđ",
    "đại hội",
    "cafef",
    "vietstock",
    "tin mới",
    "tâm lý",
    "hợp đồng mới",
)

_FA_PHRASES: tuple[str, ...] = (
    "biên",
    "tỷ số",
    "dòng tiền",
    "cờ đỏ",
    "đòn bẩy",
    "d/e",
    "ebitda",
    "lợi nhuận",
    "doanh thu",
    "sức khỏe tài chính",
    "cơ bản",
)
_FA_WORD_RE = re.compile(r"\b(?:roe|roa|fcf|vas|fa)\b", re.IGNORECASE)

_TICKER_RE = re.compile(r"\b([A-Z]{3})\b")


def extract_ticker_from_query(query: str, *, fallback_ticker: str = "") -> str:
    """Extract an explicit 3-letter Vietnamese stock ticker from user_query if present."""
    for match in _TICKER_RE.finditer(query):
        candidate = match.group(1)
        if candidate not in _ACRONYM_BLACKLIST:
            return candidate
    return fallback_ticker.strip().upper()


def _default_full_report_sub_queries(ticker: str, year: int) -> list[str]:
    return [
        f"Thuyết minh cơ cấu vay ngắn hạn, dài hạn và trái phiếu của {ticker} năm {year}",
        f"Chi tiết doanh thu theo mảng kinh doanh và biên lợi nhuận gộp {ticker} năm {year}",
        f"Thuyết minh khoản phải thu khó đòi, hàng tồn kho, nợ tiềm tàng và giao dịch bên liên quan {ticker} năm {year}",
    ]


def _heuristic_route(state: AgentState, *, safe_query: str, target_year: int) -> RouterDecision:
    """Fast deterministic fallback router used offline or when Tier 1 LLM fails."""
    mode = state.get("mode") or "FULL_REPORT"
    base_ticker = (state.get("ticker") or "").strip().upper()
    ticker = extract_ticker_from_query(safe_query, fallback_ticker=base_ticker)
    if not ticker:
        raise ValueError("Ticker is required: specify `ticker` or mention a valid 3-letter symbol.")

    if mode == "FULL_REPORT":
        return RouterDecision(
            ticker=ticker,
            peer_ticker=state.get("peer_ticker"),
            routed_workers=list(ALL_WORKERS),
            sub_queries=_default_full_report_sub_queries(ticker, target_year),
            focus_areas=[
                "Chất lượng lợi nhuận & dòng tiền VAS",
                "Rủi ro ẩn trong Thuyết minh BCTC",
                "Cấu trúc kỹ thuật RRG/Weinstein/Ichimoku/VSA & Quản trị rủi ro ATR",
            ],
            reasoning=f"Chế độ FULL_REPORT: kích hoạt đồng thời đủ 4 workers cho {ticker} FY{target_year}.",
        )

    low = safe_query.lower()
    selected: list[WorkerName] = []
    if any(kw in low for kw in _FA_PHRASES) or _FA_WORD_RE.search(low):
        selected.append("quant_fa")
    if any(kw in low for kw in _RAG_PHRASES):
        selected.append("hybrid_rag")
    if any(kw in low for kw in _NEWS_PHRASES):
        selected.append("news")
    if any(kw in low for kw in _TA_PHRASES) or _TA_WORD_RE.search(low):
        selected.append("quant_ta")

    if not selected:
        selected = list(ALL_WORKERS)

    sub_queries: list[str] = []
    if "hybrid_rag" in selected:
        sub_queries = (
            [safe_query] if safe_query else _default_full_report_sub_queries(ticker, target_year)
        )

    return RouterDecision(
        ticker=ticker,
        peer_ticker=None if ticker != base_ticker else state.get("peer_ticker"),
        routed_workers=selected,
        sub_queries=sub_queries,
        focus_areas=[safe_query or f"Phân tích {ticker}"],
        reasoning=f"COPILOT_CHAT định tuyến tối ưu tới {selected} cho {ticker}.",
    )


def make_router_node(
    *,
    tier1_invoker: StructuredInvoker | None = None,
) -> GraphNode:
    """Create the LangGraph Hybrid Router/Planner node with strict cross-turn state isolation."""

    async def router_node(state: AgentState) -> dict[str, Any]:
        mode = state.get("mode") or "FULL_REPORT"
        prev_year_raw = state.get("target_year")
        target_year = int(prev_year_raw) if prev_year_raw is not None else DEFAULT_TARGET_YEAR
        safe_query = sanitize_user_query(state.get("user_query"))
        prev_ticker = (state.get("ticker") or "").strip().upper()

        decision: RouterDecision | None = None
        if tier1_invoker is not None:
            history_xml = format_recent_messages(state.get("messages"))
            user_prompt = (
                f"Mode: {mode}\n"
                f"Current Ticker: {prev_ticker or '(chưa chọn)'}\n"
                f"Target Fiscal Year: {target_year}\n"
                f"<conversation_history>\n{history_xml}\n</conversation_history>\n\n"
                f"<user_query>\n{safe_query}\n</user_query>"
            )
            try:
                decision = await tier1_invoker.ainvoke_structured(
                    RouterDecision,
                    system_prompt=ROUTER_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            except Exception:
                logger.warning("router_llm_fallback", ticker=prev_ticker, exc_info=True)

        if decision is None:
            decision = _heuristic_route(state, safe_query=safe_query, target_year=target_year)

        routed_workers = list(dict.fromkeys(decision.routed_workers))
        sub_queries = [q.strip() for q in decision.sub_queries if q.strip()]
        if mode == "FULL_REPORT":
            routed_workers = list(ALL_WORKERS)
            defaults = _default_full_report_sub_queries(decision.ticker, target_year)
            for fallback_q in defaults:
                if len(sub_queries) >= 3:
                    break
                if fallback_q not in sub_queries:
                    sub_queries.append(fallback_q)
        elif "hybrid_rag" in routed_workers and not sub_queries:
            sub_queries = [safe_query or f"Thuyết minh BCTC {decision.ticker} FY{target_year}"]

        # Detect cross-ticker or cross-year context switch to prevent stale ground-truth leakage
        ticker_changed = bool(prev_ticker and decision.ticker != prev_ticker)
        prior_fa_year = (state.get("fa_metrics") or {}).get("fiscal_year")
        year_changed = prior_fa_year is not None and int(prior_fa_year) != target_year

        resolved_peer = (
            decision.peer_ticker
            if ticker_changed
            else (decision.peer_ticker or state.get("peer_ticker"))
        )

        update: dict[str, Any] = {
            "ticker": decision.ticker,
            "peer_ticker": resolved_peer,
            "target_year": target_year,
            "user_query": safe_query,
            "routed_workers": routed_workers,
            "sub_queries": sub_queries,
            "focus_areas": decision.focus_areas,
            # Always clear per-turn synthesis & critic artifacts so stale drafts never bleed
            "draft_markdown": "",
            "claimed_fa_metrics": [],
            "claimed_ta_setup": None,
            "used_citation_ids": [],
            "retry_count": 0,
            "stage1_passed": False,
            "stage1_errors_caught": 0,
            "critic_passed": False,
            "critic_issues": [],
            "messages": [{"role": "user", "content": safe_query}] if safe_query else [],
            "execution_logs": [
                f"router: mode={mode} ticker={decision.ticker} "
                f"ticker_changed={ticker_changed} workers={routed_workers} sub_queries={len(sub_queries)}"
            ],
        }

        if ticker_changed:
            update["fa_metrics"] = {}
            update["ta_analysis"] = {}
            update["retrieved_chunks"] = []
            update["news_sentiment"] = {}
        elif year_changed:
            update["fa_metrics"] = {}
            update["retrieved_chunks"] = []

        return update

    return router_node
