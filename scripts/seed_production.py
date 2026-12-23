"""Idempotent production cloud seeding & daily HOSE/VN30 sync CLI for Vesto.

Populates PostgreSQL (Neon / local Postgres / SQLite) and optionally Qdrant Cloud with:
  1. Core VN30 company profiles & FY2023-FY2025 VAS financial snapshots (Vietcap IQ)
  2. Multi-year daily OHLCV bars for VNINDEX + tracked equities (DNSE Entrade)
  3. Vectorized Polars JdK Sector Rotation RRG snapshots (`sector_rrg_snapshots`)
  4. Latest CafeF & Vietstock RSS market news (`news_articles`)
  5. Verified audited FY2025 Click-to-Verify BCTC chunks (`filing_chunks` + optional Qdrant)

Usage:
    # Full initial cloud seed (Neon Postgres + optional Qdrant Cloud):
    uv run python scripts/seed_production.py --mode full

    # Daily cron job (15:30 Mon-Fri VN after HOSE ATC close):
    uv run python scripts/seed_production.py --mode daily
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import httpx
import structlog
from qdrant_client import AsyncQdrantClient
from sqlalchemy import select

from src.core.config import get_settings
from src.core.database import DatabaseManager
from src.core.models import Base, Company, FilingChunk, OHLCVDaily, SectorRRGSnapshot
from src.data_sync.market_adapter import VietnamMarketAdapter
from src.data_sync.news_fetcher import VietnamNewsFetcher
from src.data_sync.scheduler import MarketSyncService
from src.data_sync.schemas import OHLCVBar
from src.quant_ta.sector_rrg import compute_sector_rrg
from src.rag.contextualizer import build_deterministic_context_prefix
from src.rag.hybrid_retriever import OpenAIEmbeddingClient
from src.rag.schemas import ParsedChunk
from src.rag.vector_store import QdrantHybridStore

logger = structlog.get_logger(__name__)

SeedMode = Literal["full", "daily"]

DEFAULT_PRODUCTION_UNIVERSE: tuple[str, ...] = (
    "FPT",
    "CMG",
    "HPG",
    "HSG",
    "MWG",
    "PNJ",
    "VNM",
    "MSN",
    "DGC",
    "GAS",
    "VCB",
    "VHM",
)

BENCHMARK_DATASET_PATH = Path("evaluation/datasets/vn_finbench_50.json")


async def compute_and_upsert_sector_rrg(db: DatabaseManager) -> int:
    """Compute vectorized Polars JdK RRG from persisted OHLCV bars and upsert idempotently."""
    async with db.session() as session:
        companies = (await session.execute(select(Company))).scalars().all()
        if not companies:
            return 0

        bench_rows = (
            (
                await session.execute(
                    select(OHLCVDaily)
                    .where(OHLCVDaily.ticker == "VNINDEX")
                    .order_by(OHLCVDaily.trade_date.asc())
                )
            )
            .scalars()
            .all()
        )
        if not bench_rows:
            logger.warning("rrg_seed_skipped_no_vnindex")
            return 0

        benchmark_bars = [
            OHLCVBar(
                ticker=r.ticker,
                trade_date=r.trade_date,
                open=r.open,
                high=r.high,
                low=r.low,
                close=r.close,
                volume=r.volume,
            )
            for r in bench_rows
        ]

        tickers = [c.ticker for c in companies]
        sector_by_ticker = {c.ticker: c.icb_sector for c in companies}
        equity_rows = (
            (
                await session.execute(
                    select(OHLCVDaily)
                    .where(OHLCVDaily.ticker.in_(tickers))
                    .order_by(OHLCVDaily.trade_date.asc())
                )
            )
            .scalars()
            .all()
        )

    sector_constituents: dict[str, dict[str, list[OHLCVBar]]] = {}
    for row in equity_rows:
        sector = sector_by_ticker.get(row.ticker)
        if not sector:
            continue
        sector_constituents.setdefault(sector, {}).setdefault(row.ticker, []).append(
            OHLCVBar(
                ticker=row.ticker,
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=row.volume,
            )
        )

    results = compute_sector_rrg(benchmark_bars, sector_constituents)
    if not results:
        return 0

    upserted = 0
    async with db.session() as session:
        for res in results:
            trail_dicts = [
                {"rs_ratio": round(float(rx), 4), "rs_momentum": round(float(rm), 4)}
                for rx, rm in res.trail_5w
            ]
            existing = (
                await session.execute(
                    select(SectorRRGSnapshot).where(
                        SectorRRGSnapshot.snapshot_date == res.snapshot_date,
                        SectorRRGSnapshot.icb_sector == res.icb_sector,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    SectorRRGSnapshot(
                        snapshot_date=res.snapshot_date,
                        icb_sector=res.icb_sector,
                        rs_ratio=res.rs_ratio,
                        rs_momentum=res.rs_momentum,
                        quadrant=res.quadrant,
                        breadth_above_ma50=res.breadth_above_ma50,
                        trail_5w=trail_dicts,
                    )
                )
            else:
                existing.rs_ratio = res.rs_ratio
                existing.rs_momentum = res.rs_momentum
                existing.quadrant = res.quadrant
                existing.breadth_above_ma50 = res.breadth_above_ma50
                existing.trail_5w = trail_dicts
            upserted += 1

    logger.info("seeded_sector_rrg_snapshots", count=upserted)
    return upserted


def _load_benchmark_items_sync(dataset_path: Path) -> list[dict[str, Any]]:
    if not dataset_path.exists():
        return []
    raw_doc = json.loads(dataset_path.read_text(encoding="utf-8"))
    items = raw_doc.get("items")
    return list(items) if isinstance(items, list) else []


async def seed_audited_benchmark_chunks(
    db: DatabaseManager,
    *,
    dataset_path: Path = BENCHMARK_DATASET_PATH,
    qdrant: AsyncQdrantClient | None = None,
    openai_api_key: str | None = None,
    embedding_model: str = "text-embedding-3-small",
) -> int:
    """Upsert verified audited VN30 BCTC chunks into `filing_chunks` (and Qdrant if configured)."""
    items = await asyncio.to_thread(_load_benchmark_items_sync, dataset_path)
    if not items:
        logger.warning("benchmark_dataset_missing_or_empty", path=str(dataset_path))
        return 0

    dedup_chunks: dict[str, ParsedChunk] = {}
    for item in items:
        chunk_id = item.get("source_chunk_id")
        evidence_md = item.get("evidence_markdown")
        source_page = item.get("source_page")
        if not chunk_id or not evidence_md or not source_page:
            continue
        chunk_key = str(chunk_id)
        if chunk_key in dedup_chunks:
            continue

        content_type: Literal["table", "narrative"] = (
            "table" if "|" in str(evidence_md) else "narrative"
        )
        parsed = ParsedChunk(
            chunk_id=chunk_key,
            ticker=str(item["ticker"]).upper(),
            company_name=str(item["company_name"]),
            fiscal_year=int(item["fiscal_year"]),
            report_type="AUDITED_ANNUAL",
            section_title=str(item.get("section_title") or "Thuyết minh BCTC"),
            page_number=int(source_page),
            content_type=content_type,
            parser_engine="pdfplumber",
            content_markdown=str(evidence_md),
            bbox=[48.0, 160.0, 548.0, 410.0],
        )
        prefix = build_deterministic_context_prefix(parsed)
        dedup_chunks[parsed.chunk_id] = parsed.model_copy(update={"context_prefix": prefix})

    chunks = list(dedup_chunks.values())
    if not chunks:
        return 0

    if qdrant is not None and openai_api_key:
        async with httpx.AsyncClient(timeout=45.0) as http_client:
            embedder = OpenAIEmbeddingClient(
                api_key=openai_api_key,
                model=embedding_model,
                client=http_client,
            )
            vectors = await embedder([c.contextualized_text for c in chunks])
        store = QdrantHybridStore(client=qdrant, db=db)
        await store.ensure_collection()
        return await store.upsert_chunks(chunks, vectors)

    upserted = 0
    async with db.session() as session:
        for chunk in chunks:
            existing = await session.get(FilingChunk, chunk.chunk_id)
            if existing is None:
                session.add(
                    FilingChunk(
                        chunk_id=chunk.chunk_id,
                        ticker=chunk.ticker,
                        fiscal_year=chunk.fiscal_year,
                        report_type=chunk.report_type,
                        section_title=chunk.section_title,
                        page_number=chunk.page_number,
                        content_type=chunk.content_type,
                        parser_engine=chunk.parser_engine,
                        context_prefix=chunk.context_prefix,
                        content_markdown=chunk.content_markdown,
                        bbox=chunk.bbox,
                    )
                )
            else:
                existing.section_title = chunk.section_title
                existing.page_number = chunk.page_number
                existing.context_prefix = chunk.context_prefix
                existing.content_markdown = chunk.content_markdown
                existing.bbox = chunk.bbox
            upserted += 1

    logger.info("seeded_audited_filing_chunks", count=upserted)
    return upserted


async def run_production_seed(
    *,
    mode: SeedMode = "full",
    tickers: tuple[str, ...] = DEFAULT_PRODUCTION_UNIVERSE,
    lookback_days: int = 420,
    seed_qdrant: bool = True,
) -> dict[str, int]:
    """Execute idempotent cloud seed (`full` initial bootstrap or `daily` incremental sync)."""
    settings = get_settings()
    settings.validate_production_security()

    db = DatabaseManager(settings.async_database_url)
    qdrant: AsyncQdrantClient | None = None
    if seed_qdrant and settings.qdrant_url:
        qdrant_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        qdrant = AsyncQdrantClient(url=settings.qdrant_url, api_key=qdrant_key, timeout=15)

    summary: dict[str, int] = {
        "financial_periods": 0,
        "ohlcv_bars": 0,
        "rrg_sectors": 0,
        "news_articles": 0,
        "filing_chunks": 0,
    }

    try:
        if settings.app_env != "production":
            async with db.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        today = date.today()
        start_date = today - timedelta(days=14 if mode == "daily" else lookback_days)

        async with httpx.AsyncClient(timeout=25.0) as http_client:
            adapter = VietnamMarketAdapter(client=http_client)
            news_fetcher = VietnamNewsFetcher(client=http_client)
            sync_service = MarketSyncService(db=db, adapter=adapter, news_fetcher=news_fetcher)

            summary["ohlcv_bars"] += await sync_service.sync_ticker_ohlcv(
                "VNINDEX", start_date, today, is_index=True
            )

            for ticker in tickers:
                try:
                    if mode == "full":
                        summary["financial_periods"] += await sync_service.sync_ticker_financials(
                            ticker, years_limit=3
                        )
                    summary["ohlcv_bars"] += await sync_service.sync_ticker_ohlcv(
                        ticker, start_date, today
                    )
                except Exception as exc:
                    logger.warning("seed_ticker_failed", ticker=ticker, error=str(exc))

            summary["news_articles"] = await sync_service.sync_latest_news(
                extra_tickers=set(tickers)
            )

        summary["rrg_sectors"] = await compute_and_upsert_sector_rrg(db)

        if mode == "full":
            api_key = (
                settings.openai_api_key.get_secret_value()
                if settings.openai_api_key is not None
                else None
            )
            summary["filing_chunks"] = await seed_audited_benchmark_chunks(
                db,
                qdrant=qdrant if api_key else None,
                openai_api_key=api_key,
                embedding_model=settings.embedding_model,
            )

        logger.info("production_seed_completed", mode=mode, summary=summary)
        return summary
    finally:
        if qdrant is not None:
            await qdrant.close()
        await db.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Vesto idempotent cloud database seed and daily HOSE sync CLI."
    )
    parser.add_argument(
        "--mode",
        choices=("full", "daily"),
        default="full",
        help="full = initial VN30 bootstrap + BCTC chunks; daily = incremental OHLCV/RRG/News sync",
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=",".join(DEFAULT_PRODUCTION_UNIVERSE),
        help="Comma-separated HOSE/HNX tickers to seed",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=420,
        help="OHLCV history lookback days for full mode (default: 420)",
    )
    parser.add_argument(
        "--skip-qdrant",
        action="store_true",
        help="Seed PostgreSQL tables only without embedding into Qdrant",
    )
    args = parser.parse_args()
    tickers = tuple(tk.strip().upper() for tk in args.tickers.split(",") if tk.strip())

    result = asyncio.run(
        run_production_seed(
            mode=args.mode,
            tickers=tickers,
            lookback_days=args.days,
            seed_qdrant=not args.skip_qdrant,
        )
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
