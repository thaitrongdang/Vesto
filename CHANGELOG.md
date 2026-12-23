# Changelog

All notable changes to **Vesto** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **PR #1 (`chore/bootstrap-infra-and-ci`) — Phase 0 Foundation:**
  - Bootstrapped Python 3.12 project managed by `uv` with strict `ruff`, `mypy`, and `pytest-asyncio` configuration.
  - Added local 3-service Docker Compose (`PostgreSQL 16`, `Qdrant`, `Redis 7`) with healthchecks, Pydantic v2 `Settings` (Neon `asyncpg` normalization + zero-Docker SQLite local mode), and async transactional `DatabaseManager`.
  - Implemented all 8 core SQLAlchemy 2.0 ORM models (`companies`, `ohlcv_daily`, `sector_rrg_snapshots`, `financial_snapshots`, `filing_chunks`, `filing_diffs`, `news_articles`, `analysis_jobs`) with PostgreSQL `JSONB`/`TIMESTAMPTZ` support and reversible Alembic initial migration (`0001_initial_schema`).
  - Configured GitHub Actions CI pipeline (`ruff`, `mypy`, `pytest` with coverage, Alembic SQL verification) and Pull Request template.
