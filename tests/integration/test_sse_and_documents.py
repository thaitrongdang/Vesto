"""Integration & security abuse-case tests for SSE streaming, Click-to-Verify & PDF upload (T27)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import fakeredis.aioredis
import httpx
import pymupdf
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from src.api.dependencies import AppContainer
from src.api.main import create_app
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.models import AnalysisJob, Base, FilingChunk
from src.core.tracing import VestoTracer


class _FakeLangGraphStream:
    """Deterministic fake compiled graph emitting realistic LangGraph `stream_mode='updates'`."""

    async def astream(
        self,
        input_state: dict[str, Any],
        *,
        config: dict[str, Any] | None = None,
        stream_mode: str = "updates",
    ) -> AsyncIterator[dict[str, Any]]:
        del config, stream_mode
        ticker = str(input_state.get("ticker") or "FPT").upper()
        yield {
            "router": {
                "ticker": ticker,
                "routed_workers": ["quant_fa", "hybrid_rag", "news", "quant_ta"],
                "execution_logs": [f"router: ticker={ticker}"],
            }
        }
        yield {
            "quant_ta": {
                "ta_analysis": {"confluence_rating": "HIGH_CONVICTION_SETUP"},
                "execution_logs": [f"quant_ta_worker: {ticker} confluence=HIGH_CONVICTION_SETUP"],
            }
        }
        yield {
            "synthesizer": {
                "draft_markdown": f"Báo cáo thẩm định {ticker} đạt chuẩn [CITE:FA_VAS].",
                "used_citation_ids": ["FA_VAS"],
                "retry_count": 0,
                "execution_logs": ["synthesizer: draft #1 generated"],
            }
        }
        yield {
            "critic": {
                "stage1_passed": True,
                "critic_passed": True,
                "stage1_errors_caught": 0,
                "critic_issues": [],
                "execution_logs": ["critic: stage1=PASS, stage2=PASS"],
            }
        }
        yield {
            "finalize": {
                "execution_logs": ["finalize: status=VERIFIED retries=0 stage1_caught=0"],
            }
        }


def _parse_sse_events(raw_body: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse SSE event/data pairs from a raw text/event-stream response body."""
    events: list[tuple[str, dict[str, Any]]] = []
    current_event = "message"
    data_lines: list[str] = []

    for line in raw_body.splitlines():
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
        elif not line.strip() and data_lines:
            events.append((current_event, json.loads("\n".join(data_lines))))
            current_event = "message"
            data_lines = []

    if data_lines:
        events.append((current_event, json.loads("\n".join(data_lines))))
    return events


@pytest.mark.integration
async def test_analyze_and_chat_sse_streams_emit_valid_events_and_persist_analysis_jobs() -> None:
    """POST /analyze/stream & /chat/stream emit full SSE lifecycle, persist analysis_jobs & score Langfuse."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    recorded_scores: list[dict[str, Any]] = []

    class _RecordingLangfuse:
        def create_score(self, **kwargs: Any) -> None:
            recorded_scores.append(kwargs)

        def flush(self) -> None:
            return None

    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                graph=_FakeLangGraphStream(),
                tracer=VestoTracer(client=_RecordingLangfuse(), enabled=True),
            )
        )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/analyze/stream",
                json={"ticker": "fpt", "target_year": 2025, "user_query": "Thẩm định FPT"},
            )
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]

            events = _parse_sse_events(resp.text)
            event_names = [name for name, _ in events]
            assert event_names[0] == "job_started"
            assert "node_update" in event_names
            assert "critic_audit" in event_names
            assert event_names[-1] == "final_report"

            final_payload = events[-1][1]
            assert final_payload["ticker"] == "FPT"
            assert final_payload["critic_passed"] is True
            assert final_payload["confluence_rating"] == "HIGH_CONVICTION_SETUP"
            assert "FA_VAS" in final_payload["used_citation_ids"]

            # Follow-up Copilot Chat stream on same thread_id
            chat_resp = await client.post(
                "/api/v1/chat/stream",
                json={
                    "thread_id": final_payload["thread_id"],
                    "ticker": "FPT",
                    "target_year": 2025,
                    "user_query": "Mốc cắt lỗ ATR ở đâu?",
                },
            )
            assert chat_resp.status_code == 200
            chat_events = _parse_sse_events(chat_resp.text)
            assert chat_events[-1][0] == "final_report"
            assert chat_events[0][1]["mode"] == "COPILOT_CHAT"

        async with db.session() as session:
            jobs = (await session.execute(select(AnalysisJob))).scalars().all()
        assert len(jobs) == 2
        assert {j.mode for j in jobs} == {"FULL_REPORT", "COPILOT_CHAT"}
        assert all(j.status == "COMPLETED" and j.critic_passed is True for j in jobs)
        assert any(s["name"] == "critic_first_pass" and s["value"] == 1.0 for s in recorded_scores)
    finally:
        await db.dispose()


@pytest.mark.integration
async def test_click_to_verify_chunk_lookup_and_cross_ticker_idor_guard() -> None:
    """GET /filings/{ticker}/{year}/chunk/{chunk_id} returns exact bbox & blocks cross-ticker access."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add(
                FilingChunk(
                    chunk_id="FPT_2025_P034_TBL18",
                    ticker="FPT",
                    fiscal_year=2025,
                    report_type="AUDITED_ANNUAL",
                    section_title="Thuyết minh 18 - Vay ngắn hạn",
                    page_number=34,
                    content_type="table",
                    parser_engine="pdfplumber",
                    context_prefix="<context>FPT FY2025 Trang 34</context>",
                    content_markdown="| Vay ngắn hạn | 14.210 tỷ |",
                    bbox=[40.0, 120.0, 520.0, 310.0],
                )
            )

        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            ok = await client.get("/api/v1/filings/fpt/2025/chunk/FPT_2025_P034_TBL18")
            assert ok.status_code == 200
            body = ok.json()
            assert body["page_number"] == 34
            assert body["bbox"] == [40.0, 120.0, 520.0, 310.0]

            # Cross-ticker IDOR attempt MUST return 404
            wrong_ticker = await client.get("/api/v1/filings/HPG/2025/chunk/FPT_2025_P034_TBL18")
            assert wrong_ticker.status_code == 404

            # Cross-year attempt MUST return 404
            wrong_year = await client.get("/api/v1/filings/FPT/2024/chunk/FPT_2025_P034_TBL18")
            assert wrong_year.status_code == 404
    finally:
        await db.dispose()


@pytest.mark.integration
async def test_byod_pdf_upload_validates_magic_bytes_size_cap_and_path_safety() -> None:
    """POST /ingest/document validates %PDF- magic bytes (400), <=25MB cap (413), and safe temp path."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    ingested_paths: list[Path] = []

    async def fake_ingest(
        pdf_path: Path, ticker: str, company_name: str, fiscal_year: int, report_type: str
    ) -> int:
        assert await asyncio.to_thread(pdf_path.exists)
        assert ".." not in pdf_path.name
        assert ticker == "FPT"
        assert fiscal_year == 2025
        ingested_paths.append(pdf_path)
        return 12

    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                tracer=VestoTracer(client=None, enabled=False),
                ingest_handler=fake_ingest,
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Valid real 1-page PDF (even with malicious traversal filename!) -> 202 Accepted
            pdf_doc = pymupdf.open()
            pdf_doc.new_page()
            valid_pdf = bytes(pdf_doc.tobytes())
            pdf_doc.close()

            ok = await client.post(
                "/api/v1/ingest/document",
                data={
                    "ticker": "fpt",
                    "company_name": "CTCP FPT",
                    "fiscal_year": "2025",
                    "report_type": "AUDITED_ANNUAL",
                },
                files={"file": ("../../evil_traversal.pdf", valid_pdf, "application/pdf")},
            )
            assert ok.status_code == 202
            ok_body = ok.json()
            assert ok_body["status"] == "accepted"
            assert ok_body["ticker"] == "FPT"
            assert ok_body["page_count"] == 1
            assert ok_body["size_bytes"] == len(valid_pdf)
            assert len(ingested_paths) == 1
            # Temp file MUST be cleaned up after background ingestion completes
            assert not ingested_paths[0].exists()

            # 2. Spoofed non-PDF content with .pdf extension -> 400 Bad Request
            spoof = await client.post(
                "/api/v1/ingest/document",
                data={
                    "ticker": "FPT",
                    "company_name": "CTCP FPT",
                    "fiscal_year": "2025",
                },
                files={
                    "file": (
                        "fake.pdf",
                        b"<html><script>alert(1)</script></html>",
                        "application/pdf",
                    )
                },
            )
            assert spoof.status_code == 400

            # 3. Empty file -> 400 Bad Request
            empty = await client.post(
                "/api/v1/ingest/document",
                data={"ticker": "FPT", "company_name": "CTCP FPT", "fiscal_year": "2025"},
                files={"file": ("empty.pdf", b"", "application/pdf")},
            )
            assert empty.status_code == 400

            # 4. Oversized file (> 25 MiB) -> 413 Content Too Large (caught at ASGI body cap!)
            oversized = b"%PDF-1.7\n" + (b"0" * (26 * 1024 * 1024 + 64))
            too_big = await client.post(
                "/api/v1/ingest/document",
                data={"ticker": "FPT", "company_name": "CTCP FPT", "fiscal_year": "2025"},
                files={"file": ("huge.pdf", oversized, "application/pdf")},
            )
            assert too_big.status_code == 413
    finally:
        await db.dispose()


@pytest.mark.integration
async def test_api_key_auth_rate_limiting_and_request_id_sanitization() -> None:
    """Enforces Bearer/X-API-Key auth when configured, Redis 429 rate limiting & safe X-Request-ID."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    redis_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        app = create_app(
            container=AppContainer(
                settings=Settings(
                    postgres_url="sqlite+aiosqlite:///:memory:",
                    api_access_key=SecretStr("super-secret-demo-token"),
                    rate_limit_per_minute=2,
                ),
                db=db,
                redis=redis_client,
                graph=_FakeLangGraphStream(),
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Forged X-Request-ID with log-injection chars is replaced cleanly
            r_health = await client.get("/health", headers={"X-Request-ID": "bad id;level=error"})
            assert r_health.status_code == 200
            assert r_health.headers["x-request-id"] != "bad id;level=error"
            assert r_health.headers["content-security-policy"] == (
                "default-src 'none'; frame-ancestors 'none'"
            )

            # 2. Missing API key returns 401 with WWW-Authenticate: Bearer
            unauth = await client.post(
                "/api/v1/analyze/stream",
                json={"ticker": "FPT", "target_year": 2025},
            )
            assert unauth.status_code == 401
            assert unauth.headers.get("www-authenticate") == "Bearer"

            # 3. Valid key passes twice, 3rd call hits Redis 429 rate limit with Retry-After
            headers = {"X-API-Key": "super-secret-demo-token"}
            for _ in range(2):
                ok = await client.post(
                    "/api/v1/analyze/stream",
                    json={"ticker": "FPT", "target_year": 2025},
                    headers=headers,
                )
                assert ok.status_code == 200
                assert ok.headers["cache-control"] == "no-store"

            limited = await client.post(
                "/api/v1/analyze/stream",
                json={"ticker": "FPT", "target_year": 2025},
                headers=headers,
            )
            assert limited.status_code == 429
            assert limited.headers.get("retry-after") == "60"
    finally:
        await redis_client.aclose()
        await db.dispose()


@pytest.mark.integration
async def test_click_to_verify_resolves_deterministic_engine_citations() -> None:
    """GET /filings/{ticker}/{year}/chunk/FA_VAS and NEWS_FEED return live deterministic proof."""
    from datetime import UTC, datetime

    from src.core.models import Company, FinancialSnapshot, NewsArticle

    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add(
                Company(
                    ticker="FPT",
                    exchange="HOSE",
                    name="CTCP FPT",
                    icb_sector="Công nghệ",
                    is_financial_sector=False,
                )
            )
            session.add(
                FinancialSnapshot(
                    ticker="FPT",
                    fiscal_year=2025,
                    fiscal_period="FY",
                    source="VCI",
                    raw_vas_statements={"revenue": 70112.83, "net_income": 11232.34},
                    computed_ratios={"roe": 0.2827, "gross_margin": 0.3692},
                    red_flags=[],
                )
            )
            session.add(
                NewsArticle(
                    ticker="FPT",
                    url_hash="news-1",
                    title="FPT mở rộng AI Factory tại Nhật Bản",
                    summary="",
                    source="CafeF",
                    published_at=datetime.now(UTC),
                    url="https://cafef.vn/fpt-ai",
                )
            )

        app = create_app(
            container=AppContainer(
                settings=Settings(postgres_url="sqlite+aiosqlite:///:memory:"),
                db=db,
                tracer=VestoTracer(client=None, enabled=False),
            )
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            r_fa = await client.get("/api/v1/filings/FPT/2025/chunk/FA_VAS")
            assert r_fa.status_code == 200
            body_fa = r_fa.json()
            assert body_fa["content_type"] == "deterministic_engine"
            assert "28.27%" in body_fa["content_markdown"]
            assert body_fa["bbox"] is None

            r_news = await client.get("/api/v1/filings/FPT/2025/chunk/NEWS_FEED")
            assert r_news.status_code == 200
            assert "AI Factory" in r_news.json()["content_markdown"]
    finally:
        await db.dispose()
