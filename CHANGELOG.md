# Changelog

All notable changes to **Vesto** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-24

### Added
- **PR #10 (`chore/production-deploy-and-release-v1`) — Phase 8 Zero-Cost Cloud Deploy & Official `v1.0.0` Portfolio Release:**
  - Added multi-stage non-root production `docker/Dockerfile.api` (Python 3.12 slim + `uv` production-only venv, stdlib healthcheck, Render 512 MB RAM safe, automatic `alembic upgrade head`) and tight `.dockerignore`.
  - Added Infrastructure-as-Code manifests: `render.yaml` (`vesto-api` web service + `vesto-daily-hose-sync` 15:30 Mon–Fri VN cron job in `singapore` region) and `frontend/vercel.json` (OWASP headers + `sin1` edge region).
  - Added idempotent `scripts/seed_production.py` CLI (`--mode full|daily`) seeding VN30 VAS statements, OHLCV, vectorized Polars Sector RRG snapshots, CafeF/Vietstock news, and verified audited Click-to-Verify BCTC chunks into PostgreSQL & Qdrant, verified by `tests/unit/test_seed_production.py`.
  - Hardened frontend production dependencies to `next@16.5.3` + `postcss@8.5.35` + ESLint 9 flat config (`0` vulnerabilities on `npm audit --omit=dev`) and updated GitHub Actions CI Node runtime to `22`.
  - Published final Senior Portfolio `README.md` with Mermaid 5-layer architecture diagram, exact empirical `VN-FinBench-50` 4-tier ablation & 3-year VN30 TA backtest tables, local quickstart, `$0/mo` cloud deploy runbook, and rollback plan; bumped backend & frontend versions to `1.0.0`.

## [0.9.0] - 2026-12-23

### Added
- **PR #9 (`feat/nextjs-workstation-and-charts-v5`) — Phase 7 Next.js 14 Interactive Workstation & TradingView Lightweight Charts v5:**
  - Scaffolded security-patched Next.js `14.2.35` App Router frontend (`TypeScript strict`, `TailwindCSS`, WAI-ARIA `tablist` navigation, semantic financial terminal tokens, React `ErrorBoundary`, and typed REST/SSE client in `frontend/lib/api.ts`).
  - Built **Tab 1 (`SectorRRGTab`)** featuring an interactive SVG JdK Relative Rotation Graph (4 quadrants + 5-week sector trails + `% > MA50` breadth) directly linked to a searchable VN30/HOSE quantitative screener with VAS Bank (`TT49`) indicators and 1-click transition to Tab 2.
  - Built **Tab 2 (`WorkstationTab`)** featuring multi-pane **TradingView Lightweight Charts v5 (`5.4.0`)** (Candlesticks, Ichimoku 9/26/52, VSA & confirmed Pivot markers, deterministic ATR Entry/SL/TP1/TP2 price lines, dedicated Volume & RSI(14) panes, `1D`/`1W` switch, leak-free `ResizeObserver` cleanup), **Live SSE LangGraph Visualizer**, zero-XSS React Markdown Memo + multi-turn **Copilot Chat** (`thread_id`), side-by-side **Click-to-Verify BCTC Viewer** (with PDF A4 bounding-box minimap), and **BYOD PDF Upload Modal**.
  - Built **Tab 3 (`ForensicTab`)** displaying the 2-Stage Critic audit log, filterable FY2024 vs FY2025 YoY BCTC footnote diffs, and deterministic ICB Peer Comparison matrix (including live VAS Bank vs Non-Financial guardrail demo).
  - Built **Tab 4 (`BenchmarkTab`)** rendering real `VN-FinBench-50` 4-tier ablation metrics (`96.28%` Faithfulness, `100.00%` Exact-Match, `CI EVAL GATE: PASSED`) and the 3-Year VN30 Walk-Forward TA Backtest dual SVG equity curve (`MaxDD -14.72% vs VN-Index -18.11%`).
  - Added `frontend-quality` job (`npm ci`, `eslint`, `tsc --noEmit`, `next build`) to `.github/workflows/ci.yml`.

## [0.6.0] - 2026-12-23

### Added
- **PR #8 (`eval/vn-finbench-50-and-ta-backtest`) — Phase 6 Dual Evaluation (`VN-FinBench-50` Ablation + 3Y VN30 TA Walk-Forward Backtest & CI Eval Gate):**
  - Curated open `VN-FinBench-50` dataset (`evaluation/datasets/vn_finbench_50.json`) grounded in live FY2024–FY2025 audited VN30 statements (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`: 15 table lookup, 15 VAS ratios/YoY, 12 footnote risks, 8 unanswerable traps) validated by Pydantic v2 schemas.
  - Built 4-tier RAG Ablation Runner (`evaluation/run_ablation.py`, `evaluation/metrics.py`) proving progression from Naive RAG (`60.82%` Faithfulness, `40.56%` Exact-Match, `0%` Refusal) to Full Vesto (`96.28%` Faithfulness, `100.00%` Exact-Match, `90.48%` Context Recall, `100.00%` Unanswerable Refusal, `4` Stage 1 catches) and enforced via `.github/workflows/eval-gate.yml` (`--assert-thresholds`).
  - Built strictly causal 3-Year VN30 Walk-Forward TA Backtest (`evaluation/run_ta_backtest.py`) with Zero Look-Ahead Bias proof, `open(T+1)` execution, HOSE `T+2.5` settlement, `0.25%` round-trip fees + sell PIT tax, live 3Y HOSE empirical report (`evaluation/ta_backtest_report.json`), and `GET /api/v1/benchmarks/report` API endpoint.

## [0.5.0] - 2026-12-23

### Added
- **PR #7 (`feat/fastapi-sse-gateway-and-langfuse`) — Phase 5 FastAPI SSE Streaming Gateway, Click-to-Verify API & Langfuse Observability:**
  - Implemented `VestoTracer` (`langfuse 5.3`) with `CallbackHandler`, 3 custom scores (`critic_first_pass`, `stage1_caught_math_error`, `ragas_faithfulness`), recursive secret-redacting telemetry mask, and clean offline no-op fallback.
  - Built FastAPI app factory with pure ASGI `SecurityAndBodyLimitMiddleware` (pre-parser 26 MiB body cap, strict regex `X-Request-ID`, CSP/HSTS/`no-store`/OWASP headers, production Swagger disable), strict CORS allowlist, optional constant-time Bearer/`X-API-Key` auth, Redis per-IP rate limiting (`429`), and `/health` probing Postgres/Qdrant/Redis + latest sync timestamps.
  - Added REST endpoints with Redis `HIT`/`MISS` caching and SQL pagination: `GET /api/v1/sectors/rrg`, `GET /api/v1/screener`, `GET /api/v1/chart/{ticker}?tf=1D|1W` (TradingView Lightweight Charts v5 format via `asyncio.to_thread`), `GET /api/v1/forensic/{ticker}/diff`, and `GET /api/v1/forensic/peers`.
  - Added SSE streaming endpoints (`POST /api/v1/analyze/stream`, `POST /api/v1/chat/stream`) with `recursion_limit=12`, 120s timeout, full 128-bit `thread_id`, and `analysis_jobs` persistence; Click-to-Verify chunk API (`GET /api/v1/filings/{ticker}/{year}/chunk/{chunk_id}`) scoped against cross-ticker IDOR; and hardened BYOD PDF upload (`POST /api/v1/ingest/document`) validating `%PDF-`, `%%EOF`, PyMuPDF readability, non-encryption, <=150 pages, <=25 MiB, isolated `byod_` chunk namespace, and bounded background semaphore.
  - Security-hardened all Gemini HTTP clients to send `x-goog-api-key` header instead of URL query parameters and escaped XML tag delimiters in `sanitize_user_query`.

## [0.4.0] - 2026-12-23

### Added
- **PR #6 (`feat/langgraph-multi-agent-and-2stage-critic`) — Phase 4 LangGraph Multi-Agent Orchestrator & 2-Stage Critic Guardrail:**
  - Defined `AgentState` (`operator.add` reducers for `messages` & `execution_logs`), `GraphNode` protocol, full Pydantic v2 structured output contracts (`RouterDecision`, `NewsBatchSentiment`, `SynthesisPayload`, `CriticIssue`, `CriticEvaluation`), and `TieredLLMFactory` (OpenAI + Google Gemini Tier 1/Tier 2 routing + `RetryPolicy`).
  - Built Hybrid Router/Planner (`FULL_REPORT` parallel 4-worker fan-out + `COPILOT_CHAT` ticker switching and minimal-worker subset routing) and 4 fault-isolated parallel workers (`quant_fa`, `hybrid_rag`, `news` batching 15 VN headlines in 1 LLM call, `quant_ta`).
  - Built FA × TA Confluence Synthesizer node with institutional Vietnamese prompts, structured claim extraction, automatic legal disclaimer enforcement, and retry self-correction mandate injection.
  - Built Two-Stage Critic Guardrail: Stage 1 `<20ms / $0` deterministic Python Verifier (`normalize_vn_unit`, VAS math `<=0.01%`, TA `0 < SL < Entry < TP1 < TP2` & `R:R` invariants, `[CITE:chunk_id]` whitelist) with Stage 2 short-circuit, plus Stage 2 LLM Semantic Auditor (`temperature=0.0`), proven via 4-class Adversarial Test Suite.
  - Compiled cyclic `StateGraph` (`Send` parallel fan-out, `max_retries=2` guard, `AsyncPostgresSaver` + `MemorySaver` offline fallback) verified end-to-end across self-correction and multi-turn `thread_id` chat integration tests.

- **PR #5 (`feat/forensic-yoy-diff-and-peer-compare`) — Phase 3B Forensic YoY BCTC Diff & Quantitative ICB Peer Comparator:**
  - Built `ForensicYoYDiffEngine` aligning consecutive audited BCTC footnotes via cosine similarity (dense embeddings or offline Vietnamese BM25 sparse fallback), classifying `NEW_RISK_ADDED`, `TONE_SHIFT`, and `RISK_REMOVED`, generating Vietnamese audit implications in a single batched structured LLM call (`OpenAIDiffSummarizer` / `GeminiDiffSummarizer` + deterministic fallback), and caching results idempotently in PostgreSQL `filing_diffs`.
  - Built deterministic `build_peer_comparison_matrix` and async `compare_peers_from_db` comparing 2–5 ICB peers strictly from persisted `financial_snapshots` (15 VAS ratios/growth metrics, direction-aware leaders/laggards, medians, spreads, red-flag tallies, Vietnamese highlights) with VAS compliance guards blocking mixed Bank vs Non-Financial comparisons.

## [0.3.0] - 2026-12-23

### Added
- **PR #4 (`feat/vietnamese-pdf-parser-and-hybrid-rag`) — Phase 3 Dual-Mode Vietnamese BCTC PDF Parser & Contextual Hybrid RAG:**
  - Built zero-bloat `DualModeVietnamesePDFParser` (`pdfplumber` + `pymupdf`) keeping financial tables intact as Markdown chunks with exact Click-to-Verify `bbox` coordinates, filtering table regions out of narrative text, and routing low-text scanned red-stamp pages to `GeminiVisionOCRBackend`.
  - Added Anthropic-style `VietnameseContextualEnricher` (`OpenAIContextLLM` / `GeminiContextLLM` with `asyncio.Semaphore` concurrency control and deterministic metadata fallback).
  - Implemented `vn_tokenizer` preserving Vietnamese VAS compound financial terms (*"nợ_ngắn_hạn"*, *"phải_thu_khó_đòi"*) and footnote IDs (`thuyết_minh_18`, `v_14`) into deterministic SHA-256 BM25 sparse vectors.
  - Built `QdrantHybridStore` dual-writing to Qdrant Dense+Sparse collections and PostgreSQL `filing_chunks` (UUIDv5 idempotent point IDs) with native `Prefetch` + `FusionQuery(Fusion.RRF)` and strict `ticker` / `fiscal_year` payload pre-filtering.
  - Added `OpenAIEmbeddingClient`, `CohereReranker` (`rerank-v3.5` with `min_score=0.35` noise gate), `HybridFinancialRetriever` (multi-query RRF + graceful fallback on reranker errors), and idempotent CLI `scripts/ingest_vn30_pdfs.py`.

## [0.2.0] - 2026-12-23

### Added
- **PR #3 (`feat/polars-sector-rrg-and-ta-engine`) — Phase 2 Polars Sector RRG, Cycle, Ichimoku, VSA & Confluence:**
  - Built vectorized `Polars` JdK Sector Rotation RRG engine vs `VNINDEX` (4 quadrants, 5-week trails, MA50 sector breadth, `<2s` for 10 sectors × 100 stocks).
  - Implemented Weekly Stan Weinstein 4-stage cycle classifier and zero-look-ahead confirmed Pivot ZigZag (`scipy.signal.argrelextrema`).
  - Implemented Polars Ichimoku Kinko Hyo (9, 26, 52) with current vs future Kumo cloud, TK crosses, Chikou clearance, Kijun overextension %, and Lightweight Charts v5 time series.
  - Added quantitative VSA detector (5 patterns: `STOPPING_VOLUME`, `NO_SUPPLY`, `POCKET_PIVOT_BREAKOUT`, `UPTHRUST_DISTRIBUTION`, `EFFORT_VS_RESULT_WARN`) safe against HOSE hard ceiling/floor candles (`High == Low`).
  - Added deterministic ATR(14) trade setup calculator (`0 < SL < Entry < Target`, `R:R`), 5-state FA × TA Confluence classifier, and unified `run_technical_analysis` facade verified on live HOSE data.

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
