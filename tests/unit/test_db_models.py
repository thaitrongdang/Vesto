"""Unit and schema tests for Vesto's 8 core SQLAlchemy 2.0 ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable

from src.core.database import DatabaseManager
from src.core.models import (
    AnalysisJob,
    Base,
    Company,
    FilingChunk,
    FilingDiff,
    FinancialSnapshot,
    NewsArticle,
    OHLCVDaily,
    SectorRRGSnapshot,
)

EXPECTED_TABLES = {
    "companies",
    "ohlcv_daily",
    "sector_rrg_snapshots",
    "financial_snapshots",
    "filing_chunks",
    "filing_diffs",
    "news_articles",
    "analysis_jobs",
}


@pytest.mark.unit
def test_all_eight_core_tables_are_registered() -> None:
    """Metadata must declare all 8 core tables defined in Blueprint v3."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


@pytest.mark.unit
def test_postgresql_ddl_uses_jsonb_and_timestamptz() -> None:
    """PostgreSQL dialect DDL must compile JSON columns as JSONB and timestamps with TZ."""
    fin_ddl = str(CreateTable(FinancialSnapshot.__table__).compile(dialect=postgresql.dialect()))
    assert "JSONB" in fin_ddl
    assert "TIMESTAMP WITH TIME ZONE" in fin_ddl

    rrg_ddl = str(CreateTable(SectorRRGSnapshot.__table__).compile(dialect=postgresql.dialect()))
    assert "JSONB" in rrg_ddl


@pytest.mark.unit
async def test_orm_crud_and_unique_constraints_work_end_to_end() -> None:
    """Real SQLite async DDL creation, inserts, relationships, and unique constraints work."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            company = Company(
                ticker="FPT",
                exchange="HOSE",
                name="CTCP FPT",
                icb_sector="Công nghệ Thông tin",
                is_financial_sector=False,
                default_peer_ticker="CMG",
            )
            session.add(company)
            await session.flush()

            session.add(
                OHLCVDaily(
                    ticker="FPT",
                    trade_date=date(2025, 12, 19),
                    open=140.0,
                    high=142.6,
                    low=139.5,
                    close=142.2,
                    volume=6_200_000,
                )
            )
            session.add(
                SectorRRGSnapshot(
                    snapshot_date=date(2025, 12, 19),
                    icb_sector="Công nghệ Thông tin",
                    rs_ratio=104.2,
                    rs_momentum=102.8,
                    quadrant="LEADING",
                    breadth_above_ma50=0.86,
                    trail_5w=[[101.0, 101.2], [104.2, 102.8]],
                )
            )
            session.add(
                FinancialSnapshot(
                    ticker="FPT",
                    fiscal_year=2025,
                    fiscal_period="FY",
                    source="VCI",
                    raw_vas_statements={"revenue": 75420.0},
                    computed_ratios={"gross_margin": 0.386, "roe": 0.278},
                    red_flags=[],
                )
            )
            session.add(
                FilingChunk(
                    chunk_id="FPT_2025_FY_P34_TBL18",
                    ticker="FPT",
                    fiscal_year=2025,
                    report_type="AUDITED_ANNUAL",
                    section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
                    page_number=34,
                    content_type="table",
                    parser_engine="docling",
                    context_prefix="<context>BCTC FPT 2025</context>",
                    content_markdown="| Khoản mục | 2025 |\n|---|---|\n| Vay ngắn hạn | 14210 |",
                    bbox=[40.0, 210.0, 555.0, 465.0],
                )
            )
            session.add(
                FilingDiff(
                    ticker="FPT",
                    base_year=2024,
                    compare_year=2025,
                    diff_items=[{"type": "NEW_RISK", "title": "CapEx AI Factory"}],
                )
            )
            session.add(
                NewsArticle(
                    ticker="FPT",
                    url_hash="a" * 64,
                    title="FPT ký hợp đồng AI lớn tại Nhật Bản",
                    summary="Doanh thu xuất khẩu phần mềm tiếp tục tăng trưởng.",
                    source="CafeF",
                    published_at=datetime(2025, 12, 19, 8, 30, tzinfo=UTC),
                    url="https://cafef.vn/fpt-ai-contract",
                )
            )
            session.add(
                AnalysisJob(
                    thread_id="th_fpt_001",
                    ticker="FPT",
                    target_year=2025,
                    mode="FULL_REPORT",
                    user_query="Đánh giá hợp lưu FA và TA của FPT",
                    status="COMPLETED",
                    final_report="## Kết luận...",
                    confluence_rating="HIGH_CONVICTION_SETUP",
                    stage1_errors_caught=1,
                    critic_passed=True,
                    retry_count=1,
                    trace_id="tr_vn_001",
                    latency_ms=6400,
                    cost_usd=0.034,
                )
            )

        async with db.session() as session:
            fetched = (
                await session.execute(
                    select(FinancialSnapshot).where(FinancialSnapshot.ticker == "FPT")
                )
            ).scalar_one()
            assert fetched.computed_ratios["gross_margin"] == 0.386

        # Unique constraint on news_articles.url_hash must reject duplicates
        with pytest.raises(IntegrityError):
            async with db.session() as session:
                session.add(
                    NewsArticle(
                        ticker="FPT",
                        url_hash="a" * 64,
                        title="Duplicate article",
                        source="CafeF",
                        published_at=datetime(2025, 12, 19, 9, 0, tzinfo=UTC),
                        url="https://cafef.vn/fpt-ai-contract",
                    )
                )
    finally:
        await db.dispose()


@pytest.mark.unit
def test_alembic_initial_migration_files_exist() -> None:
    """Alembic configuration and initial migration must exist for reproducible deploys."""
    assert Path("alembic.ini").exists()
    assert Path("alembic/env.py").exists()
    assert Path("alembic/versions/0001_initial_schema.py").exists()
