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
