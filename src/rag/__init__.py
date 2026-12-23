"""Dual-mode Vietnamese BCTC PDF parsing, Anthropic Contextual Retrieval, and Hybrid RAG."""

from src.rag.contextualizer import (
    GeminiContextLLM,
    OpenAIContextLLM,
    VietnameseContextualEnricher,
    build_deterministic_context_prefix,
)
from src.rag.pdf_parser import (
    DualModeVietnamesePDFParser,
    GeminiVisionOCRBackend,
    table_rows_to_markdown,
)
from src.rag.schemas import ParsedChunk, RetrievedChunk, SparseVectorData

__all__ = [
    "DualModeVietnamesePDFParser",
    "GeminiContextLLM",
    "GeminiVisionOCRBackend",
    "OpenAIContextLLM",
    "ParsedChunk",
    "RetrievedChunk",
    "SparseVectorData",
    "VietnameseContextualEnricher",
    "build_deterministic_context_prefix",
    "table_rows_to_markdown",
]
