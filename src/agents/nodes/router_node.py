"""Hybrid Router/Planner node handling both FULL_REPORT forms and multi-turn COPILOT_CHAT."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from src.agents.llm_factory import StructuredInvoker
from src.agents.prompts.router import ROUTER_SYSTEM_PROMPT
from src.agents.state import AgentState, RouterDecision, WorkerName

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
    }
)

_TA_KEYWORDS: tuple[str, ...] = (
    "kỹ thuật",
    "biểu đồ",
    "mây kumo",
    "kumo",
    "ichimoku",
    "vsa",
    "weinstein",
    "chu kỳ",
    "cắt lỗ",
    "stop-loss",
    "stop loss",
    "entry",
    "target",
    "chốt lời",
    "atr",
    "rrg",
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

_RAG_KEYWORDS: tuple[str, ...] = (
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

_NEWS_KEYWORDS: tuple[str, ...] = (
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

_FA_KEYWORDS: tuple[str, ...] = (
    "roe",
    "roa",
    "biên",
    "tỷ số",
    "dòng tiền",
    "fcf",
    "cờ đỏ",
    "đòn bẩy",
    "d/e",
    "ebitda",
    "lợi nhuận",
    "doanh thu",
    "sức khỏe tài chính",
    "cơ bản",
    "vas",
)

_TICKER_RE = re.compile(r"\b([A-Z]{3})\b")


def extract_ticker_from_query(query: str, *, fallback_ticker: str) -> str:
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


def _heuristic_route(state: AgentState) -> RouterDecision:
    """Fast deterministic fallback router used offline or when Tier 1 LLM fails."""
    mode = state.get("mode", "FULL_REPORT")
    query = state.get("user_query", "").strip()
    base_ticker = state.get("ticker", "").strip().upper() or "FPT"
    target_year = int(state.get("target_year", 2025))
    ticker = extract_ticker_from_query(query, fallback_ticker=base_ticker)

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

    low = query.lower()
    selected: list[WorkerName] = []
    if any(kw in low for kw in _FA_KEYWORDS):
        selected.append("quant_fa")
    if any(kw in low for kw in _RAG_KEYWORDS):
        selected.append("hybrid_rag")
    if any(kw in low for kw in _NEWS_KEYWORDS):
        selected.append("news")
    if any(kw in low for kw in _TA_KEYWORDS):
        selected.append("quant_ta")

    if not selected:
        selected = list(ALL_WORKERS)

    sub_queries: list[str] = []
    if "hybrid_rag" in selected:
        sub_queries = [query] if query else _default_full_report_sub_queries(ticker, target_year)

    return RouterDecision(
        ticker=ticker,
        peer_ticker=state.get("peer_ticker"),
        routed_workers=selected,
        sub_queries=sub_queries,
        focus_areas=[query or f"Phân tích {ticker}"],
        reasoning=f"COPILOT_CHAT định tuyến tối ưu tới {selected} cho {ticker}.",
    )


def make_router_node(
    *,
    tier1_invoker: StructuredInvoker | None = None,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the LangGraph Hybrid Router/Planner node."""

    async def router_node(state: AgentState) -> dict[str, Any]:
        mode = state.get("mode", "FULL_REPORT")
        target_year = int(state.get("target_year", 2025))
        user_query = state.get("user_query", "").strip()
        current_ticker = state.get("ticker", "").strip().upper() or "FPT"

        decision: RouterDecision | None = None
        if tier1_invoker is not None:
            recent_history = (state.get("messages") or [])[-6:]
            history_lines = "\n".join(
                f"- {m.get('role', 'user')}: {m.get('content', '')[:300]}" for m in recent_history
            )
            user_prompt = (
                f"Mode: {mode}\n"
                f"Current Ticker: {current_ticker}\n"
                f"Target Fiscal Year: {target_year}\n"
                f"Recent Conversation History:\n{history_lines or '(trống)'}\n\n"
                f"Current User Query: {user_query}"
            )
            try:
                decision = await tier1_invoker.ainvoke_structured(
                    RouterDecision,
                    system_prompt=ROUTER_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            except Exception as exc:
                logger.warning("router_llm_fallback", ticker=current_ticker, error=str(exc))

        if decision is None:
            decision = _heuristic_route(state)

        # Enforce hard invariants for FULL_REPORT mode regardless of LLM variance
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
            sub_queries = [user_query or f"Thuyết minh BCTC {decision.ticker} FY{target_year}"]

        log_entry = (
            f"router: mode={mode} ticker={decision.ticker} "
            f"workers={routed_workers} sub_queries={len(sub_queries)}"
        )
        return {
            "ticker": decision.ticker,
            "peer_ticker": decision.peer_ticker or state.get("peer_ticker"),
            "routed_workers": routed_workers,
            "sub_queries": sub_queries,
            "focus_areas": decision.focus_areas,
            # Reset transient per-turn synthesis/critic fields so multi-turn memory stays clean
            "retry_count": 0,
            "stage1_passed": False,
            "stage1_errors_caught": 0,
            "critic_passed": False,
            "critic_issues": [],
            "messages": [{"role": "user", "content": user_query}] if user_query else [],
            "execution_logs": [log_entry],
        }

    return router_node
