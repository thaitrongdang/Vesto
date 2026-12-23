"""Initial Vesto schema with 8 core tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_COL = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("ticker", sa.String(length=10), primary_key=True),
        sa.Column("exchange", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("icb_sector", sa.String(length=100), nullable=False),
        sa.Column("is_financial_sector", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("default_peer_ticker", sa.String(length=10), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_companies_icb_sector", "companies", ["icb_sector"])

    op.create_table(
        "ohlcv_daily",
        sa.Column("ticker", sa.String(length=10), primary_key=True),
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("open", sa.Double(), nullable=False),
        sa.Column("high", sa.Double(), nullable=False),
        sa.Column("low", sa.Double(), nullable=False),
        sa.Column("close", sa.Double(), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
    )

    op.create_table(
        "sector_rrg_snapshots",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("icb_sector", sa.String(length=100), nullable=False),
        sa.Column("rs_ratio", sa.Double(), nullable=False),
        sa.Column("rs_momentum", sa.Double(), nullable=False),
        sa.Column("quadrant", sa.String(length=20), nullable=False),
        sa.Column("breadth_above_ma50", sa.Double(), nullable=True),
        sa.Column("trail_5w", JSON_COL, nullable=False),
        sa.UniqueConstraint("snapshot_date", "icb_sector", name="uq_sector_rrg_date_sector"),
    )
    op.create_index(
        "ix_sector_rrg_snapshots_snapshot_date", "sector_rrg_snapshots", ["snapshot_date"]
    )

    op.create_table(
        "financial_snapshots",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "ticker",
            sa.String(length=10),
            sa.ForeignKey("companies.ticker", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_period", sa.String(length=10), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="VCI"),
        sa.Column("raw_vas_statements", JSON_COL, nullable=False),
        sa.Column("computed_ratios", JSON_COL, nullable=False),
        sa.Column("red_flags", JSON_COL, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "ticker", "fiscal_year", "fiscal_period", name="uq_financial_snapshot_period"
        ),
    )
    op.create_index("ix_financial_snapshots_ticker", "financial_snapshots", ["ticker"])

    op.create_table(
        "filing_chunks",
        sa.Column("chunk_id", sa.String(length=120), primary_key=True),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("report_type", sa.String(length=30), nullable=False),
        sa.Column("section_title", sa.String(length=255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("parser_engine", sa.String(length=20), nullable=False),
        sa.Column("context_prefix", sa.Text(), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("bbox", JSON_COL, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_filing_chunks_ticker_year", "filing_chunks", ["ticker", "fiscal_year"])

    op.create_table(
        "filing_diffs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        sa.Column("base_year", sa.Integer(), nullable=False),
        sa.Column("compare_year", sa.Integer(), nullable=False),
        sa.Column("diff_items", JSON_COL, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("ticker", "base_year", "compare_year", name="uq_filing_diff_years"),
    )
    op.create_index("ix_filing_diffs_ticker", "filing_diffs", ["ticker"])

    op.create_table(
        "news_articles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_news_articles_ticker_published", "news_articles", ["ticker", "published_at"]
    )

    op.create_table(
        "analysis_jobs",
        sa.Column("job_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("thread_id", sa.String(length=100), nullable=False),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        sa.Column("target_year", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("user_query", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("final_report", sa.Text(), nullable=True),
        sa.Column("confluence_rating", sa.String(length=40), nullable=True),
        sa.Column("stage1_errors_caught", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("critic_passed", sa.Boolean(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trace_id", sa.String(length=100), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Double(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_analysis_jobs_ticker", "analysis_jobs", ["ticker"])
    op.create_index("ix_analysis_jobs_thread_created", "analysis_jobs", ["thread_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_analysis_jobs_thread_created", table_name="analysis_jobs")
    op.drop_index("ix_analysis_jobs_ticker", table_name="analysis_jobs")
    op.drop_table("analysis_jobs")

    op.drop_index("ix_news_articles_ticker_published", table_name="news_articles")
    op.drop_table("news_articles")

    op.drop_index("ix_filing_diffs_ticker", table_name="filing_diffs")
    op.drop_table("filing_diffs")

    op.drop_index("ix_filing_chunks_ticker_year", table_name="filing_chunks")
    op.drop_table("filing_chunks")

    op.drop_index("ix_financial_snapshots_ticker", table_name="financial_snapshots")
    op.drop_table("financial_snapshots")

    op.drop_index("ix_sector_rrg_snapshots_snapshot_date", table_name="sector_rrg_snapshots")
    op.drop_table("sector_rrg_snapshots")

    op.drop_table("ohlcv_daily")

    op.drop_index("ix_companies_icb_sector", table_name="companies")
    op.drop_table("companies")
