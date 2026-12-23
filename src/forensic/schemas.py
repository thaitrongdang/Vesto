"""Pydantic v2 data contracts for Vesto's Forensic Analysis modules."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DiffChangeType = Literal["NEW_RISK_ADDED", "TONE_SHIFT", "RISK_REMOVED"]
DiffSeverity = Literal["LOW", "MEDIUM", "HIGH"]


class FilingChunkInput(BaseModel):
    """Normalized BCTC filing chunk input used for cross-year semantic alignment."""

    chunk_id: str
    ticker: str
    fiscal_year: int
    page_number: int
    section_title: str
    content_markdown: str
    content_type: Literal["narrative", "table"] = "narrative"


class YoYDiffSummaryItem(BaseModel):
    """Single structured audit implication returned by the batched LLM summarizer."""

    item_index: int = Field(..., ge=0)
    severity: DiffSeverity
    investment_implication: str = Field(..., min_length=1)


class YoYDiffItem(BaseModel):
    """Single forensic change between base_year and compare_year audited BCTC footnotes."""

    change_type: DiffChangeType
    section_title: str
    base_chunk_id: str | None = None
    compare_chunk_id: str | None = None
    base_page: int | None = None
    compare_page: int | None = None
    old_text: str | None = None
    new_text: str | None = None
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    severity: DiffSeverity
    investment_implication: str


class YoYDiffReport(BaseModel):
    """Complete semantic YoY footnote diff report persisted in Postgres `filing_diffs`."""

    ticker: str
    base_year: int
    compare_year: int
    from_cache: bool = False
    total_base_chunks: int = 0
    total_compare_chunks: int = 0
    items: list[YoYDiffItem] = Field(default_factory=list)
