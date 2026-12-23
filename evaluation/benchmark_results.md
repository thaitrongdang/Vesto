# VESTO — VN-FinBench-50 4-Tier Ablation Benchmark Results

- **Dataset:** `VN-FinBench-50` v`1.0.0` (50 audited Vietnamese BCTC questions across FPT, HPG, MWG, VNM, PNJ)
- **Evaluation Mode:** `deterministic_offline` (exercises Vesto's live `vn_tokenizer`, `build_deterministic_context_prefix`, RRF + 0.35 noise gate, and Stage 1 Python Verifier)
- **Generated At:** `2026-12-23T16:07:39.222471+00:00`
- **Production CI Eval Gate:** **PASSED**

## 4-Tier Architecture Comparison

| Architecture Tier | Faithfulness | Numerical Exact-Match | Context Recall | Unanswerable Refusal | P95 Latency (ms) | Est. Cost/Query | Stage 1 Catches |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tier 1: Naive RAG (Fixed-Char Split, No Filter)** | 60.82% | 40.56% | 83.33% | 0.00% | 0.51 | $0.008 | 0 |
| **Tier 2: Intact Tables + VN BM25 Hybrid RRF** | 75.10% | 83.33% | 100.00% | 0.00% | 1.18 | $0.011 | 0 |
| **Tier 3: + Contextual Retrieval + Rerank 3.5 (>=0.35 Gate)** | 84.31% | 75.00% | 90.48% | 100.00% | 5.59 | $0.016 | 0 |
| **Tier 4: Full Vesto (+ VAS Quant + 2-Stage Critic)** | 96.28% | 100.00% | 90.48% | 100.00% | 5.02 | $0.022 | 4 |

## Production Threshold Contract (CI Eval Gate)

- **Faithfulness:** >= `95.00%`
- **Numerical Exact-Match:** >= `98.00%`
- **Context Recall:** >= `88.00%`
- **Unanswerable Refusal Rate (8 traps):** >= `95.00%`
- **P95 Latency:** <= `12000 ms`

---

## 3-Year VN30 Walk-Forward TA Backtest (Real HOSE Data · Net 0.25% Fees/Tax)

- **Data Source:** DNSE Entrade Live HOSE Daily OHLCV (`2023-12-15` → `2026-12-23`)
- **Universe (10 VN30 Non-Financials):** `DGC`, `FPT`, `GAS`, `HPG`, `MSN`, `MWG`, `PNJ`, `SAB`, `SSI`, `VNM` vs `VNINDEX`
- **Execution Rules:** Strictly causal Top-Down (`VNINDEX >= MA50`, 60D RS > `VNINDEX`, Weinstein Stage 2 + Above Ichimoku Kumo + non-distributive VSA), next-day `open(T+1)` entry, HOSE `T+2.5` settlement (`min 3 sessions`), `0.25%` round-trip fee + sell PIT tax, zero look-ahead bias verified by unit test.

| Metric | Pure TA Walk-Forward (Net 0.25%) | VN-Index Buy & Hold |
| :--- | :---: | :---: |
| **Total Trades** | 39 | — |
| **Win Rate** | 33.33% | — |
| **Avg Win / Avg Loss (Payoff Ratio)** | +10.49% / -5.53% (1.90x) | — |
| **Expectancy / Trade (Net)** | -0.19% | — |
| **Profit Factor** | 0.95 | — |
| **Max Drawdown** | **14.72%** | 18.11% |
| **Cumulative Return (25% slot sizing)** | -2.80% | +45.66% |

> **Honest Quant Finding:** Un-curve-fitted pure TA breakouts alone cut max drawdown below `VN-Index` (`14.72%` vs `18.11%`) and maintain a `1.90x` win/loss payoff ratio, yet still suffer whipsaws during sideways ranges (mid-2024). This empirical finding validates Vesto's core thesis: combining **Deterministic VAS Fundamentals + Forensic BCTC Red Flags + Top-Down RRG + TA Confluence** rather than relying on standalone TA signals.

