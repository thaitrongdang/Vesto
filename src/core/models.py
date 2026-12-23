"""SQLAlchemy 2.0 ORM models for Vesto's 8 core tables."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONType = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base shared across all Vesto ORM models."""


class Company(Base):
    """Listed Vietnamese equities metadata and ICB sector classification."""

    __tablename__ = "companies"

    ticker: Mapped[str] = mapped_column(String(10), primary_key=True)
    exchange: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    icb_sector: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    is_financial_sector: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_peer_ticker: Mapped[str | None] = mapped_column(String(10), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    financial_snapshots: Mapped[list[FinancialSnapshot]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class OHLCVDaily(Base):
    """Daily OHLCV price history synced after HOSE/HNX market close (15:15 VN)."""

    __tablename__ = "ohlcv_daily"

    ticker: Mapped[str] = mapped_column(String(10), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Double, nullable=False)
    high: Mapped[float] = mapped_column(Double, nullable=False)
    low: Mapped[float] = mapped_column(Double, nullable=False)
    close: Mapped[float] = mapped_column(Double, nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SectorRRGSnapshot(Base):
    """Relative Rotation Graph (JdK RS-Ratio & RS-Momentum) snapshot per ICB sector."""

    __tablename__ = "sector_rrg_snapshots"
    __table_args__ = (
        UniqueConstraint("snapshot_date", "icb_sector", name="uq_sector_rrg_date_sector"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    icb_sector: Mapped[str] = mapped_column(String(100), nullable=False)
    rs_ratio: Mapped[float] = mapped_column(Double, nullable=False)
    rs_momentum: Mapped[float] = mapped_column(Double, nullable=False)
    quadrant: Mapped[str] = mapped_column(String(20), nullable=False)
    breadth_above_ma50: Mapped[float | None] = mapped_column(Double, nullable=True)
    trail_5w: Mapped[list[Any]] = mapped_column(JSONType, nullable=False)


class FinancialSnapshot(Base):
    """Normalized VAS financial statements, deterministic ratios, and VN red flags."""

    __tablename__ = "financial_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "ticker", "fiscal_year", "fiscal_period", name="uq_financial_snapshot_period"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticker: Mapped[str] = mapped_column(
        String(10), ForeignKey("companies.ticker", ondelete="CASCADE"), nullable=False, index=True
    )
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[str] = mapped_column(String(10), nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="VCI", nullable=False)
    raw_vas_statements: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    computed_ratios: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    red_flags: Mapped[list[Any]] = mapped_column(JSONType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="financial_snapshots")


class FilingChunk(Base):
    """Parsed Vietnamese audited BCTC PDF chunks with bbox anchors for Click-to-Verify."""

    __tablename__ = "filing_chunks"
    __table_args__ = (Index("ix_filing_chunks_ticker_year", "ticker", "fiscal_year"),)

    chunk_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(10), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    report_type: Mapped[str] = mapped_column(String(30), nullable=False)
    section_title: Mapped[str] = mapped_column(String(255), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(20), nullable=False)
    parser_engine: Mapped[str] = mapped_column(String(20), nullable=False)
    context_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    bbox: Mapped[list[float] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class FilingDiff(Base):
    """Pre-computed semantic YoY footnote diff between consecutive audited filings."""

    __tablename__ = "filing_diffs"
    __table_args__ = (
        UniqueConstraint("ticker", "base_year", "compare_year", name="uq_filing_diff_years"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticker: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    base_year: Mapped[int] = mapped_column(Integer, nullable=False)
    compare_year: Mapped[int] = mapped_column(Integer, nullable=False)
    diff_items: Mapped[list[Any]] = mapped_column(JSONType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class NewsArticle(Base):
    """Deduplicated Vietnamese market news & corporate events synced via RSS and vnstock."""

    __tablename__ = "news_articles"
    __table_args__ = (Index("ix_news_articles_ticker_published", "ticker", "published_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticker: Mapped[str] = mapped_column(String(10), nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)


class AnalysisJob(Base):
    """Execution telemetry and output archive for every LangGraph FA x TA run."""

    __tablename__ = "analysis_jobs"
    __table_args__ = (Index("ix_analysis_jobs_thread_created", "thread_id", "created_at"),)

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    thread_id: Mapped[str] = mapped_column(String(100), nullable=False)
    ticker: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    target_year: Mapped[int] = mapped_column(Integer, nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    user_query: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    final_report: Mapped[str | None] = mapped_column(Text, nullable=True)
    confluence_rating: Mapped[str | None] = mapped_column(String(40), nullable=True)
    stage1_errors_caught: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    critic_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_usd: Mapped[float | None] = mapped_column(Double, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
