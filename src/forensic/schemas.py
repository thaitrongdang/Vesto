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


MetricUnit = Literal["ratio", "percent", "times", "billion_vnd"]
MetricCategory = Literal["profitability", "liquidity", "leverage", "cash_flow", "growth"]


class PeerCompanySnapshot(BaseModel):
    """Deterministic VAS snapshot input for one company in an ICB peer group."""

    ticker: str
    company_name: str
    icb_sector: str
    is_financial_sector: bool = False
    fiscal_year: int
    fiscal_period: str = "FY"
    computed_ratios: dict[str, float | None] = Field(default_factory=dict)
    red_flags: list[dict[str, object]] = Field(default_factory=list)


class PeerCompanySummary(BaseModel):
    """Compact header profile for each peer column in the comparison matrix."""

    ticker: str
    company_name: str
    icb_sector: str
    is_financial_sector: bool
    red_flags_count: int = 0
    high_severity_flags_count: int = 0
    red_flag_codes: list[str] = Field(default_factory=list)


class PeerMetricRow(BaseModel):
    """Deterministic cross-company row for a single VAS ratio or growth metric."""

    metric: str
    label_vi: str
    category: MetricCategory
    unit: MetricUnit
    higher_is_better: bool
    values: dict[str, float | None]
    peer_median: float | None = None
    leader_ticker: str | None = None
    laggard_ticker: str | None = None
    spread: float | None = None
    primary_delta_vs_median: float | None = None


class PeerComparisonReport(BaseModel):
    """Full deterministic ICB Peer Comparison matrix (zero LLM math)."""

    primary_ticker: str
    fiscal_year: int
    fiscal_period: str = "FY"
    is_valid_comparison: bool = True
    same_icb_sector: bool = True
    blocked_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)
    peers: list[PeerCompanySummary] = Field(default_factory=list)
    metrics: list[PeerMetricRow] = Field(default_factory=list)
    quantitative_highlights: list[str] = Field(default_factory=list)
