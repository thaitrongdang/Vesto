"""Unit tests for production LangGraph worker data providers (FA, RAG fallback, News, TA)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from src.api.worker_providers import build_live_worker_dependencies
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.models import (
    Base,
    Company,
    FilingChunk,
    FinancialSnapshot,
    NewsArticle,
    OHLCVDaily,
)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_live_worker_providers_load_fa_rag_news_and_ta() -> None:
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
                FilingChunk(
                    chunk_id="FPT_2025_P007_TBL01",
                    ticker="FPT",
                    fiscal_year=2025,
                    report_type="AUDITED_ANNUAL",
                    section_title="KQKD FY2025",
                    page_number=7,
                    content_type="table",
                    parser_engine="pdfplumber",
                    context_prefix="FPT FY2025",
                    content_markdown="| Doanh thu | 70,112.83 |",
                    bbox=[48.0, 160.0, 548.0, 400.0],
                )
            )
            session.add(
                NewsArticle(
                    ticker="FPT",
                    url_hash="abc123",
                    title="FPT ky hop dong AI Factory",
                    summary="Tang truong manh",
                    source="CafeF",
                    published_at=datetime.now(UTC),
                    url="https://cafef.vn/fpt-ai.chn",
                )
            )
            d = date(2025, 1, 2)
            bars = 0
            while bars < 80:
                if d.weekday() < 5:
                    session.add(
                        OHLCVDaily(
                            ticker="FPT",
                            trade_date=d,
                            open=110.0 + bars * 0.2,
                            high=112.0 + bars * 0.2,
                            low=109.0 + bars * 0.2,
                            close=111.0 + bars * 0.2,
                            volume=3_000_000,
                        )
                    )
                    bars += 1
                d += timedelta(days=1)

        deps = build_live_worker_dependencies(
            db=db,
            settings=Settings(_env_file=None),
            qdrant=None,
            embed_fn=None,
            tier1_invoker=None,
        )
        assert deps.fa_provider is not None
        assert deps.rag_provider is not None
        assert deps.news_provider is not None
        assert deps.ta_provider is not None

        fa = await deps.fa_provider("FPT", 2025)
        assert fa["ratios"]["roe"] == pytest.approx(0.2827)
        assert fa["ratios"]["revenue"] == pytest.approx(70112.83)

        chunks = await deps.rag_provider(["doanh thu FPT"], "FPT", 2025)
        assert len(chunks) == 1
        assert chunks[0]["chunk_id"] == "FPT_2025_P007_TBL01"

        news = await deps.news_provider("FPT", 5)
        assert len(news) == 1
        assert news[0]["source"] == "CafeF"

        ta = await deps.ta_provider("FPT")
        assert ta["ticker"] == "FPT"
        assert "trade_setup" in ta
        assert ta["trade_setup"]["stop_loss"] < ta["trade_setup"]["entry_mid"]
    finally:
        await db.dispose()
