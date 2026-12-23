"""SSE streaming endpoints for Full FA x TA Reports and multi-turn Copilot Chat."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from src.api.dependencies import AppContainer, AuthDep, ContainerDep, RateLimitDep
from src.api.schemas import TICKER_PATH_PATTERN
from src.core.models import AnalysisJob

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["analysis"])

SSE_STREAM_TIMEOUT_SECONDS = 120
GRAPH_RECURSION_LIMIT = 12


class AnalyzeStreamRequest(BaseModel):
    ticker: str = Field(..., pattern=TICKER_PATH_PATTERN)
    target_year: int = Field(default=2025, ge=2015, le=2035)
    peer_ticker: str | None = Field(default=None, pattern=TICKER_PATH_PATTERN)
    user_query: str = Field(
        default="Tạo báo cáo thẩm định toàn diện kết hợp FA chuẩn VAS và TA định lượng.",
        min_length=1,
        max_length=4000,
    )
    thread_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.\-]{1,100}$")

    @field_validator("ticker")
    @classmethod
    def _upper_ticker(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("peer_ticker")
    @classmethod
    def _upper_peer(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class ChatStreamRequest(BaseModel):
    thread_id: str = Field(..., pattern=r"^[A-Za-z0-9_.\-]{1,100}$")
    user_query: str = Field(..., min_length=1, max_length=4000)
    ticker: str | None = Field(default=None, pattern=TICKER_PATH_PATTERN)
    target_year: int = Field(default=2025, ge=2015, le=2035)

    @field_validator("ticker")
    @classmethod
    def _upper_ticker(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


def _sse_event(event: str, payload: dict[str, Any]) -> dict[str, str]:
    return {"event": event, "data": json.dumps(payload, ensure_ascii=False, default=str)}


async def _persist_analysis_job(
    container: AppContainer,
    *,
    job_id: uuid.UUID,
    thread_id: str,
    ticker: str,
    target_year: int,
    mode: Literal["FULL_REPORT", "COPILOT_CHAT"],
    user_query: str,
    status: str,
    final_report: str | None,
    confluence_rating: str | None,
    stage1_errors_caught: int,
    critic_passed: bool | None,
    retry_count: int,
    trace_id: str,
    latency_ms: int,
) -> None:
    try:
        async with container.db.session() as session:
            session.add(
                AnalysisJob(
                    job_id=job_id,
                    thread_id=thread_id[:100],
                    ticker=(ticker or "UNKNOWN")[:10],
                    target_year=target_year,
                    mode=mode,
                    user_query=user_query,
                    status=status[:20],
                    final_report=final_report,
                    confluence_rating=confluence_rating[:40] if confluence_rating else None,
                    stage1_errors_caught=stage1_errors_caught,
                    critic_passed=critic_passed,
                    retry_count=retry_count,
                    trace_id=trace_id[:100],
                    latency_ms=latency_ms,
                    cost_usd=0.0,
                )
            )
    except Exception:
        logger.error("analysis_job_persist_failed", job_id=str(job_id), exc_info=True)


async def _stream_graph_execution(
    *,
    container: AppContainer,
    graph: Any,
    mode: Literal["FULL_REPORT", "COPILOT_CHAT"],
    ticker: str,
    peer_ticker: str | None,
    target_year: int,
    user_query: str,
    thread_id: str,
) -> AsyncIterator[dict[str, str]]:
    job_id = uuid.uuid4()
    trace_id = uuid.uuid4().hex
    started_at = time.perf_counter()

    yield _sse_event(
        "job_started",
        {
            "job_id": str(job_id),
            "thread_id": thread_id,
            "trace_id": trace_id,
            "ticker": ticker,
            "target_year": target_year,
            "mode": mode,
        },
    )

    input_state: dict[str, Any] = {
        "job_id": str(job_id),
        "thread_id": thread_id,
        "mode": mode,
        "target_year": target_year,
        "user_query": user_query,
    }
    if ticker:
        input_state["ticker"] = ticker
    if peer_ticker:
        input_state["peer_ticker"] = peer_ticker

    run_config: dict[str, Any] = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": GRAPH_RECURSION_LIMIT,
    }
    if container.tracer is not None:
        cb = container.tracer.build_langchain_callback(
            job_id=str(job_id),
            ticker=ticker,
            mode=mode,
            trace_id=trace_id,
        )
        if cb is not None:
            run_config["callbacks"] = [cb]

    final_ticker = ticker
    final_draft = ""
    confluence_rating: str | None = None
    critic_passed: bool | None = None
    retry_count = 0
    stage1_errors_caught = 0
    used_citation_ids: list[str] = []

    try:
        async with asyncio.timeout(SSE_STREAM_TIMEOUT_SECONDS):
            async for update_map in graph.astream(
                input_state,
                config=run_config,
                stream_mode="updates",
            ):
                if not isinstance(update_map, dict):
                    continue
                for node_name, node_payload in update_map.items():
                    if not isinstance(node_payload, dict):
                        continue

                    if node_payload.get("ticker"):
                        final_ticker = str(node_payload["ticker"]).upper()[:10]
                    if (
                        isinstance(node_payload.get("draft_markdown"), str)
                        and node_payload["draft_markdown"]
                    ):
                        final_draft = node_payload["draft_markdown"]
                    if isinstance(node_payload.get("used_citation_ids"), list):
                        used_citation_ids = list(node_payload["used_citation_ids"])
                    if isinstance(node_payload.get("retry_count"), int):
                        retry_count = node_payload["retry_count"]
                    if isinstance(node_payload.get("stage1_errors_caught"), int):
                        stage1_errors_caught = node_payload["stage1_errors_caught"]
                    if isinstance(node_payload.get("critic_passed"), bool):
                        critic_passed = node_payload["critic_passed"]

                    ta_data = node_payload.get("ta_analysis")
                    if isinstance(ta_data, dict) and ta_data.get("confluence_rating"):
                        confluence_rating = str(ta_data["confluence_rating"])[:40]

                    if node_name == "critic":
                        yield _sse_event(
                            "critic_audit",
                            {
                                "job_id": str(job_id),
                                "stage1_passed": bool(node_payload.get("stage1_passed", False)),
                                "critic_passed": bool(node_payload.get("critic_passed", False)),
                                "retry_count": retry_count,
                                "stage1_errors_caught": stage1_errors_caught,
                                "issues_count": len(node_payload.get("critic_issues") or []),
                                "critic_issues": node_payload.get("critic_issues") or [],
                            },
                        )
                    else:
                        safe_logs = [
                            str(line)
                            for line in (node_payload.get("execution_logs") or [])
                            if "error_code=" not in str(line)
                        ]
                        yield _sse_event(
                            "node_update",
                            {
                                "job_id": str(job_id),
                                "node": node_name,
                                "ticker": final_ticker,
                                "execution_logs": safe_logs,
                            },
                        )

        latency_ms = int((time.perf_counter() - started_at) * 1000)
        await _persist_analysis_job(
            container,
            job_id=job_id,
            thread_id=thread_id,
            ticker=final_ticker or "UNKNOWN",
            target_year=target_year,
            mode=mode,
            user_query=user_query,
            status="COMPLETED",
            final_report=final_draft,
            confluence_rating=confluence_rating,
            stage1_errors_caught=stage1_errors_caught,
            critic_passed=critic_passed,
            retry_count=retry_count,
            trace_id=trace_id,
            latency_ms=latency_ms,
        )

        if container.tracer is not None:
            await asyncio.to_thread(
                container.tracer.record_analysis_scores,
                trace_id=trace_id,
                critic_first_pass=bool(critic_passed and retry_count == 0),
                stage1_caught_math_error=stage1_errors_caught,
            )

        yield _sse_event(
            "final_report",
            {
                "job_id": str(job_id),
                "thread_id": thread_id,
                "trace_id": trace_id,
                "ticker": final_ticker,
                "mode": mode,
                "draft_markdown": final_draft,
                "confluence_rating": confluence_rating,
                "critic_passed": bool(critic_passed),
                "retry_count": retry_count,
                "stage1_errors_caught": stage1_errors_caught,
                "used_citation_ids": used_citation_ids,
                "latency_ms": latency_ms,
            },
        )
    except Exception:
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        logger.error("sse_analysis_stream_failed", job_id=str(job_id), exc_info=True)
        await _persist_analysis_job(
            container,
            job_id=job_id,
            thread_id=thread_id,
            ticker=final_ticker or "UNKNOWN",
            target_year=target_year,
            mode=mode,
            user_query=user_query,
            status="FAILED",
            final_report=None,
            confluence_rating=confluence_rating,
            stage1_errors_caught=stage1_errors_caught,
            critic_passed=False,
            retry_count=retry_count,
            trace_id=trace_id,
            latency_ms=latency_ms,
        )
        yield _sse_event(
            "error",
            {
                "job_id": str(job_id),
                "code": "ANALYSIS_STREAM_FAILED",
                "message": "Analysis workflow encountered an internal error. Please retry.",
            },
        )


@router.post("/analyze/stream")
async def stream_full_analysis(
    payload: AnalyzeStreamRequest,
    container: ContainerDep,
    _auth: AuthDep,
    _rl: RateLimitDep,
) -> EventSourceResponse:
    """Stream a full 4-worker FA x TA institutional due diligence report over SSE."""
    if container.graph is None:
        raise HTTPException(
            status_code=503,
            detail="Analysis orchestrator is not initialized on this server.",
        )

    thread_id = payload.thread_id or f"report-{uuid.uuid4().hex}"
    return EventSourceResponse(
        _stream_graph_execution(
            container=container,
            graph=container.graph,
            mode="FULL_REPORT",
            ticker=payload.ticker,
            peer_ticker=payload.peer_ticker,
            target_year=payload.target_year,
            user_query=payload.user_query,
            thread_id=thread_id,
        )
    )


@router.post("/chat/stream")
async def stream_copilot_chat(
    payload: ChatStreamRequest,
    container: ContainerDep,
    _auth: AuthDep,
    _rl: RateLimitDep,
) -> EventSourceResponse:
    """Stream a stateful multi-turn Copilot Chat response bound to `thread_id` over SSE."""
    if container.graph is None:
        raise HTTPException(
            status_code=503,
            detail="Analysis orchestrator is not initialized on this server.",
        )

    return EventSourceResponse(
        _stream_graph_execution(
            container=container,
            graph=container.graph,
            mode="COPILOT_CHAT",
            ticker=payload.ticker or "",
            peer_ticker=None,
            target_year=payload.target_year,
            user_query=payload.user_query,
            thread_id=payload.thread_id,
        )
    )
