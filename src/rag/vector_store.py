"""Qdrant Cloud / Local Hybrid Vector Store (Dense + Vietnamese BM25 Sparse + Native RRF)."""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from qdrant_client import AsyncQdrantClient, models

from src.core.database import DatabaseManager
from src.core.models import FilingChunk
from src.rag.schemas import ContentType, ParsedChunk, RetrievedChunk
from src.rag.vn_tokenizer import build_bm25_sparse_vector

logger = structlog.get_logger(__name__)

VESTO_UUID_NAMESPACE = uuid.UUID("7f3b4a10-9c2d-4e88-8b5a-3d6f9e2c1a01")
DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"


def chunk_id_to_point_id(chunk_id: str) -> str:
    """Map a human-readable chunk_id deterministically to a UUIDv5 Qdrant point ID."""
    return str(uuid.uuid5(VESTO_UUID_NAMESPACE, chunk_id))


class QdrantHybridStore:
    """Dual-storage index writing intact BCTC chunks to Qdrant (Dense+Sparse) and Postgres."""

    def __init__(
        self,
        *,
        client: AsyncQdrantClient,
        db: DatabaseManager | None = None,
        collection_name: str = "vesto_bctc_chunks",
        dense_dim: int = 1536,
    ) -> None:
        self._client = client
        self._db = db
        self._collection_name = collection_name
        self._dense_dim = dense_dim

    @property
    def collection_name(self) -> str:
        return self._collection_name

    async def ensure_collection(self) -> None:
        """Create hybrid collection (Dense Cosine + Sparse BM25 IDF) and payload indexes."""
        exists = await self._client.collection_exists(self._collection_name)
        if not exists:
            await self._client.create_collection(
                collection_name=self._collection_name,
                vectors_config={
                    DENSE_VECTOR_NAME: models.VectorParams(
                        size=self._dense_dim,
                        distance=models.Distance.COSINE,
                    )
                },
                sparse_vectors_config={
                    SPARSE_VECTOR_NAME: models.SparseVectorParams(
                        modifier=models.Modifier.IDF,
                    )
                },
            )

        # Create payload pre-filter indexes (best-effort; local :memory: ignores gracefully)
        for field_name, field_schema in (
            ("ticker", models.PayloadSchemaType.KEYWORD),
            ("fiscal_year", models.PayloadSchemaType.INTEGER),
            ("content_type", models.PayloadSchemaType.KEYWORD),
        ):
            try:
                await self._client.create_payload_index(
                    collection_name=self._collection_name,
                    field_name=field_name,
                    field_schema=field_schema,
                )
            except Exception as exc:
                logger.debug("payload_index_skipped", field=field_name, reason=str(exc))

    async def upsert_chunks(
        self,
        chunks: list[ParsedChunk],
        dense_vectors: list[list[float]],
    ) -> int:
        """Idempotently upsert contextualized chunks into Qdrant and Postgres filing_chunks."""
        if len(chunks) != len(dense_vectors):
            raise ValueError(
                f"Chunk count ({len(chunks)}) must equal dense vector count ({len(dense_vectors)})"
            )
        if not chunks:
            return 0

        points: list[models.PointStruct] = []
        for chunk, dense_vec in zip(chunks, dense_vectors, strict=True):
            sparse = build_bm25_sparse_vector(chunk.contextualized_text)
            payload: dict[str, Any] = {
                "chunk_id": chunk.chunk_id,
                "ticker": chunk.ticker.upper(),
                "company_name": chunk.company_name,
                "fiscal_year": chunk.fiscal_year,
                "report_type": chunk.report_type,
                "section_title": chunk.section_title,
                "page_number": chunk.page_number,
                "content_type": chunk.content_type,
                "parser_engine": chunk.parser_engine,
                "context_prefix": chunk.context_prefix,
                "content_markdown": chunk.content_markdown,
                "bbox": chunk.bbox,
            }
            points.append(
                models.PointStruct(
                    id=chunk_id_to_point_id(chunk.chunk_id),
                    vector={
                        DENSE_VECTOR_NAME: dense_vec,
                        SPARSE_VECTOR_NAME: models.SparseVector(
                            indices=sparse.indices,
                            values=sparse.values,
                        ),
                    },
                    payload=payload,
                )
            )

        await self._client.upsert(collection_name=self._collection_name, points=points, wait=True)

        if self._db is not None:
            async with self._db.session() as session:
                for chunk in chunks:
                    existing = await session.get(FilingChunk, chunk.chunk_id)
                    if existing is None:
                        session.add(
                            FilingChunk(
                                chunk_id=chunk.chunk_id,
                                ticker=chunk.ticker.upper(),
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
                        existing.context_prefix = chunk.context_prefix
                        existing.content_markdown = chunk.content_markdown
                        existing.bbox = chunk.bbox
                        existing.parser_engine = chunk.parser_engine

        return len(chunks)

    async def hybrid_rrf_search(
        self,
        *,
        query_text: str,
        query_dense_vector: list[float],
        ticker: str,
        min_fiscal_year: int,
        prefetch_limit: int = 30,
        limit: int = 20,
    ) -> list[RetrievedChunk]:
        """Run Qdrant atomic Hybrid Search (Dense + Vietnamese BM25 Sparse) fused with native RRF."""
        sparse = build_bm25_sparse_vector(query_text)
        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="ticker", match=models.MatchValue(value=ticker.strip().upper())
                ),
                models.FieldCondition(key="fiscal_year", range=models.Range(gte=min_fiscal_year)),
            ]
        )

        prefetches: list[models.Prefetch] = [
            models.Prefetch(
                query=query_dense_vector,
                using=DENSE_VECTOR_NAME,
                filter=query_filter,
                limit=prefetch_limit,
            )
        ]
        if sparse.indices:
            prefetches.append(
                models.Prefetch(
                    query=models.SparseVector(indices=sparse.indices, values=sparse.values),
                    using=SPARSE_VECTOR_NAME,
                    filter=query_filter,
                    limit=prefetch_limit,
                )
            )

        response = await self._client.query_points(
            collection_name=self._collection_name,
            prefetch=prefetches,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )

        results: list[RetrievedChunk] = []
        for point in response.points:
            payload = point.payload or {}
            content_type_raw = str(payload.get("content_type", "narrative"))
            content_type: ContentType = "table" if content_type_raw == "table" else "narrative"
            score = round(float(point.score), 5)
            results.append(
                RetrievedChunk(
                    chunk_id=str(payload["chunk_id"]),
                    ticker=str(payload["ticker"]),
                    fiscal_year=int(payload["fiscal_year"]),
                    page_number=int(payload["page_number"]),
                    section_title=str(payload["section_title"]),
                    content_type=content_type,
                    parser_engine=str(payload.get("parser_engine", "pdfplumber")),
                    context_prefix=str(payload.get("context_prefix", "")),
                    content_markdown=str(payload["content_markdown"]),
                    bbox=payload.get("bbox"),
                    rrf_score=score,
                    rerank_score=score,
                )
            )
        return results
