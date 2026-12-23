"""Unit tests for idempotent production seeding helpers (RRG & audited BCTC chunks)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from scripts.seed_production import (
    BENCHMARK_DATASET_PATH,
    compute_and_upsert_sector_rrg,
    seed_audited_benchmark_chunks,
)
from src.core.database import DatabaseManager
from src.core.models import Base, Company, FilingChunk, OHLCVDaily, SectorRRGSnapshot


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
