"""Unit tests for idempotent production seeding helpers (RRG & audited BCTC chunks)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from scripts.seed_production import (
    BENCHMARK_DATASET_PATH,
    compute_and_upsert_sector_rrg,
    seed_audited_benchmark_chunks,
    seed_comparative_fy2024_chunks,
)
from src.core.database import DatabaseManager
from src.core.models import (
    Base,
    Company,
    FilingChunk,
    FilingDiff,
    FinancialSnapshot,
    OHLCVDaily,
    SectorRRGSnapshot,
)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_seed_audited_benchmark_chunks_is_idempotent() -> None:
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        first = await seed_audited_benchmark_chunks(db, dataset_path=BENCHMARK_DATASET_PATH)
        second = await seed_audited_benchmark_chunks(db, dataset_path=BENCHMARK_DATASET_PATH)

        assert first > 10
        assert second == first

        async with db.session() as session:
            total = (await session.execute(select(func.count(FilingChunk.chunk_id)))).scalar_one()
        assert total == first
    finally:
        await db.dispose()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_compute_and_upsert_sector_rrg_is_idempotent() -> None:
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        start = date(2025, 1, 2)
        async with db.session() as session:
            session.add(
                Company(
                    ticker="FPT",
                    exchange="HOSE",
                    name="CTCP FPT",
                    icb_sector="Công nghệ Thông tin",
                    is_financial_sector=False,
                )
            )
            session.add(
                Company(
                    ticker="HPG",
                    exchange="HOSE",
                    name="CTCP Tập đoàn Hòa Phát",
                    icb_sector="Thép",
                    is_financial_sector=False,
                )
            )
            await session.flush()

            d = start
            trading_days = 0
            while trading_days < 120:
                if d.weekday() < 5:
                    session.add(
                        OHLCVDaily(
                            ticker="VNINDEX",
                            trade_date=d,
                            open=1250.0 + trading_days * 0.5,
                            high=1255.0 + trading_days * 0.5,
                            low=1245.0 + trading_days * 0.5,
                            close=1252.0 + trading_days * 0.5,
                            volume=500_000_000,
                        )
                    )
                    session.add(
                        OHLCVDaily(
                            ticker="FPT",
                            trade_date=d,
                            open=110.0 + trading_days * 0.25,
                            high=112.0 + trading_days * 0.25,
                            low=109.0 + trading_days * 0.25,
                            close=111.0 + trading_days * 0.25,
                            volume=3_000_000,
                        )
                    )
                    session.add(
                        OHLCVDaily(
                            ticker="HPG",
                            trade_date=d,
                            open=26.0 + trading_days * 0.02,
                            high=26.5 + trading_days * 0.02,
                            low=25.8 + trading_days * 0.02,
                            close=26.2 + trading_days * 0.02,
                            volume=15_000_000,
                        )
                    )
                    trading_days += 1
                d += timedelta(days=1)

        first = await compute_and_upsert_sector_rrg(db)
        second = await compute_and_upsert_sector_rrg(db)

        assert first == 2
        assert second == 2

        async with db.session() as session:
            rows = (await session.execute(select(SectorRRGSnapshot))).scalars().all()
        assert len(rows) == 2
        assert all(
            isinstance(pt, dict) and "rs_ratio" in pt and "rs_momentum" in pt
            for row in rows
            for pt in row.trail_5w
        )
    finally:
        await db.dispose()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_seed_comparative_fy2024_chunks_preserves_fy2025_and_clears_cache() -> None:
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add_all(
                [
                    Company(
                        ticker="FPT",
                        exchange="HOSE",
                        name="CTCP FPT",
                        icb_sector="Công nghệ Thông tin",
                        is_financial_sector=False,
                    ),
                    Company(
                        ticker="VCB",
                        exchange="HOSE",
                        name="Ngân hàng TMCP Ngoại thương Việt Nam",
                        icb_sector="Ngân hàng",
                        is_financial_sector=True,
                    ),
                ]
            )
            await session.flush()

            session.add_all(
                [
                    FinancialSnapshot(
                        ticker="FPT",
                        fiscal_year=2024,
                        fiscal_period="FY",
                        raw_vas_statements={
                            "revenue": 62849.0,
                            "gross_profit": 23700.0,
                            "net_income": 9427.0,
                            "total_assets": 72013.0,
                            "total_equity": 35799.0,
                            "total_debt": 14980.0,
                            "operating_cash_flow": 11703.0,
                            "capex": 3275.0,
                        },
                        computed_ratios={
                            "gross_margin": 0.3771,
                            "roe": 0.2872,
                            "debt_to_equity": 0.4184,
                            "current_ratio": 1.3071,
                            "free_cash_flow": 8428.0,
                            "interest_coverage": 21.0669,
                        },
                        red_flags=[],
                    ),
                    FinancialSnapshot(
                        ticker="FPT",
                        fiscal_year=2025,
                        fiscal_period="FY",
                        raw_vas_statements={
                            "revenue": 70113.0,
                            "gross_profit": 26100.0,
                            "net_income": 11226.0,
                            "total_assets": 80100.0,
                            "total_equity": 41200.0,
                            "total_debt": 16100.0,
                            "operating_cash_flow": 13900.0,
                            "capex": 3500.0,
                        },
                        computed_ratios={
                            "gross_margin": 0.3723,
                            "roe": 0.2827,
                            "debt_to_equity": 0.3908,
                            "current_ratio": 1.351,
                            "free_cash_flow": 10400.0,
                            "interest_coverage": 24.5,
                        },
                        red_flags=[],
                    ),
                    FinancialSnapshot(
                        ticker="VCB",
                        fiscal_year=2024,
                        fiscal_period="FY",
                        raw_vas_statements={"revenue": 68000.0},
                        computed_ratios={},
                        red_flags=[],
                    ),
                    # Pre-existing richer FY2025 benchmark chunk that MUST NOT be overwritten
                    FilingChunk(
                        chunk_id="FPT_2025_P007_TBL01",
                        ticker="FPT",
                        fiscal_year=2025,
                        report_type="AUDITED_ANNUAL",
                        section_title="RICH BENCHMARK KQKD FY2025",
                        page_number=7,
                        content_type="table",
                        parser_engine="pdfplumber",
                        context_prefix="<context>FPT FY2025</context>",
                        content_markdown="| Rich Benchmark | 70,113 |",
                        bbox=[48.0, 160.0, 548.0, 410.0],
                    ),
                    # Stale cached diff that MUST be cleared
                    FilingDiff(
                        ticker="FPT",
                        base_year=2024,
                        compare_year=2025,
                        diff_items=[],
                    ),
                ]
            )

        inserted = await seed_comparative_fy2024_chunks(db, clear_diff_cache=True)
        # 3 FY2024 chunks + 2 missing FY2025 chunks (P005, P009); skips existing P007 and skips VCB
        assert inserted == 5

        async with db.session() as session:
            fpt_2024 = (
                (
                    await session.execute(
                        select(FilingChunk).where(
                            FilingChunk.ticker == "FPT", FilingChunk.fiscal_year == 2024
                        )
                    )
                )
                .scalars()
                .all()
            )
            fpt_2025_p007 = await session.get(FilingChunk, "FPT_2025_P007_TBL01")
            vcb_chunks = (
                (await session.execute(select(FilingChunk).where(FilingChunk.ticker == "VCB")))
                .scalars()
                .all()
            )
            cached_diffs = (await session.execute(select(FilingDiff))).scalars().all()

        assert len(fpt_2024) == 3
        assert any("62,849.00" in c.content_markdown for c in fpt_2024)
        assert fpt_2025_p007 is not None
        assert fpt_2025_p007.section_title == "RICH BENCHMARK KQKD FY2025"
        assert vcb_chunks == []
        assert cached_diffs == []

        # Second call is idempotent (only updates the 3 FY2024 chunks, never overwrites FY2025)
        second = await seed_comparative_fy2024_chunks(db, clear_diff_cache=False)
        assert second == 3
    finally:
        await db.dispose()
