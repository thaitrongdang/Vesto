"""Production data providers wiring LangGraph's 4 parallel workers to Postgres, Qdrant & Polars."""

from __future__ import annotations

import asyncio
from typing import Any, cast

from qdrant_client import AsyncQdrantClient
from sqlalchemy import func, select

from src.agents.llm_factory import StructuredInvoker
from src.agents.nodes.workers import WorkerDependencies
from src.core.config import Settings
from src.core.database import DatabaseManager
from src.core.models import (
    Company,
    FilingChunk,
    FinancialSnapshot,
    NewsArticle,
    OHLCVDaily,
    SectorRRGSnapshot,
)
from src.data_sync.schemas import OHLCVBar
from src.quant_fa.schemas import ComputedVASRatios, FinancialAnalysisResult, RedFlag
from src.quant_ta.engine import run_technical_analysis
from src.quant_ta.schemas import RRGQuadrant
from src.rag.hybrid_retriever import (
    CohereReranker,
    EmbedFn,
    HybridFinancialRetriever,
)
from src.rag.vector_store import QdrantHybridStore

MAX_TA_OHLCV_BARS = 800
MIN_TA_OHLCV_BARS = 60


def build_live_worker_dependencies(
    *,
    db: DatabaseManager,
    settings: Settings,
    qdrant: AsyncQdrantClient | None,
    embed_fn: EmbedFn | None,
    tier1_invoker: StructuredInvoker | None,
) -> WorkerDependencies:
    """Create production async callables binding all 4 LangGraph workers to live stores."""
    retriever: HybridFinancialRetriever | None = None
    if qdrant is not None and embed_fn is not None:
        store = QdrantHybridStore(client=qdrant, db=db)
        reranker = (
            CohereReranker(api_key=settings.cohere_api_key.get_secret_value())
            if settings.cohere_api_key is not None
            else None
        )
        retriever = HybridFinancialRetriever(
            store=store,
            embed_fn=embed_fn,
            reranker=reranker,
        )

    async def fa_provider(ticker: str, year: int) -> dict[str, Any]:
        clean = ticker.strip().upper()
        async with db.session() as session:
            company = await session.get(Company, clean)
            snap = (
                await session.execute(
                    select(FinancialSnapshot)
                    .where(
                        FinancialSnapshot.ticker == clean,
                        FinancialSnapshot.fiscal_year == year,
                        FinancialSnapshot.fiscal_period == "FY",
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if snap is None:
                snap = (
                    await session.execute(
                        select(FinancialSnapshot)
                        .where(
                            FinancialSnapshot.ticker == clean,
                            FinancialSnapshot.fiscal_period == "FY",
                        )
                        .order_by(FinancialSnapshot.fiscal_year.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()

        is_fin = bool(company.is_financial_sector) if company is not None else False
        if snap is None:
            return {
                "ticker": clean,
                "company_name": company.name if company else clean,
                "icb_sector": company.icb_sector if company else "Unknown",
                "fiscal_year": year,
                "is_financial_sector": is_fin,
                "is_supported": not is_fin,
                "ratios": {},
                "red_flags": [],
            }

        raw_vas = snap.raw_vas_statements if isinstance(snap.raw_vas_statements, dict) else {}
        ratios = snap.computed_ratios if isinstance(snap.computed_ratios, dict) else {}
        flags = snap.red_flags if isinstance(snap.red_flags, list) else []

        # Merge raw VAS absolute figures (Billion VND) + computed ratios into ratios truth map
        enriched_ratios: dict[str, Any] = {
            k: v
            for k, v in raw_vas.items()
            if isinstance(v, int | float) and k not in {"fiscal_year"}
        }
        enriched_ratios.update(ratios)

        return {
            "ticker": clean,
            "company_name": company.name if company else clean,
            "icb_sector": company.icb_sector if company else "Unknown",
            "fiscal_year": snap.fiscal_year,
            "fiscal_period": snap.fiscal_period,
            "is_financial_sector": is_fin,
            "is_supported": not is_fin,
            "ratios": enriched_ratios,
            "red_flags": flags,
        }

    async def rag_provider(queries: list[str], ticker: str, year: int) -> list[dict[str, Any]]:
        clean = ticker.strip().upper()
        if retriever is not None:
            hits = await retriever.retrieve(
                queries=queries,
                ticker=clean,
                target_year=year,
                top_k=6,
            )
            if hits:
                return [h.model_dump(mode="json") for h in hits]

        # Graceful deterministic fallback to persisted Postgres filing_chunks
        async with db.session() as session:
            rows = (
                (
                    await session.execute(
                        select(FilingChunk)
                        .where(
                            FilingChunk.ticker == clean,
                            FilingChunk.fiscal_year >= year - 1,
                        )
                        .order_by(FilingChunk.fiscal_year.desc(), FilingChunk.page_number.asc())
                        .limit(6)
                    )
                )
                .scalars()
                .all()
            )
        return [
            {
                "chunk_id": r.chunk_id,
                "ticker": r.ticker,
                "fiscal_year": r.fiscal_year,
                "page_number": r.page_number,
                "section_title": r.section_title,
                "content_type": r.content_type,
                "parser_engine": r.parser_engine,
                "context_prefix": r.context_prefix,
                "content_markdown": r.content_markdown,
                "bbox": r.bbox,
                "rerank_score": 0.5,
            }
            for r in rows
        ]

    async def news_provider(ticker: str, limit: int) -> list[dict[str, Any]]:
        clean = ticker.strip().upper()
        async with db.session() as session:
            ticker_rows = (
                (
                    await session.execute(
                        select(NewsArticle)
                        .where(NewsArticle.ticker == clean)
                        .order_by(NewsArticle.published_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
            if len(ticker_rows) < 3:
                general_rows = (
                    (
                        await session.execute(
                            select(NewsArticle)
                            .order_by(NewsArticle.published_at.desc())
                            .limit(limit)
                        )
                    )
                    .scalars()
                    .all()
                )
                seen = {r.url_hash for r in ticker_rows}
                merged = list(ticker_rows) + [r for r in general_rows if r.url_hash not in seen]
                rows = merged[:limit]
            else:
                rows = list(ticker_rows)

        return [
            {
                "title": r.title,
                "summary": r.summary or "",
                "source": r.source,
                "url": r.url,
                "published_at": r.published_at.isoformat(),
            }
            for r in rows
        ]

    async def ta_provider(ticker: str) -> dict[str, Any]:
        clean = ticker.strip().upper()
        async with db.session() as session:
            ohlcv_desc = (
                (
                    await session.execute(
                        select(OHLCVDaily)
                        .where(OHLCVDaily.ticker == clean)
                        .order_by(OHLCVDaily.trade_date.desc())
                        .limit(MAX_TA_OHLCV_BARS)
                    )
                )
                .scalars()
                .all()
            )
            ohlcv_rows = list(reversed(ohlcv_desc))
            if len(ohlcv_rows) < MIN_TA_OHLCV_BARS:
                return {"ticker": clean, "error_code": "INSUFFICIENT_OHLCV"}

            company = await session.get(Company, clean)
            sector_quadrant: RRGQuadrant | None = None
            if company is not None:
                latest_rrg_date = (
                    await session.execute(select(func.max(SectorRRGSnapshot.snapshot_date)))
                ).scalar_one_or_none()
                if latest_rrg_date is not None:
                    rrg_row = (
                        await session.execute(
                            select(SectorRRGSnapshot).where(
                                SectorRRGSnapshot.snapshot_date == latest_rrg_date,
                                SectorRRGSnapshot.icb_sector == company.icb_sector,
                            )
                        )
                    ).scalar_one_or_none()
                    if rrg_row is not None and rrg_row.quadrant in {
                        "LEADING",
                        "IMPROVING",
                        "WEAKENING",
                        "LAGGING",
                    }:
                        sector_quadrant = cast(RRGQuadrant, rrg_row.quadrant)

            latest_snap = (
                await session.execute(
                    select(FinancialSnapshot)
                    .where(
                        FinancialSnapshot.ticker == clean,
                        FinancialSnapshot.fiscal_period == "FY",
                    )
                    .order_by(FinancialSnapshot.fiscal_year.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

        bars = [
            OHLCVBar(
                ticker=row.ticker,
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=row.volume,
            )
            for row in ohlcv_rows
        ]
        fa_result: FinancialAnalysisResult | None = None
        if latest_snap is not None:
            fa_result = FinancialAnalysisResult(
                ticker=clean,
                fiscal_year=latest_snap.fiscal_year,
                fiscal_period="FY",
                strategy_name="NonFinancialVASStrategy",
                is_supported=not (company.is_financial_sector if company else False),
                ratios=ComputedVASRatios.model_validate(latest_snap.computed_ratios or {}),
                red_flags=[RedFlag.model_validate(rf) for rf in (latest_snap.red_flags or [])],
            )

        ta_report = await asyncio.to_thread(
            run_technical_analysis,
            clean,
            bars,
            sector_quadrant=sector_quadrant,
            fa_result=fa_result,
        )
        return ta_report.model_dump(mode="json")

    return WorkerDependencies(
        fa_provider=fa_provider,
        rag_provider=rag_provider,
        news_provider=news_provider,
        ta_provider=ta_provider,
        tier1_invoker=tier1_invoker,
    )
