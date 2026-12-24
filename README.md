# Vesto — Vietnam FA × TA Multi-Agent Financial Intelligence Platform

> **Deterministic Math for Truth · Agentic LLMs for Reasoning · Click-to-Verify for Trust**

[![Live Demo](https://img.shields.io/badge/Live_Demo-vesto--green.vercel.app-10b981?style=flat-square)](https://vesto-green.vercel.app)
[![API Health](https://img.shields.io/badge/API_Health-Render_Singapore_(Live)-0ea5e9?style=flat-square)](https://vesto-api-ymsd.onrender.com/health)
[![CI](https://img.shields.io/badge/CI-Python_3.12_%2B_Next.js_16-0ea5e9?style=flat-square)](#engineering-verification--ci)
[![Eval Gate](https://img.shields.io/badge/VN--FinBench--50_Eval_Gate-PASSED_(100%25_Exact--Match)-10b981?style=flat-square)](#dual-empirical-evaluation)
[![Release](https://img.shields.io/badge/Release-v1.0.1-0f172a?style=flat-square)](CHANGELOG.md)
[![Market](https://img.shields.io/badge/Market-HOSE_%2F_HNX_(VAS_TT200)-f59e0b?style=flat-square)](#core-engineering-pillars)

**Live Production Workstation:** https://vesto-green.vercel.app  
**Live Backend Health Check:** https://vesto-api-ymsd.onrender.com/health *(Render Free tier may take ~30s on first cold wake)*

**Vesto** is an end-to-end production AI financial due diligence and quantitative analysis workstation purpose-built for the **Vietnam Stock Market (`HOSE` / `HNX`)**. Rather than letting LLMs guess financial ratios or invent trading levels, Vesto separates concerns cleanly: **100% deterministic Python/Polars engines** compute all VAS financial ratios, red flags, sector rotation, and technical levels, while a **LangGraph multi-agent system** backed by **Contextual Hybrid RAG** and a **2-Stage Critic Guardrail** synthesizes institutional memos with **Click-to-Verify** PDF coordinates.

---

## System Architecture (5-Layer Production Design)

```mermaid
flowchart TD
    subgraph L1["1. Automated Market & Filing Ingestion (Zero-Upload Default)"]
        DNSE["DNSE Entrade OHLCV + VNINDEX"] --> SYNC["MarketSyncService & APScheduler (15:15 VN)"]
        VCI["Vietcap IQ VAS Statements (TT200/TT49)"] --> SYNC
        RSS["CafeF & Vietstock RSS (30m Dedup)"] --> SYNC
        PDF["Audited BCTC PDFs + BYOD Upload (<=25MB)"] --> PARSER["Dual-Mode PDF Parser (pdfplumber + PyMuPDF + Gemini Vision)"]
    end

    subgraph L2["2. Storage, Caching & Hybrid Retrieval"]
        SYNC --> PG[("PostgreSQL 16 / Neon (8 Tables + Checkpointer)")]
        PARSER --> CTX["Anthropic Contextual Enricher + VN VAS Tokenizer"]
        CTX --> PG
        CTX --> QD[("Qdrant Hybrid Store (Dense + VN BM25 RRF)")]
        QD --> RERANK["Cohere Rerank 3.5 (>=0.35 Noise Gate)"]
        REDIS[("Redis 7 / Upstash (Cache + Rate Limit)")]
    end

    subgraph L3["3. Deterministic Quant Engines (Zero LLM Math)"]
        PG --> FA["VAS Quant Engine (TT200 vs Bank TT49 Guard, 12 Ratios, 5 Red Flags)"]
        PG --> TA["Polars TA Engine (JdK RRG, Weinstein Cycle, Ichimoku, VSA, ATR Setup)"]
        PG --> FORENSIC["Forensic YoY BCTC Diff & Deterministic ICB Peer Matrix"]
    end

    subgraph L4["4. LangGraph Multi-Agent Orchestrator & 2-Stage Critic"]
        ROUTER["Hybrid Router (FULL_REPORT / COPILOT_CHAT)"] --> W1["2A · VAS Quant"]
        ROUTER --> W2["2B · Hybrid RAG"]
        ROUTER --> W3["2C · VN News Batch"]
        ROUTER --> W4["2D · Polars TA"]
        W1 & W2 & W3 & W4 --> SYNTH["FA x TA Confluence Synthesizer"]
        SYNTH --> S1["Stage 1 Python Verifier (<20ms / $0: VAS <=0.01%, SL<Entry<TP, CITE)"]
        S1 -- "Caught Error (max 2 retries)" --> SYNTH
        S1 -- "Pass" --> S2["Stage 2 Semantic Critic (temp=0.0 Fail-Closed)"]
        S2 -- "Pass" --> OUT["Verified Memo / Copilot Reply + Langfuse Trace"]
    end

    subgraph L5["5. FastAPI SSE Gateway & Next.js App Router Workstation"]
        OUT --> API["FastAPI ASGI (OWASP Headers, SSE, Click-to-Verify, BYOD Upload)"]
        REDIS --> API
        API --> UI["Next.js 16 Workstation (JdK RRG SVG · TradingView Charts v5 · PDF BBox · Benchmarks)"]
    end
```

---

## Dual Empirical Evaluation

Every benchmark figure below is reproducibly generated from real audited VN30 filings (`Vietcap IQ`) and real 3-year HOSE daily OHLCV (`DNSE Entrade`) — stored in [evaluation/ablation_report.json](evaluation/ablation_report.json), [evaluation/ta_backtest_report.json](evaluation/ta_backtest_report.json), and served live at `GET /api/v1/benchmarks/report`.

### 1. `VN-FinBench-50` 4-Tier RAG Ablation (CI Eval Gate: **PASSED**)

50 real FY2024–FY2025 audited BCTC questions across `FPT`, `HPG`, `MWG`, `VNM`, and `PNJ` (*15 intact table lookups, 15 VAS ratios/YoY, 12 footnote risk disclosures, 8 unanswerable anti-hallucination traps*):

| Architecture Tier | Faithfulness | Numerical Exact-Match | Context Recall | Unanswerable Refusal | P95 Latency (ms) | Est. Cost / Query | Stage 1 Catches |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tier 1:** Naive RAG (Fixed-Char Split, No Filter) | 60.82% | 40.56% | 83.33% | 0.00% | 0.51 | `$0.008` | 0 |
| **Tier 2:** Intact Tables + VN BM25 Hybrid RRF | 75.10% | 83.33% | 100.00% | 0.00% | 1.18 | `$0.011` | 0 |
| **Tier 3:** + Contextual Retrieval + Rerank 3.5 (`>=0.35` Gate) | 84.31% | 75.00% | 90.48% | 100.00% | 5.59 | `$0.016` | 0 |
| **Tier 4: Full Vesto (+ VAS Quant + 2-Stage Critic)** | **96.28%** | **100.00%** | **90.48%** | **100.00%** | **5.02** | **`$0.022`** | **4** |

> Enforced automatically on every PR by [.github/workflows/eval-gate.yml](.github/workflows/eval-gate.yml) (`Faithfulness >= 95%`, `Exact-Match >= 98%`, `Context Recall >= 88%`, `Refusal >= 95%`).

### 2. 3-Year VN30 Walk-Forward TA Backtest (Real HOSE Data · Net 0.25% Fees/Tax)

Strictly causal walk-forward test (`2023-12-15` → `2026-12-23`, 10 VN30 non-financials vs `VNINDEX`) enforcing **Zero Look-Ahead Bias** (proven by unit test in [tests/unit/test_ta_backtest.py](tests/unit/test_ta_backtest.py)), next-day `open(T+1)` execution, HOSE `T+2.5` settlement (`min 3 sessions`), and `0.25%` round-trip brokerage + sell PIT tax:

| Metric | Pure TA Walk-Forward (Net 0.25%) | VN-Index Buy & Hold |
| :--- | :---: | :---: |
| **Total Trades** | 39 | — |
| **Win Rate** | 33.33% | — |
| **Avg Win / Avg Loss (Payoff Ratio)** | `+10.49%` / `-5.53%` (**1.90x**) | — |
| **Expectancy / Trade (Net)** | `-0.19%` | — |
| **Profit Factor** | `0.95` | — |
| **Max Drawdown** | **14.72%** | `18.11%` |
| **Cumulative Return (25% slot sizing)** | `-2.80%` | `+45.66%` |

> **Transparent Quantitative Takeaway:** Un-curve-fitted pure TA breakouts cut maximum drawdown below `VN-Index` (`14.72%` vs `18.11%`) with a healthy `1.90x` win/loss payoff ratio, yet underperform narrow large-cap index rallies during sideways consolidations. This directly validates Vesto's architectural thesis: pairing **Deterministic VAS Fundamentals + Forensic BCTC Red Flags + Top-Down RRG** with **TA Risk Management** instead of relying on standalone indicators.

---

## Core Engineering Pillars

- **Zero-Hallucination VAS Accounting (`src/quant_fa/`):** Normalizes Vietnam Circular `TT200/2014/TT-BTC` sign conventions into Billion VND, separates **Non-Financial** vs **Bank (`TT49/2014/TT-NHNN`)** via Strategy Pattern (blocking invalid cross-type peer comparisons), and computes 12 ratios + 5 VN-specific red flags deterministically.
- **Vectorized Polars Top-Down TA (`src/quant_ta/`):** Computes JdK Sector Rotation RRG (4 quadrants + 5-week trails + `% > MA50` breadth), weekly Stan Weinstein 4-stage cycles, zero-look-ahead Pivot ZigZag, Ichimoku Kinko Hyo (9/26/52), 5 quantitative VSA signals safe on HOSE ceiling/floor bars (`High == Low`), and ATR(14) setups obeying `0 < SL < Entry < TP1 < TP2`.
- **Dual-Mode Vietnamese PDF RAG (`src/rag/`):** Preserves multi-column financial tables intact with `pdfplumber` + `pymupdf` exact PDF `bbox` anchors, routes scanned red-stamp pages to `Gemini Vision OCR`, applies Anthropic Contextual Retrieval + Vietnamese VAS compound tokenizer (`phải_thu_khó_đòi`, `thuyết_minh_18`), and fuses Dense + Sparse vectors via native Qdrant RRF + Cohere Rerank 3.5 (`>=0.35` noise gate).
- **2-Stage Critic Guardrail (`src/agents/`):** Stage 1 Python Verifier (`<20ms / $0`) audits every numerical claim (`<=0.01%` tolerance, unit normalization across tỷ VND / `%` / `bps` / `x`), TA ordering invariants, and `[CITE:chunk_id]` whitelists — short-circuiting Stage 2 LLM (`temp=0.0`, fail-closed) on math failures and triggering bounded self-correction (`max_retries=2`).
- **Hardened FastAPI Gateway & Interactive Next.js 16 UI (`src/api/`, `frontend/`):** Pure ASGI middleware enforcing 26 MiB pre-multipart body limits, OWASP headers (`CSP`, `HSTS`, `no-store`), strict CORS allowlist, Redis `429` rate limits, anti-IDOR Click-to-Verify chunk lookups, hardened BYOD PDF uploads (`%PDF-`, `%%EOF`, PyMuPDF non-encrypted `<=150p`, isolated `byod_<sha256>` namespace), zero-XSS React Markdown rendering, `0` npm audit vulnerabilities, and multi-pane **TradingView Lightweight Charts v5 (`5.4.0`)**.

---

## Quickstart (Local Development)

### Prerequisites
- Python `3.12` + [`uv`](https://docs.astral.sh/uv/)
- Node.js `20.9+` (LTS `22` recommended; verified on Node `22` & `26`)
- Optional: Docker (for local Postgres 16 / Qdrant / Redis) — or use free cloud Neon / Qdrant Cloud / Upstash, or zero-Docker SQLite for instant tests.

### 1. Backend Setup & Seed

```bash
# 1. Install pinned Python 3.12 environment
uv sync --locked

# 2. Configure environment variables
cp .env.example .env

# 3. (Optional) Start local Postgres 16, Qdrant, Redis 7
docker compose -f docker/docker-compose.yml up -d

# 4. Run Alembic database migrations
uv run alembic upgrade head

# 5. Seed VN30 financials, OHLCV, Sector RRG, VN News & audited Click-to-Verify chunks
uv run python scripts/seed_production.py --mode full

# 6. Launch FastAPI SSE Gateway (http://localhost:8000/docs)
uv run uvicorn src.api.main:app --reload --port 8000
```

### 2. Frontend Workstation (`http://localhost:3000`)

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

---

## Zero-Cost Production Cloud Deployment (`$0/mo` Infra)

Vesto ships ready-to-deploy Infrastructure-as-Code manifests targeting the **Singapore** region (`sin1` / `singapore`) for low latency to Vietnam users:

| Tier | Provider (Free Tier) | Config / Artifact |
| :--- | :--- | :--- |
| **Frontend UI** | Vercel (`sin1`) | [frontend/vercel.json](frontend/vercel.json) (set `NEXT_PUBLIC_API_BASE_URL`) |
| **Backend API + Daily Cron** | Render (`singapore`, Docker 512MB safe) | [render.yaml](render.yaml) + [docker/Dockerfile.api](docker/Dockerfile.api) |
| **PostgreSQL + Checkpointer** | Neon Postgres | `alembic upgrade head` runs automatically on container boot |
| **Hybrid Vector Search** | Qdrant Cloud (`1 GB` Free) | `QDRANT_URL` (`https://`) + `QDRANT_API_KEY` |
| **Cache & Rate Limiter** | Upstash Redis | `REDIS_URL` (`rediss://`) |
| **LLM Observability** | Langfuse Cloud | `LANGFUSE_PUBLIC_KEY` + `LANGFUSE_SECRET_KEY` |

### Cloud Deployment & Rollback Runbook

1. **Provision Managed Stores:** Create Neon Postgres, Qdrant Cloud cluster, Upstash Redis, and Langfuse project; populate all `sync: false` secrets in Render Dashboard (`CORS_ORIGINS` set strictly to your Vercel origin).
2. **Deploy Backend Blueprint:** Connect repo on Render using [render.yaml](render.yaml) — builds multi-stage non-root [docker/Dockerfile.api](docker/Dockerfile.api), applies `alembic upgrade head`, starts Uvicorn, and schedules `vesto-daily-hose-sync` at `15:30 Mon–Fri Asia/Ho_Chi_Minh`.
3. **Seed Cloud Database (Idempotent):** Run once against Neon + Qdrant:
   ```bash
   uv run python scripts/seed_production.py --mode full
   ```
4. **Deploy Frontend on Vercel:** Import `frontend/` root directory, set `NEXT_PUBLIC_API_BASE_URL=https://<your-render-api>.onrender.com`, and deploy.
5. **Post-Launch Verification:** Confirm `GET /health` returns `200 OK` (`postgres: ok`, `qdrant: ok`, `redis: ok`), verify `GET /api/v1/benchmarks/report`, and smoke-test Tab 1 → Tab 4 end-to-end.
6. **Rollback Plan:**
   - *Application rollback (<5 min):* Revert commit or redeploy prior Render image / Vercel deployment (`v0.9.0` / `v1.0.0` immutable git tags).
   - *Schema rollback (<15 min):* Every Alembic migration is reversible (`alembic downgrade -1`, verified offline in CI on every PR).

---

## API Endpoints Overview

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Probes Postgres, Qdrant, Redis & latest OHLCV/News sync timestamps |
| `GET /api/v1/sectors/rrg` | Latest Polars JdK Sector Rotation RRG snapshot (Redis cached) |
| `GET /api/v1/screener` | Paginated VN30/HOSE screener enriched with VAS ratios & RRG quadrants |
| `GET /api/v1/chart/{ticker}?tf=1D\|1W` | TradingView Lightweight Charts v5 OHLCV + Ichimoku + VSA + ATR setup |
| `POST /api/v1/analyze/stream` | SSE full 4-worker FA × TA report stream with 2-Stage Critic audit events |
| `POST /api/v1/chat/stream` | Stateful multi-turn Copilot Chat SSE bound to `thread_id` |
| `GET /api/v1/filings/{ticker}/{year}/chunk/{chunk_id}` | Anti-IDOR scoped Click-to-Verify BCTC table/text + PDF `bbox` |
| `POST /api/v1/ingest/document` | Hardened BYOD BCTC PDF upload (`202 Accepted`, isolated `byod_` namespace) |
| `GET /api/v1/forensic/{ticker}/diff` | Cached YoY semantic footnote diff (`NEW_RISK_ADDED`, `TONE_SHIFT`, `RISK_REMOVED`) |
| `GET /api/v1/forensic/peers` | Deterministic ICB Peer Comparison matrix (with VAS Bank guard) |
| `GET /api/v1/benchmarks/report` | Live JSON payload of `VN-FinBench-50` Ablation + 3Y VN30 TA Backtest |

---

## Engineering Verification & CI

```bash
# Backend static analysis, strict typing & full test suite (109 tests, 88% coverage)
uv run ruff check .
uv run ruff format --check .
uv run mypy src evaluation scripts/seed_production.py
uv run pytest -m "not live" --cov=src

# Official VN-FinBench-50 CI Eval Gate
uv run python -m evaluation.run_ablation --assert-thresholds

# Frontend lint, strict TypeScript & production build
cd frontend && npm run lint && npx tsc --noEmit && npm run build
```

---

## Project Documentation

- **Master Technical Blueprint (v3 — 2026 SOTA):** [docs/vesto_master_blueprint_v3.md](docs/vesto_master_blueprint_v3.md)
- **10-PR Execution Plan:** [tasks/plan.md](tasks/plan.md)
- **35-Task Engineering Tracker:** [tasks/todo.md](tasks/todo.md)
- **Release History:** [CHANGELOG.md](CHANGELOG.md)

---

> **Disclaimer:** Tất cả tỷ số tài chính, tín hiệu kỹ thuật và vùng giá tham chiếu (`Entry Zone`, `Stop-Loss`, `Target`, `R:R`) được tính từ mô hình toán học xác định nhằm phục vụ nghiên cứu, kiểm định định lượng và quản trị rủi ro — **không phải khuyến nghị mua/bán chứng khoán**.
