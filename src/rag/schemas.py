"""Pydantic v2 contracts for parsed Vietnamese BCTC chunks, sparse vectors, and RAG retrieval."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ContentType = Literal["narrative", "table"]
ParserEngine = Literal["pdfplumber", "docling", "gemini_vision", "llamaparse"]


class ParsedChunk(BaseModel):
    """Single table or narrative chunk extracted from a Vietnamese audited BCTC PDF."""

    chunk_id: str
    ticker: str
    company_name: str
    fiscal_year: int
    report_type: str = "AUDITED_ANNUAL"
    section_title: str
    page_number: int = Field(ge=1)
    content_type: ContentType
    parser_engine: ParserEngine = "pdfplumber"
    context_prefix: str = ""
    content_markdown: str
    bbox: list[float] | None = None

    @property
    def contextualized_text(self) -> str:
        """Combine Anthropic-style context prefix with raw markdown for embedding & BM25."""
        if self.context_prefix:
            return f"{self.context_prefix}\n\n{self.content_markdown}"
        return self.content_markdown


class SparseVectorData(BaseModel):
    """Qdrant-compatible sparse lexical vector (indices + BM25 weights)."""

    indices: list[int] = Field(default_factory=list)
    values: list[float] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    """High-precision chunk returned by Hybrid RRF + Cross-Encoder Reranker."""

    chunk_id: str
    ticker: str
    fiscal_year: int
    page_number: int
    section_title: str
    content_type: ContentType
    parser_engine: str
    context_prefix: str = ""
    content_markdown: str
    bbox: list[float] | None = None
    rrf_score: float | None = None
    rerank_score: float
