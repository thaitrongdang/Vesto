"""Idempotent CLI script to parse, contextualize, embed, and index Vietnamese BCTC PDFs.

Usage:
    uv run python scripts/ingest_vn30_pdfs.py \
        --pdf data/raw/FPT_FY2025.pdf \
        --ticker FPT \
        --company "CTCP FPT" \
        --year 2025
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import httpx
from qdrant_client import AsyncQdrantClient

from src.core.config import get_settings
from src.core.database import DatabaseManager
from src.core.models import Base
from src.rag import (
    DualModeVietnamesePDFParser,
    GeminiContextLLM,
    GeminiVisionOCRBackend,
    OpenAIContextLLM,
    OpenAIEmbeddingClient,
    QdrantHybridStore,
    VietnameseContextualEnricher,
)


async def ingest_single_pdf(
    *,
    pdf_path: Path,
    ticker: str,
    company_name: str,
    fiscal_year: int,
    report_type: str = "AUDITED_ANNUAL",
) -> int:
    """End-to-end idempotent PDF ingestion pipeline into Postgres + Qdrant."""
    settings = get_settings()
    if settings.openai_api_key is None:
        raise RuntimeError("OPENAI_API_KEY must be set in .env to compute embeddings.")

    async with httpx.AsyncClient(timeout=45.0) as http_client:
        vision_ocr = (
            GeminiVisionOCRBackend(
                settings.gemini_api_key.get_secret_value(),
                client=http_client,
            )
            if settings.gemini_api_key
            else None
        )
        parser = DualModeVietnamesePDFParser(vision_ocr_fn=vision_ocr)
        raw_chunks = await parser.parse_pdf(
            pdf_path,
            ticker=ticker,
            company_name=company_name,
            fiscal_year=fiscal_year,
            report_type=report_type,
        )
        if not raw_chunks:
            return 0

        context_llm = (
            GeminiContextLLM(
                settings.gemini_api_key.get_secret_value(),
                client=http_client,
            )
            if settings.gemini_api_key
            else OpenAIContextLLM(
                settings.openai_api_key.get_secret_value(),
                client=http_client,
            )
        )
        enricher = VietnameseContextualEnricher(llm_fn=context_llm)
        enriched_chunks = await enricher.enrich_chunks(raw_chunks)

        embedder = OpenAIEmbeddingClient(
            api_key=settings.openai_api_key.get_secret_value(),
            model=settings.embedding_model,
            client=http_client,
        )
        vectors = await embedder([c.contextualized_text for c in enriched_chunks])

    qdrant_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    qdrant = AsyncQdrantClient(url=settings.qdrant_url, api_key=qdrant_key)
    db = DatabaseManager(settings.async_database_url)
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        store = QdrantHybridStore(client=qdrant, db=db)
        await store.ensure_collection()
        return await store.upsert_chunks(enriched_chunks, vectors)
    finally:
        await qdrant.close()
        await db.dispose()


def main() -> None:
    cli = argparse.ArgumentParser(description="Ingest a Vietnamese audited BCTC PDF into Vesto.")
    cli.add_argument("--pdf", type=Path, required=True, help="Path to BCTC PDF file")
    cli.add_argument("--ticker", type=str, required=True, help="HOSE/HNX ticker (e.g. FPT)")
    cli.add_argument("--company", type=str, required=True, help="Vietnamese company name")
    cli.add_argument("--year", type=int, required=True, help="Fiscal year (e.g. 2025)")
    cli.add_argument("--report-type", type=str, default="AUDITED_ANNUAL")
    args = cli.parse_args()

    indexed = asyncio.run(
        ingest_single_pdf(
            pdf_path=args.pdf,
            ticker=args.ticker,
            company_name=args.company,
            fiscal_year=args.year,
            report_type=args.report_type,
        )
    )
    print(
        f"Successfully indexed {indexed} contextualized chunks for {args.ticker.upper()} FY{args.year}."
    )


if __name__ == "__main__":
    main()
