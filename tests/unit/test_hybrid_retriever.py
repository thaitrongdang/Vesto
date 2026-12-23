"""Unit and end-to-end offline tests for HybridFinancialRetriever, OpenAI Embeddings, and Cohere Rerank 3.5."""

from __future__ import annotations

import httpx
import pytest
from qdrant_client import AsyncQdrantClient

from src.rag.hybrid_retriever import (
    CohereReranker,
    HybridFinancialRetriever,
    OpenAIEmbeddingClient,
)
from src.rag.schemas import ParsedChunk
from src.rag.vector_store import QdrantHybridStore


async def _fake_embedder(texts: list[str]) -> list[list[float]]:
    """Deterministic 4-dim toy embeddings based on Vietnamese financial keywords."""
    vectors: list[list[float]] = []
    for t in texts:
        low = t.lower()
        vectors.append(
            [
                1.0 if ("vay" in low or "nợ" in low or "18" in low) else 0.1,
                1.0 if ("tồn kho" in low or "hrc" in low) else 0.1,
                1.0 if ("doanh thu" in low or "xuất khẩu" in low) else 0.1,
                0.2,
            ]
        )
    return vectors


@pytest.mark.unit
async def test_openai_embedding_client_batches_and_preserves_index_order() -> None:
    """OpenAI embedding client respects returned `index` ordering across batches."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        assert "text-embedding-3-small" in body
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        embedder = OpenAIEmbeddingClient(api_key="test-key", client=client, batch_size=2)
        vecs = await embedder(["first", "second"])

    assert vecs == [[1.0, 0.0], [0.0, 1.0]]


@pytest.mark.unit
async def test_cohere_reranker_filters_chunks_below_035_threshold() -> None:
    """Cohere Rerank 3.5 must strictly discard noise chunks scoring below min_score (0.35)."""

    def cohere_handler(request: httpx.Request) -> httpx.Response:
        assert "api.cohere.com/v2/rerank" in str(request.url)
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": 0, "relevance_score": 0.94},
                    {"index": 1, "relevance_score": 0.21},  # Below 0.35 -> MUST BE DROPPED!
                ]
            },
        )

    qdrant = AsyncQdrantClient(":memory:")
    try:
        store = QdrantHybridStore(client=qdrant, collection_name="test_rerank", dense_dim=4)
        await store.ensure_collection()
        chunks = [
            ParsedChunk(
                chunk_id="FPT_2025_P034_TBL18",
                ticker="FPT",
                company_name="CTCP FPT",
                fiscal_year=2025,
                section_title="Thuyết minh 18 - Vay ngắn hạn",
                page_number=34,
                content_type="table",
                context_prefix="<context>FPT FY2025 vay ngắn hạn.</context>",
                content_markdown="| Vay ngắn hạn | 14.210 tỷ |",
            ),
            ParsedChunk(
                chunk_id="FPT_2025_P005_NAR01",
                ticker="FPT",
                company_name="CTCP FPT",
                fiscal_year=2025,
                section_title="Thông tin chung về trụ sở",
                page_number=5,
                content_type="narrative",
                context_prefix="<context>FPT địa chỉ văn phòng.</context>",
                content_markdown="Trụ sở chính đặt tại Cầu Giấy, Hà Nội.",
            ),
        ]
        await store.upsert_chunks(
            chunks, await _fake_embedder([c.contextualized_text for c in chunks])
        )

        async with httpx.AsyncClient(transport=httpx.MockTransport(cohere_handler)) as client:
            reranker = CohereReranker(api_key="test-cohere-key", client=client, min_score=0.35)
            retriever = HybridFinancialRetriever(
                store=store,
                embed_fn=_fake_embedder,
                reranker=reranker,
            )
            results = await retriever.retrieve(
                queries=["Thuyết minh 18 vay ngắn hạn FPT", "nợ vay ngân hàng FPT"],
                ticker="FPT",
                target_year=2025,
                top_k=5,
            )

        assert len(results) == 1
        assert results[0].chunk_id == "FPT_2025_P034_TBL18"
        assert results[0].rerank_score == pytest.approx(0.94)
    finally:
        await qdrant.close()


@pytest.mark.unit
async def test_hybrid_retriever_falls_back_gracefully_when_cohere_errors() -> None:
    """When Cohere Rerank fails (503), retriever degrades gracefully to Qdrant RRF ranking."""

    def failing_cohere(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Cohere overloaded")

    qdrant = AsyncQdrantClient(":memory:")
    try:
        store = QdrantHybridStore(client=qdrant, collection_name="test_fallback", dense_dim=4)
        await store.ensure_collection()
        chunks = [
            ParsedChunk(
                chunk_id="HPG_2025_P022_TBL09",
                ticker="HPG",
                company_name="Hòa Phát",
                fiscal_year=2025,
                section_title="Thuyết minh 09 - Hàng tồn kho",
                page_number=22,
                content_type="table",
                context_prefix="<context>HPG FY2025 hàng tồn kho.</context>",
                content_markdown="| Hàng tồn kho | 41.800 tỷ |",
            )
        ]
        await store.upsert_chunks(
            chunks, await _fake_embedder([c.contextualized_text for c in chunks])
        )

        async with httpx.AsyncClient(transport=httpx.MockTransport(failing_cohere)) as client:
            reranker = CohereReranker(api_key="test-cohere-key", client=client)
            retriever = HybridFinancialRetriever(
                store=store,
                embed_fn=_fake_embedder,
                reranker=reranker,
            )
            results = await retriever.retrieve(
                queries=["Hàng tồn kho HPG năm 2025"],
                ticker="HPG",
                target_year=2025,
                top_k=5,
            )

        assert len(results) == 1
        assert results[0].chunk_id == "HPG_2025_P022_TBL09"
    finally:
        await qdrant.close()
