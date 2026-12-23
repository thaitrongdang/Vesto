"""Dual-mode Vietnamese BCTC PDF parsing, Anthropic Contextual Retrieval, and Hybrid RAG."""

from src.rag.contextualizer import (
    GeminiContextLLM,
    OpenAIContextLLM,
    VietnameseContextualEnricher,
    build_deterministic_context_prefix,
)
from src.rag.hybrid_retriever import (
    CohereReranker,
    HybridFinancialRetriever,
    OpenAIEmbeddingClient,
)
from src.rag.pdf_parser import (
    DualModeVietnamesePDFParser,
    GeminiVisionOCRBackend,
    table_rows_to_markdown,
)
from src.rag.schemas import ParsedChunk, RetrievedChunk, SparseVectorData
from src.rag.vector_store import QdrantHybridStore
from src.rag.vn_tokenizer import build_bm25_sparse_vector, tokenize_vietnamese_financial

__all__ = [
    "CohereReranker",
    "DualModeVietnamesePDFParser",
    "GeminiContextLLM",
    "GeminiVisionOCRBackend",
    "HybridFinancialRetriever",
    "OpenAIContextLLM",
    "OpenAIEmbeddingClient",
    "ParsedChunk",
    "QdrantHybridStore",
    "RetrievedChunk",
    "SparseVectorData",
    "VietnameseContextualEnricher",
    "build_bm25_sparse_vector",
    "build_deterministic_context_prefix",
    "table_rows_to_markdown",
    "tokenize_vietnamese_financial",
]
