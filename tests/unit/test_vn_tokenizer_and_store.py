"""Unit and integration tests for Vietnamese VAS BM25 tokenizer and Qdrant Hybrid Store."""

from __future__ import annotations

import pytest
from qdrant_client import AsyncQdrantClient
from sqlalchemy import select

from src.core.database import DatabaseManager
from src.core.models import Base, FilingChunk
from src.rag.schemas import ParsedChunk
from src.rag.vector_store import QdrantHybridStore
from src.rag.vn_tokenizer import build_bm25_sparse_vector, tokenize_vietnamese_financial


@pytest.mark.unit
def test_vietnamese_financial_tokenizer_preserves_vas_compounds_and_note_ids() -> None:
    """Vietnamese accounting compounds and Thuyết minh IDs must stay intact as single tokens."""
    text = (
        "Thuyết minh 18 (mục V.14): Vay ngắn hạn và nợ ngắn hạn tăng nhẹ, "
        "hàng tồn kho ổn định, không phát sinh phải thu khó đòi trọng yếu."
    )
    tokens = tokenize_vietnamese_financial(text)

    assert "thuyết_minh_18" in tokens
    assert "v_14" in tokens
    assert "vay_ngắn_hạn" in tokens
    assert "nợ_ngắn_hạn" in tokens
    assert "hàng_tồn_kho" in tokens
    assert "phải_thu_khó_đòi" in tokens


@pytest.mark.unit
def test_bm25_sparse_vector_is_deterministic_sorted_and_saturated() -> None:
    """Sparse vectorizer produces deterministic sorted indices with BM25 TF saturation."""
    v1 = build_bm25_sparse_vector("Thuyết minh 18 nợ ngắn hạn nợ ngắn hạn")
    v2 = build_bm25_sparse_vector("Thuyết minh 18 nợ ngắn hạn nợ ngắn hạn")
    assert v1 == v2
    assert v1.indices == sorted(set(v1.indices))
    assert all(w > 0.0 for w in v1.values)


@pytest.mark.unit
async def test_qdrant_hybrid_store_upserts_idempotently_and_filters_by_ticker_and_year() -> None:
    """Real Qdrant :memory: + SQLite async upsert preserves bbox and enforces strict pre-filters."""
    qdrant = AsyncQdrantClient(":memory:")
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        store = QdrantHybridStore(
            client=qdrant,
            db=db,
            collection_name="vesto_test_chunks",
            dense_dim=4,
        )
        await store.ensure_collection()

        chunks = [
            ParsedChunk(
                chunk_id="FPT_2025_P034_TBL18",
                ticker="FPT",
                company_name="CTCP FPT",
                fiscal_year=2025,
                section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
                page_number=34,
                content_type="table",
                context_prefix="<context>FPT FY2025 Trang 34 Thuyết minh 18 vay ngắn hạn.</context>",
                content_markdown="| Vay ngắn hạn | 14.210 tỷ |",
                bbox=[40.0, 210.0, 555.0, 465.0],
            ),
            ParsedChunk(
                chunk_id="FPT_2022_P030_OLD",
                ticker="FPT",
                company_name="CTCP FPT",
                fiscal_year=2022,
                section_title="Thuyết minh 18 năm cũ 2022",
                page_number=30,
                content_type="table",
                context_prefix="<context>FPT FY2022 dữ liệu cũ.</context>",
                content_markdown="| Vay ngắn hạn | 9.000 tỷ |",
            ),
            ParsedChunk(
                chunk_id="HPG_2025_P029_TBL12",
                ticker="HPG",
                company_name="Tập đoàn Hòa Phát",
                fiscal_year=2025,
                section_title="Thuyết minh 12 - Xây dựng cơ bản dở dang Dung Quất 2",
                page_number=29,
                content_type="table",
                context_prefix="<context>HPG FY2025 Trang 29 Dung Quất 2.</context>",
                content_markdown="| Dung Quất 2 | 64.300 tỷ |",
            ),
        ]
        dense_vectors = [
            [0.9, 0.1, 0.0, 0.0],
            [0.95, 0.05, 0.0, 0.0],  # Old year 2022 -> must be filtered out!
            [0.1, 0.9, 0.0, 0.0],  # Different ticker HPG -> must be filtered out!
        ]

        # Upsert twice to prove idempotency
        await store.upsert_chunks(chunks, dense_vectors)
        await store.upsert_chunks(chunks, dense_vectors)

        async with db.session() as session:
            saved = (await session.execute(select(FilingChunk))).scalars().all()
        assert len(saved) == 3

        hits = await store.hybrid_rrf_search(
            query_text="Thuyết minh 18 vay ngắn hạn của FPT",
            query_dense_vector=[0.9, 0.1, 0.0, 0.0],
            ticker="FPT",
            min_fiscal_year=2024,
            limit=5,
        )
        assert len(hits) == 1
        assert hits[0].chunk_id == "FPT_2025_P034_TBL18"
        assert hits[0].bbox == [40.0, 210.0, 555.0, 465.0]
        assert hits[0].page_number == 34
    finally:
        await qdrant.close()
        await db.dispose()
