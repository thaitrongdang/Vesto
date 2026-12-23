# Changelog

All notable changes to **Vesto** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **PR #2 (`feat/vnstock-sync-and-vas-quant`) — Phase 1 Vietnam Market Sync & VAS Quant Engine:**
  - Built pure-async `VietnamMarketAdapter` (`DNSE Entrade` OHLCV for stocks & `VNINDEX`, `Vietcap IQ` multi-year VAS statements, `Vietcap` symbol listings, `Simplize` ICB sector profiles) with rate limiting and exponential-backoff retries.
  - Built `VASAccountMapper` normalizing raw VND & negative sign conventions (`COGS`, `Interest Expense`, `CapEx`) into Billion VND and Strategy Pattern (`NonFinancialVASStrategy` vs `BankVASStrategy` guard).
  - Implemented deterministic 12 VAS ratios, YoY growth (`|prev|`), and 5 Vietnam-specific red flags (distinguishing CapEx-driven negative FCF from OCF earnings-quality divergence), verified against live FY2025 VN30 filings (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`, `VCB`).
  - Added fault-isolated `VietnamNewsFetcher` (CafeF + Vietstock RSS with SHA-256 deduplication and Vietnamese ticker alias tagging) and idempotent `MarketSyncService` + `APScheduler` (`15:15` Mon–Fri HOSE sync, `30m` News sync in `Asia/Ho_Chi_Minh`).

## [0.1.0-alpha] - 2026-12-23

### Added
- **PR #1 (`chore/bootstrap-infra-and-ci`) — Phase 0 Foundation:**
  - Bootstrapped Python 3.12 project managed by `uv` with strict `ruff`, `mypy`, and `pytest-asyncio` configuration.
  - Added local 3-service Docker Compose (`PostgreSQL 16`, `Qdrant`, `Redis 7`) with healthchecks, Pydantic v2 `Settings` (Neon `asyncpg` normalization + zero-Docker SQLite local mode), and async transactional `DatabaseManager`.
  - Implemented all 8 core SQLAlchemy 2.0 ORM models (`companies`, `ohlcv_daily`, `sector_rrg_snapshots`, `financial_snapshots`, `filing_chunks`, `filing_diffs`, `news_articles`, `analysis_jobs`) with PostgreSQL `JSONB`/`TIMESTAMPTZ` support and reversible Alembic initial migration (`0001_initial_schema`).
  - Configured GitHub Actions CI pipeline (`ruff`, `mypy`, `pytest` with coverage, Alembic SQL verification) and Pull Request template.
