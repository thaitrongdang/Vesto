"""Stateful cyclic LangGraph workflow with Parallel Fan-Out, RetryPolicy, and AsyncPostgresSaver."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

import structlog
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy, Send
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from src.agents.llm_factory import StructuredInvoker, build_retry_policy
from src.agents.nodes.critic_node import make_critic_node
from src.agents.nodes.router_node import ALL_WORKERS, make_router_node
from src.agents.nodes.synthesizer_node import make_synthesizer_node
from src.agents.nodes.workers import WorkerDependencies, make_worker_nodes
from src.agents.prompts.context import strip_invalid_citations
from src.agents.state import DEFAULT_TARGET_YEAR, AgentState
from src.agents.verifier import build_allowed_citation_ids

logger = structlog.get_logger(__name__)

UNVERIFIED_BANNER_VI = (
    "> ⚠️ **CẢNH BÁO KIỂM TOÁN (CHƯA ĐẠT XÁC MINH 2-STAGE CRITIC):** "
    "Báo cáo dưới đây đã chạm giới hạn số lượt tự sửa lỗi mà vẫn còn điểm chưa khớp "
    "kiểm toán tự động. Các thẻ trích dẫn chưa xác minh đã được gỡ bỏ — vui lòng đối chiếu "
    "trực tiếp số liệu gốc từ BCTC và biểu đồ trước khi tham khảo.\n\n"
)


def normalize_psycopg_url(database_url: str) -> str:
    """Convert SQLAlchemy/Neon URLs into psycopg3-compatible PostgreSQL connection strings."""
    cleaned = database_url.strip()
    if cleaned.startswith("postgresql+asyncpg://"):
        cleaned = "postgresql://" + cleaned[len("postgresql+asyncpg://") :]
    elif cleaned.startswith("postgresql+psycopg://"):
        cleaned = "postgresql://" + cleaned[len("postgresql+psycopg://") :]
    elif cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]

    # asyncpg uses ?ssl=require whereas psycopg3 expects ?sslmode=require
    cleaned = cleaned.replace("?ssl=require", "?sslmode=require").replace(
        "&ssl=require", "&sslmode=require"
    )
    return cleaned


@asynccontextmanager
async def create_checkpointer(database_url: str) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    """Yield pooled AsyncPostgresSaver (Neon/Postgres safe) or MemorySaver for SQLite/offline."""
    cleaned = database_url.strip()
    if not cleaned or cleaned.startswith("sqlite"):
        yield MemorySaver()
        return

    # psycopg3 async cannot run on Windows ProactorEventLoop; fail fast to MemorySaver locally
    if sys.platform == "win32" and type(asyncio.get_running_loop()).__name__ == "ProactorEventLoop":
        logger.warning(
            "checkpointer_fallback_windows_proactor",
            hint="Use SelectorEventLoop on Windows or Linux/Docker for AsyncPostgresSaver.",
        )
        yield MemorySaver()
        return

    conn_string = normalize_psycopg_url(cleaned)
    pool: AsyncConnectionPool[AsyncConnection[dict[str, Any]]] = AsyncConnectionPool(
        conninfo=conn_string,
        min_size=1,
        max_size=10,
        open=False,
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    async with pool:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        yield saver


def build_vesto_graph(
    *,
    worker_deps: WorkerDependencies,
    synthesizer_invoker: StructuredInvoker,
    router_invoker: StructuredInvoker | None = None,
    critic_invoker: StructuredInvoker | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    retry_policy: RetryPolicy | None = None,
    max_retries: int = 2,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """Compile Vesto's Hybrid Multi-Agent cyclic StateGraph with 2-Stage Critic self-correction."""
    effective_retry = retry_policy or build_retry_policy()
    allowed_retries = max(0, max_retries)

    router_node = make_router_node(tier1_invoker=router_invoker)
    workers = make_worker_nodes(worker_deps)
    synthesizer_node = make_synthesizer_node(tier2_invoker=synthesizer_invoker)
    critic_node = make_critic_node(tier2_invoker=critic_invoker)

    async def finalize_node(state: AgentState) -> dict[str, Any]:
        raw_draft = (state.get("draft_markdown") or "").strip()
        passed = bool(state.get("critic_passed", False))
        retries_used = int(state.get("retry_count") or 0)
        s1_caught = int(state.get("stage1_errors_caught") or 0)

        if passed:
            return {
                "messages": [{"role": "assistant", "content": raw_draft}] if raw_draft else [],
                "execution_logs": [
                    f"finalize: status=VERIFIED retries={retries_used} stage1_caught={s1_caught}"
                ],
            }

        # Unverified fallback: strip unverified [CITE:...] tags, add warning banner,
        # and avoid polluting persistent chat memory with raw unverified claims.
        allowed_cites = build_allowed_citation_ids(state)
        sanitized_draft = strip_invalid_citations(raw_draft, allowed_cites)
        flagged_draft = f"{UNVERIFIED_BANNER_VI}{sanitized_draft}"
        ticker = (state.get("ticker") or "").strip().upper()
        safe_memory_msg = (
            f"[CHƯA XÁC MINH] Phiên phân tích {ticker} chạm giới hạn {retries_used} lượt sửa "
            "nên không lưu nội dung chưa kiểm toán vào bộ nhớ hội thoại."
        )
        return {
            "draft_markdown": flagged_draft,
            "messages": [{"role": "assistant", "content": safe_memory_msg}],
            "execution_logs": [
                f"finalize: status=MAX_RETRIES_REACHED retries={retries_used} "
                f"stage1_caught={s1_caught}"
            ],
        }

    def fan_out_workers(state: AgentState) -> list[Send]:
        selected = state.get("routed_workers") or list(ALL_WORKERS)
        # Send only the lean fields workers actually read (avoid 4x full-state checkpoint bloat)
        lean_payload: dict[str, Any] = {
            "ticker": (state.get("ticker") or "").strip().upper(),
            "target_year": int(state.get("target_year") or DEFAULT_TARGET_YEAR),
            "sub_queries": list(state.get("sub_queries") or []),
            "user_query": state.get("user_query") or "",
        }
        return [Send(worker_name, lean_payload) for worker_name in selected]

    def route_after_critic(state: AgentState) -> Literal["synthesizer", "finalize"]:
        if state.get("critic_passed", False):
            return "finalize"
        if int(state.get("retry_count") or 0) >= allowed_retries:
            return "finalize"
        return "synthesizer"

    builder: StateGraph[AgentState] = StateGraph(AgentState)

    builder.add_node("router", router_node, retry_policy=effective_retry)
    for worker_name, worker_fn in workers.items():
        builder.add_node(worker_name, worker_fn, retry_policy=effective_retry)
    builder.add_node("synthesizer", synthesizer_node, retry_policy=effective_retry)
    builder.add_node("critic", critic_node, retry_policy=effective_retry)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        fan_out_workers,
        list(ALL_WORKERS),
    )
    for worker_name in ALL_WORKERS:
        builder.add_edge(worker_name, "synthesizer")

    builder.add_edge("synthesizer", "critic")
    builder.add_conditional_edges(
        "critic",
        route_after_critic,
        {"synthesizer": "synthesizer", "finalize": "finalize"},
    )
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)
