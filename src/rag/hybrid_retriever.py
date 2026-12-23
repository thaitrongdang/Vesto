"""Async OpenAI Embeddings, Cohere Rerank 3.5, and Qdrant Native RRF Hybrid Retriever."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import structlog

from src.rag.schemas import RetrievedChunk
from src.rag.vector_store import QdrantHybridStore

logger = structlog.get_logger(__name__)

EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]

OPENAI_EMBEDDINGS_URL = "https://api.openai.com/v1/embeddings"
COHERE_RERANK_URL = "https://api.cohere.com/v2/rerank"


class OpenAIEmbeddingClient:
    """Async batched OpenAI text-embedding client via pure httpx."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "text-embedding-3-small",
        batch_size: int = 64,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._batch_size = max(1, batch_size)
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=30.0)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __call__(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        all_vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            response = await self._client.post(
                OPENAI_EMBEDDINGS_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": batch},
            )
            response.raise_for_status()
            rows: list[dict[str, Any]] = response.json().get("data") or []
            rows.sort(key=lambda item: int(item["index"]))
            all_vectors.extend([list(map(float, row["embedding"])) for row in rows])
        return all_vectors


class CohereReranker:
    """Multilingual Cross-Encoder reranker powered by Cohere Rerank 3.5 with threshold gate."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "rerank-v3.5",
        min_score: float = 0.35,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._min_score = min_score
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=20.0)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        *,
        top_n: int = 6,
    ) -> list[RetrievedChunk]:
        """Score (query, candidate) pairs via Cohere Rerank 3.5 and drop chunks < min_score."""
        if not candidates:
            return []

        documents = [f"{c.context_prefix}\n{c.content_markdown}".strip() for c in candidates]
        response = await self._client.post(
            COHERE_RERANK_URL,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._model,
                "query": query,
                "documents": documents,
                "top_n": min(top_n, len(documents)),
            },
        )
        response.raise_for_status()
        ranked_items: list[dict[str, Any]] = response.json().get("results") or []

        filtered: list[RetrievedChunk] = []
        for item in ranked_items:
            score = round(float(item["relevance_score"]), 4)
            if score < self._min_score:
                continue
            idx = int(item["index"])
            if 0 <= idx < len(candidates):
                filtered.append(candidates[idx].model_copy(update={"rerank_score": score}))

        filtered.sort(key=lambda c: c.rerank_score, reverse=True)
        return filtered[:top_n]


class HybridFinancialRetriever:
    """Multi-query Hybrid RAG orchestrator: Qdrant Dense+BM25 RRF -> Cohere Rerank 3.5."""

    def __init__(
        self,
        *,
        store: QdrantHybridStore,
        embed_fn: EmbedFn,
        reranker: CohereReranker | None = None,
    ) -> None:
        self._store = store
        self._embed_fn = embed_fn
        self._reranker = reranker

    async def retrieve(
        self,
        *,
        queries: list[str],
        ticker: str,
        target_year: int,
        top_k: int = 6,
        rrf_candidates: int = 20,
    ) -> list[RetrievedChunk]:
        """Run multi-query Hybrid RRF, deduplicate by chunk_id, and cross-encoder rerank."""
        clean_queries = [q.strip() for q in queries if q.strip()]
        if not clean_queries:
            return []

        query_vectors = await self._embed_fn(clean_queries)
        min_year = target_year - 1

        search_batches = await asyncio.gather(
            *(
                self._store.hybrid_rrf_search(
                    query_text=q,
                    query_dense_vector=vec,
                    ticker=ticker,
                    min_fiscal_year=min_year,
                    limit=rrf_candidates,
                )
                for q, vec in zip(clean_queries, query_vectors, strict=True)
            )
        )

        # Deduplicate across sub-queries keeping the highest RRF score per chunk_id
        deduped: dict[str, RetrievedChunk] = {}
        for batch in search_batches:
            for hit in batch:
                existing = deduped.get(hit.chunk_id)
                if existing is None or hit.rerank_score > existing.rerank_score:
                    deduped[hit.chunk_id] = hit

        candidates = sorted(deduped.values(), key=lambda c: c.rerank_score, reverse=True)[
            :rrf_candidates
        ]
        if not candidates:
            return []

        if self._reranker is None:
            return candidates[:top_k]

        combined_query = " | ".join(clean_queries)
        try:
            return await self._reranker.rerank(combined_query, candidates, top_n=top_k)
        except Exception as exc:
            logger.warning(
                "cohere_rerank_fallback_to_rrf",
                ticker=ticker,
                error=str(exc),
            )
            return candidates[:top_k]
