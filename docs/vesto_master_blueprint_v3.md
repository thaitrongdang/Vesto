# MASTER TECHNICAL BLUEPRINT V3: VESTO (2026 SOTA EDITION)
## Top-Down Sector Rotation, Multi-Agent Financial Due Diligence (FA) & Deterministic Cycle/Ichimoku/VSA Intelligence (TA) for the Vietnam Stock Market

> **SINGLE SOURCE OF TRUTH FOR IMPLEMENTATION (AI ASSISTANTS & ENGINEERS):**
> Tài liệu này là bản đặc tả kỹ thuật duy nhất và chính thức của dự án **Vesto** (thay thế hoàn toàn các bản v1/v2 thị trường Mỹ).
> 1. **Strict Separation of Concerns:** Giữ cấu trúc module tách bạch hoàn toàn (`api/`, `agents/`, `quant_fa/`, `quant_ta/`, `rag/`, `data_sync/`, `forensic/`, `evaluation/`). Tuyệt đối không viết code dồn cục.
> 2. **Zero-Hallucination Math Policy (FA + TA):** Tuyệt đối không để LLM tự tính tỷ số tài chính VAS, không để LLM tự tính chỉ báo kỹ thuật hay giá Entry/Stop-Loss/Target/R:R. 100% tính toán toán học phải thực thi xác định bằng Python (`Polars` / `NumPy` / `SciPy`) và đưa vào LLM dưới dạng Verified JSON.
> 3. **Vietnam Domain & Compliance Discipline:** Tách biệt chuẩn kế toán **VAS Phi tài chính** (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`...) với nhóm Ngân hàng (Strategy Pattern). Mọi kịch bản kỹ thuật đều là *Actionable Risk/Reward Scenario* (không cam kết "giá mua bán chuẩn xác nhất"), luôn đính kèm Disclaimer pháp lý.
> 4. **Zero-GPU Cloud-Native & Async First:** Python 3.11/3.12 + `uv`, Pydantic v2, `async/await` toàn diện, chạy mượt không cần GPU local và deploy Live Demo với **\$0 chi phí server cố định**.

---

## 1. TẦM NHÌN SẢN PHẨM & BÀI TOÁN CỐT LÕI

### 1.1. Tầm nhìn (Product Vision)
Xây dựng nền tảng **AI Phân tích & Thẩm định Chứng khoán Việt Nam (HOSE / HNX / UPCOM)** chuẩn tổ chức theo quy trình **Top-Down 4 Tầng**:
1. **Radar Sức mạnh Ngành (Sector Rotation RRG):** Đo dòng tiền tương đối của các nhóm ngành ICB so với `VN-Index` để phát hiện **Ngành dẫn dắt (Leading)** và **Ngành cải thiện (Improving)**.
2. **Bộ lọc Cổ phiếu Hợp lưu (FA × TA Screener):** Xếp hạng các cổ phiếu tốt nhất trong ngành mạnh dựa trên nền tảng cơ bản VAS và cấu trúc kỹ thuật.
3. **Workstation Thẩm định Hợp lưu FA + TA (Multi-Agent):** Chạy đồng thời 4 nhánh chuyên biệt (*VAS Quant*, *Hybrid RAG BCTC PDF*, *Batch News Sentiment*, *Polars Cycle/Ichimoku/VSA*) → tổng hợp **Báo cáo Thẩm định Hợp lưu (Investment Memo)** có **Trích dẫn Click-to-Verify** (bấm là highlight đúng bảng/thuyết minh trong BCTC PDF gốc) và **Biểu đồ TradingView Lightweight Charts v5**.
4. **Hybrid Workspace + Copilot Chat:** Vừa cho phép chọn mã CP/năm để chạy báo cáo toàn diện ngay lập tức, vừa có **Khung Chat tự do** (lưu lịch sử đa lượt bằng `AsyncPostgresSaver`) để nhà đầu tư hỏi đào sâu bất kỳ khía cạnh nào — `Router Agent` tự định tuyến đúng công cụ cần gọi.

### 1.2. Bốn bài toán kỹ thuật khó được giải quyết triệt để
1. **BCTC PDF Việt Nam phức tạp & PDF Scan dấu đỏ:** Giải quyết bằng **Dual-Mode Parser** (`IBM Docling` TableFormer chạy CPU độ chính xác >97% + fallback tự động `LlamaParse` / `Gemini Flash Vision` cho trang scan) kết hợp **Anthropic Contextual Retrieval** & bộ tách từ tiếng Việt cho BM25.
2. **Ảo giác số liệu (FA) & ảo giác điểm mua/bán (TA):** Giải quyết bằng **2-Stage Critic Guardrail**: Tầng 1 dùng Python kiểm tra chéo 100% số liệu VAS, sự tồn tại của `chunk_id`, và tính hợp lệ toán học TA (`Stop-Loss < Entry < Target`, `R:R`) trong `< 20ms` với chi phí `\$0`; Tầng 2 dùng LLM Auditor (`temp=0.0`) kiểm tra mâu thuẫn ngữ nghĩa.
3. **Tách biệt TA Định lượng khách quan vs Phân tích chủ quan:** Thay vì để AI tự "đếm sóng Elliott" chủ quan (dễ repaint & hallucinate), hệ thống lượng hóa hoàn toàn **Chu kỳ 4 pha Stan Weinstein + Cấu trúc Đỉnh/Đáy Pivot đa khung (Tuần → Ngày)** *(khách quan hóa tư duy Wyckoff)* + **Ichimoku Kinko Hyo** + **VSA Định lượng** bằng **Polars**.
4. **Thiếu chứng cứ đo lường trên CV:** Đo lường kép (Dual Evaluation): **VN-FinBench-50** (50 câu hỏi BCTC kiểm toán thật của 5 mã VN30, Ablation 4 cấp) + **Walk-Forward TA Signal Backtest** (3 năm dữ liệu VN30, đã trừ phí & thuế giao dịch VN `~0.25%`, chống look-ahead bias).

---

## 2. STACK CÔNG NGHỆ 2026 SOTA (ZERO-GPU CLOUD-NATIVE)

| Tầng hệ thống | Công nghệ lựa chọn (2026 SOTA) | Lý do lựa chọn & Tối ưu cho thị trường VN | Chi phí Hosting |
| :--- | :--- | :--- | :--- |
| **Runtime & Typing** | Python 3.11/3.12, `uv`, Pydantic v2 | Cài đặt nhanh, ép kiểu chặt chẽ, tương thích tốt `docling` + `polars` + `vnstock`. | Miễn phí |
| **Dữ liệu Chứng khoán VN** | **`vnstock` v3+** (`VCI` → fallback `TCBS` / `KBS`) + RSS CafeF/Vietstock | Chính thống nhất cho HOSE/HNX/UPCOM: Giá OHLCV, phân ngành ICB, BCTC VAS, Sự kiện & Tin tức. | Miễn phí |
| **Quantitative FA & TA** | **`Polars`** (Rust-backed) + `NumPy` + `SciPy` | Thay thế `pandas-ta` cũ; tính RRG toàn thị trường + Ichimoku + VSA + Pivot nhanh gấp 10–30x. | Miễn phí |
| **PDF Table Parser (VN)** | **IBM `Docling`** (MIT, TableFormer) + fallback **`LlamaParse`** / **`Gemini Flash`** | `Docling` chạy CPU giữ bảng >97% + xuất tọa độ `bbox` Click-to-Verify; fallback xử lý PDF scan dấu đỏ. | \$0 (Free Tier) |
| **Hybrid RAG (Tiếng Việt)** | **Anthropic Contextual Retrieval** + **`underthesea`/`pyvi`** BM25 + **Qdrant Native RRF** + **`Cohere Rerank 3.5`** | Tách từ ghép tiếng Việt chuẩn xác cho BM25, hợp nhất Dense (`text-embedding-3-small` / `cohere-multilingual-v3`) + Sparse nguyên tử trên Qdrant, Rerank tiếng Việt đỉnh cao <200ms. | \$0 (Qdrant + Cohere Free Tier) |
| **Agent Orchestration** | **`LangGraph`** + **`AsyncPostgresSaver`** + `RetryPolicy` | Đồ thị trạng thái chạy song song 4 nhánh, hỗ trợ vòng lặp Critic & lưu lịch sử hội thoại đa lượt bền vững. | Miễn phí |
| **LLM Tiered Routing** | Tier 1 (Router, Contextual, Batch News): `gemini-2.5-flash` / `gpt-4o-mini`<br>Tier 2 (Synthesizer, Stage 2 Critic): `gpt-4o` / `claude-3-5-sonnet` | Giữ chi phí toàn bộ phân tích FA+TA chỉ **~\$0.03–\$0.04 / lần**. | Pay-as-you-go siêu rẻ |
| **Backend & Scheduler** | **`FastAPI`**, `Uvicorn`, `sse-starlette`, `APScheduler` | Streaming SSE thời gian thực + Cron Job tự động đồng bộ dữ liệu cuối phiên `15:15`. | \$0 (Render Free) |
| **Storage Layer** | **Neon PostgreSQL 16** + **Qdrant Cloud** + **Upstash Redis 7** | 100% Cloud-Native Serverless, có gói Free Tier dài hạn cho Live Demo 24/7. | \$0 / tháng |
| **Frontend & Charts** | **`Next.js 14`** (TypeScript, TailwindCSS) + **`TradingView Lightweight Charts v5`** | Charts v5 (~35KB) hỗ trợ Multi-Pane gốc: Nến + Mây Ichimoku + VSA Markers + Entry/SL/TP + Volume/RSI. | \$0 (Vercel Free) |
| **Observability & Eval** | **`Langfuse Cloud`** (OTel) + **`Ragas`** + **`VN-FinBench-50`** + `GitHub Actions` | Theo dõi latency từng node, chi phí token, custom scores và chặn PR nếu tụt chất lượng. | \$0 (Free Tier) |

---

## 3. KIẾN TRÚC TỔNG THỂ 5 TẦNG & LUỒNG DỮ LIỆU

```mermaid
flowchart TB
    subgraph L1["TẦNG 1: INTERACTIVE WORKSTATION (Next.js 14 + Lightweight Charts v5 · Vercel)"]
        T1_RRG["Tab 1: Radar Ngành RRG (4 góc phần tư) & Bộ lọc VN30"]
        T2_Work["Tab 2: Workstation FA+TA (SSE Graph + Biểu đồ Nến/Ichimoku/VSA + Memo + Click-to-Verify + Chat)"]
        T3_For["Tab 3: Phòng Lab Critic 2 Tầng + Forensic YoY BCTC Diff & Peer Compare"]
        T4_Eval["Tab 4: VN-FinBench-50 Ablation + TA Walk-Forward Backtest"]
    end

    subgraph L2["TẦNG 2: FASTAPI GATEWAY & AUTO-SYNC SCHEDULER (Render)"]
        API_Sector["GET /api/v1/sectors/rrg & /screener"]
        API_Stream["POST /api/v1/analyze/stream & /chat/stream (SSE)"]
        API_Chart["GET /api/v1/chart/{ticker}?tf=1D|1W"]
        API_Ingest["POST /api/v1/ingest/document (BYOD PDF Upload)"]
        Cron["APScheduler Cron (15:15 OHLCV+RRG · 30m News · Quarterly VAS)"]
    end

    subgraph L3["TẦNG 3: LANGGRAPH MULTI-AGENT ENGINE (AsyncPostgresSaver Checkpointer)"]
        Router["Node 1: Hybrid Router & Planner\n(Xử lý cả Form lẫn Chat -> Chọn nhánh & 3 Sub-queries)"]

        subgraph FanOut["Parallel Fan-Out (Chạy đồng thời 4 Workers)"]
            W_FA["Node 2A: VAS Quant Engine\n(Pure Python · 12 Ratios + VN Red Flags)"]
            W_RAG["Node 2B: Vietnamese Hybrid RAG\n(Contextual + VN BM25 + Qdrant RRF -> Cohere Rerank 3.5)"]
            W_News["Node 2C: Batch News Sentiment\n(15 tin CafeF/Vietstock/VCI -> 1 Mini-LLM Call)"]
            W_TA["Node 2D: Polars Cycle, Ichimoku & VSA\n(Weekly->Daily · Pivot · Kumo · VSA · ATR Setup)"]
        end

        Synth["Node 3: FA x TA Confluence Synthesizer\n(Báo cáo Hợp lưu + [CITE:id] + claimed_fa/ta JSON)"]

        subgraph Critic["Node 4: Two-Stage Critic Guardrail"]
            S1["Stage 1: Deterministic Python Verifier (<20ms, $0)\n(Kiểm tra VAS Math + TA Entry/SL/TP/R:R + Citation ID)"]
            S2["Stage 2: LLM Semantic Auditor (temp=0.0)\n(Kiểm tra Logic Định tính & Trung thực Nguồn)"]
        end

        Router --> W_FA & W_RAG & W_News & W_TA
        W_FA & W_RAG & W_News & W_TA --> Synth
        Synth --> S1
        S1 -- "FAIL & Retry <= 2 (Short-Circuit)" --> Synth
        S1 -- "PASS 100%" --> S2
        S2 -- "FAIL & Retry <= 2" --> Synth
        S2 -- "PASS 100%" --> API_Stream
    end

    subgraph L4["TẦNG 4: 3-TIER STORAGE & DATA SOURCES"]
        VNStock[("vnstock v3 (VCI/TCBS) + RSS CafeF/Vietstock")]
        PG[("Neon PostgreSQL 16\n(OHLCV, RRG, VAS JSONB, Chunks+bbox, Diffs, News, Jobs, Checkpoints)")]
        QD[("Qdrant Cloud\n(Contextual Dense + VN Sparse BM25 Hybrid Index)")]
        RD[("Upstash Redis 7\n(Cache RRG, Ratios, Chart Payloads, News TTL 30m)")]
    end

    subgraph L5["TẦNG 5: OBSERVABILITY, DUAL EVAL & CI/CD"]
        LF["Langfuse Cloud (Traces, Cost, Latency, First-Pass Score)"]
        Eval["VN-FinBench-50 (Ragas) + TA Walk-Forward Backtest"]
        GH["GitHub Actions (Ruff, Mypy, Pytest, Eval Gate)"]
    end

    T1_RRG <--> API_Sector
    T2_Work <--> API_Stream & API_Chart
    API_Stream --> Router
    Cron --> VNStock
    Cron --> PG & RD
    API_Ingest --> PG & QD
    W_FA <--> PG & RD
    W_TA <--> PG & RD
    W_RAG <--> QD & PG
    W_News <--> PG & RD
    L3 -.->|OTel Callbacks| LF
    Eval -.->|CI Benchmark| L3
    GH -.-> Eval
```

---

## 4. CHIẾN LƯỢC TỰ ĐỘNG HÓA DỮ LIỆU 3 LỚP (`src/data_sync/`)

Hệ thống **không bao giờ bắt người dùng nạp thủ công dữ liệu cơ bản**. Mọi dữ liệu được đồng bộ tự động qua 3 cơ chế kết hợp:

| Nguồn dữ liệu | Cơ chế cập nhật | Lưu trữ | Ghi chú kỹ thuật |
| :--- | :--- | :--- | :--- |
| **1. Giá OHLCV + VN-Index + Sector RRG** | **Tự động 100%** qua Cron Job lúc **`15:15` (T2–T6)** sau phiên ATC HOSE/HNX. | `ohlcv_daily` & `sector_rrg_snapshots` (Postgres) + cache Redis (TTL 24h). | Kéo toàn bộ ~80–100 mã thanh khoản cao theo 10 ngành ICB qua `vnstock` (rate-limit an toàn); tính RRG & TA bằng Polars trong < 2 giây. |
| **2. BCTC Dạng Bảng số liệu (VAS)** | **Tự động 100%** khi đồng bộ định kỳ + **On-Demand Lazy Sync** nếu user tra mã chưa có. | `financial_snapshots` (JSONB) + Redis (TTL 7 ngày). | Chuẩn hóa tên dòng VAS qua *VAS Account Mapper* để tránh lệch tên giữa `VCI` và `TCBS`. |
| **3. Tin tức & Sự kiện Doanh nghiệp** | **Tự động 100%** mỗi 30–60 phút (hoặc live fetch khi query) từ `vnstock` + RSS CafeF / Vietstock / VnEconomy. | `news_articles` (Postgres, chống trùng bằng URL hash) + Redis (TTL 30 phút). | Gắn thẻ `ticker` tự động theo danh mục mã niêm yết & tên doanh nghiệp. |
| **4. File PDF BCTC Kiểm toán & Thuyết minh** | **Pre-Indexed + BYOD Upload:**<br>• Nạp sẵn BCTC hợp nhất kiểm toán **FY2023–FY2025** cho bộ **VN30 Phi tài chính** (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`, `MSN`, `GAS`) trước khi deploy.<br>• Nút **Upload PDF** cho phép user tải thêm BCTC quý mới nhất hoặc mã bất kỳ → tự động parse & index trong ~20s. | `filing_chunks` (Postgres: Markdown + `bbox` + metadata) + **Qdrant Cloud**. | Cho phép Live Demo chạy tức thì ngay khi Recruiter bấm mở link, đồng thời trình diễn đầy đủ pipeline Ingestion PDF thực chiến. |

---

## 5. ĐẶC TẢ MODULE PHÂN TÍCH CƠ BẢN — FA CHUẨN VAS (`src/quant_fa/`)

### 5.1. Kiến trúc Strategy Pattern (Tuân thủ nghiệp vụ Kế toán Việt Nam)
* **V1 MVP Scope:** Triển khai đầy đủ `NonFinancialVASStrategy` cho các doanh nghiệp sản xuất, công nghệ, bán lẻ, hóa chất, năng lượng (VN30 Phi tài chính: `FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`, `MSN`, `GAS`).
* **Khả năng mở rộng V2:** Khai báo sẵn interface `BankVASStrategy` (`NIM`, `CASA`, `CIR`, `NPL`, `LLR`, `LDR`) — nếu người dùng chọn mã ngân hàng (`VCB`, `TCB`, `MBB`), hệ thống nhận diện rõ nhóm ngành và hiển thị thông báo phân tách chuẩn nghiệp vụ thay vì áp sai công thức Current Ratio.

### 5.2. 12 Chỉ số Định lượng Bắt buộc & Bộ Cờ Đỏ Đặc thù Việt Nam (`ratio_calculator.py`)
Tất cả tính bằng Python xác định (`safe_divide` trả về `Optional[float]`, đơn vị thống nhất **Tỷ VND** và tỷ lệ thập phân):
1. **Thanh toán (Liquidity):** `Current Ratio`, `Quick Ratio`, `Cash Ratio`.
2. **Sinh lời (Profitability):** `Gross Margin`, `Operating Margin (EBIT/Rev)`, `Net Profit Margin`, `ROE`, `ROA`.
3. **Đòn bẩy & An toàn nợ (Solvency):** `Debt-to-Equity (Tổng nợ vay / VCSH)`, `Interest Coverage (EBIT / Chi phí lãi vay)`, `Net Debt / EBITDA`.
4. **Chất lượng dòng tiền (Cash Flow Quality):** `Free Cash Flow (OCF - CapEx)`, `FCF Conversion (FCF / Net Income)`.
5. **Tăng trưởng (Growth YoY):** Doanh thu YoY, Lợi nhuận sau thuế YoY, Biên gộp YoY (bps).

**Bộ 5 Cờ Đỏ Đặc Thù Thị Trường Việt Nam (Deterministic VN Red Flags):**
* `LIQUIDITY_RISK`: `Current Ratio < 1.0` VÀ `(Tiền + Đầu tư tài chính ngắn hạn) < Vay ngắn hạn`.
* `FCF_DIVERGENCE`: `Net Income > 0` nhưng `OCF < 0` hoặc `FCF Conversion < 0.5` (nghi vấn lãi trên giấy / phải thu phình to).
* `RECEIVABLES_SURGE`: Tốc độ tăng *Phải thu khách hàng + Phải thu khác* cao hơn tốc độ tăng Doanh thu $\ge 25\%$ YoY.
* `INVENTORY_BLOAT`: Tỷ trọng *Hàng tồn kho / Tổng tài sản* tăng đột biến trong khi Doanh thu đi ngang/giảm.
* `LEVERAGE_STRESS`: `Debt-to-Equity > 2.0` HOẶC `Interest Coverage < 2.0` HOẶC `Total Equity <= 0`.

---

## 6. ĐẶC TẢ MODULE PHÂN TÍCH KỸ THUẬT, NGÀNH, CHU KỲ & VSA (`src/quant_ta/`)

100% tính toán bằng **`Polars` + `NumPy` + `SciPy`**, tuyệt đối không dùng LLM tính toán.

### 6.1. Tầng 1: Radar Sức mạnh Ngành — Relative Rotation Graph (`sector_rrg.py`)
Tính sức mạnh tương đối của từng nhóm ngành ICB (Công nghệ, Bán lẻ, Thép, Hóa chất, Dầu khí, Chứng khoán, BĐS, Thực phẩm...) so với chỉ số chuẩn **`VN-Index`**:
1. Tính tỷ số sức mạnh tương đối tuần: $RS_t = 100 \times \frac{\text{SectorIndex}_t}{\text{VNIndex}_t}$.
2. Chuẩn hóa **JdK RS-Ratio** (trục hoành $X$, xoay quanh mốc $100$):
   $$\text{RS-Ratio}_t = 100 + \frac{RS_t - \text{EMA}_{10}(RS)}{\text{Std}_{10}(RS)} \times k_{\text{scale}}$$
3. Chuẩn hóa **JdK RS-Momentum** (trục tung $Y$, tốc độ thay đổi của RS-Ratio xoay quanh mốc $100$):
   $$\text{RS-Momentum}_t = 100 + \frac{\text{ROC}_1(\text{RS-Ratio}) - \text{EMA}_{10}(\text{ROC})}{\text{Std}_{10}(\text{ROC})} \times k_{\text{scale}}$$
4. Phân loại 4 góc phần tư + lưu chuỗi đuôi 5 tuần gần nhất (5-week trail) để vẽ quỹ đạo luân chuyển dòng tiền:
   * `Leading (Dẫn dắt)`: $X \ge 100, Y \ge 100$
   * `Improving (Cải thiện)`: $X < 100, Y \ge 100$
   * `Weakening (Suy yếu)`: $X \ge 100, Y < 100$
   * `Lagging (Tụt hậu)`: $X < 100, Y < 100$
5. Kèm **Độ rộng ngành (Sector Breadth)**: `% cổ phiếu trong ngành nằm trên MA50` và `Relative Volume ngành`.

### 6.2. Tầng 2: Phân tích Chu kỳ & Cấu trúc Đa khung (Weekly → Daily) (`cycle_engine.py`)
* **Khung lớn (Tuần — Weekly):** Xác định chu kỳ vĩ mô cổ phiếu theo **4 Pha Stan Weinstein** *(định lượng hóa tư duy Wyckoff)* dựa trên đường trung bình 30 tuần (`MA30W`) và độ dốc của nó:
  * **Pha 1 (Tích lũy / Base):** Giá đi ngang quanh `MA30W` phẳng ($|\text{slope}| < \epsilon$), biên độ thu hẹp.
  * **Pha 2 (Tăng giá / Uptrend):** Giá vượt và nằm trên `MA30W` dốc lên, tạo cấu trúc Đỉnh sau cao hơn Đỉnh trước / Đáy sau cao hơn Đáy trước (`HH/HL`) phát hiện bằng thuật toán **Pivot ZigZag** (`scipy.signal.argrelextrema`, order=5).
  * **Pha 3 (Phân phối / Top):** Giá dao động mạnh với khối lượng lớn quanh `MA30W` đi ngang sau chuỗi tăng dài, xuất hiện dấu hiệu gãy cấu trúc `HL`.
  * **Pha 4 (Giảm giá / Downtrend):** Giá nằm dưới `MA30W` dốc xuống, cấu trúc `LH/LL`.
* **Khung nhỏ (Ngày — Daily):** Xác định điểm vào/ra chi tiết đồng pha với khung Tuần (chỉ ưu tiên kịch bản Mua khi Khung Tuần ở cuối Pha 1 hoặc Pha 2).

### 6.3. Tầng 3: Ichimoku Kinko Hyo (`ichimoku.py`)
Tính đầy đủ bằng Polars Expressions với bộ tham số chuẩn `(9, 26, 52)`:
* `Tenkan-sen`, `Kijun-sen`, `Senkou Span A`, `Senkou Span B` (dịch tương lai 26 phiên), `Chikou Span` (dịch quá khứ 26 phiên).
* Trích xuất tập tín hiệu xác định:
  * `price_vs_kumo`: `"ABOVE_CLOUD" | "INSIDE_CLOUD" | "BELOW_CLOUD"`
  * `kumo_color`: `"BULLISH_GREEN" | "BEARISH_RED"` (Span A > Span B)
  * `tk_signal`: `"GOLDEN_CROSS" | "DEAD_CROSS" | "NEUTRAL"`
  * `chikou_clear`: `bool` (Chikou nằm thoáng trên đường giá & mây 26 phiên trước)
  * `distance_to_kijun_pct`: Đo mức độ "quá mua / giãn xa Kijun" để tránh FOMO mua đuổi.

### 6.4. Tầng 4: VSA Định lượng (`vsa_detector.py`)
Dựa trên 3 đại lượng xác định cho mỗi phiên:
* **Spread Ratio:** $SR = \frac{\text{High} - \text{Low}}{\text{EMA}_{20}(\text{High} - \text{Low})}$
* **Close Location Value:** $CLV = \frac{\text{Close} - \text{Low}}{\text{High} - \text{Low}} \in [0, 1]$ *(0 = đóng thấp nhất phiên, 1 = đóng cao nhất phiên)*
* **Relative Volume:** $RVol = \frac{\text{Volume}}{\text{MA}_{20}(\text{Volume})}$

Phát hiện tự động 5 mẫu hình VSA kinh điển (xuất thành Marker gắn trực tiếp lên biểu đồ TradingView):
1. `STOPPING_VOLUME` (Đỡ cung tại đáy): Giá giảm/chạm hỗ trợ, $RVol \ge 1.8$, $CLV \ge 0.55$ (rút chân mạnh với vol lớn).
2. `NO_SUPPLY` (Cạn cung): Phiên giảm nhẹ/biên độ hẹp ($SR < 0.7$), khối lượng cạn kiệt ($RVol < 0.65$ và thấp hơn 2 phiên trước) trong xu hướng tăng.
3. `POCKET_PIVOT_BREAKOUT` (Dòng tiền lớn xác nhận): Phiên tăng đóng cửa cao ($CLV \ge 0.75$), $RVol \ge 1.5$ và Volume lớn hơn mọi phiên giảm trong 10 phiên gần nhất, vượt kháng cự/mây Kumo.
4. `UPTHRUST_DISTRIBUTION` (Kéo xả / Bull Trap): Chạm đỉnh mới với $RVol \ge 1.6$ nhưng đóng cửa ở nửa dưới ($CLV \le 0.35$).
5. `EFFORT_VS_RESULT_WARN` (Nỗ lực lớn nhưng kết quả yếu): $RVol \ge 2.0$ nhưng biên độ nến hẹp ($SR < 0.6$).

### 6.5. Tầng 5: Actionable Trade Setup & Ma trận Hợp lưu FA × TA (`setup_calculator.py`)
* Tính toán xác định bằng `ATR(14)` + Vùng hỗ trợ gần nhất (`Kijun`, `Senkou Span A/B`, `Recent Pivot Low`):
  * `entry_zone`: `[entry_low, entry_high]` (quanh vùng hỗ trợ / test lại breakout, tránh mua đuổi khi `distance_to_kijun_pct > 8%`).
  * `stop_loss`: `min(nearest_support, entry_low) - 1.5 * ATR(14)` (Mốc vô hiệu hóa kịch bản).
  * `target_1` / `target_2`: Tại Pivot High / Kháng cự gần nhất hoặc tối thiểu $2R$ / $3R$.
  * `risk_reward_ratio`: $\frac{\text{target\_1} - \text{entry\_mid}}{\text{entry\_mid} - \text{stop\_loss}}$ (cảnh báo nếu $< 2.0$).
* **Ma trận Hợp lưu (Confluence Classification):**
  * `HIGH_CONVICTION_SETUP`: FA Mạnh (không cờ đỏ) + Ngành Leading/Improving + TA Pha 2 / Tích lũy tốt + $R:R \ge 2.0$.
  * `WAIT_FOR_PULLBACK`: FA Mạnh + TA đang kéo giãn quá mua (`distance_to_kijun_pct > 8%` hoặc `RSI > 72`).
  * `SPECULATIVE_TRAP_WARNING`: FA có Cờ Đỏ nghiêm trọng + TA đang Breakout mạnh.
  * `AVOID_OR_DEFENSIVE`: FA Suy yếu + TA Pha 3/4.

---

## 7. ĐẶC TẢ DUAL-MODE VIETNAMESE PDF PARSER & CONTEXTUAL HYBRID RAG (`src/rag/`)

### 7.1. Dual-Mode Vietnamese PDF Ingestion Pipeline (`parser.py`)
1. **Kiểm tra từng trang PDF:** Đếm mật độ ký tự text trên mỗi trang.
   * Nếu là trang Digital PDF rõ nét → parse bằng **IBM `Docling`** (*TableFormer*, chạy CPU, MIT License) để bóc tách cấu trúc mục (`Thuyết minh số ...`), chuyển toàn bộ bảng sang Markdown nguyên vẹn, và trích xuất tọa độ **`bbox` `[x0, y0, x1, y1]` + `page_number`** cho tính năng **Click-to-Verify**.
   * Nếu phát hiện trang là ảnh Scan (dấu đỏ kiểm toán, text density < ngưỡng) hoặc bảng bị lỗi cấu trúc → tự động định tuyến trang đó sang **`LlamaParse`** (hoặc **`Gemini Flash Vision`**) để chuyển đổi thành bảng Markdown tiếng Việt có dấu chuẩn xác.
2. **Anthropic Contextual Retrieval Enrichment:**
   * Với mỗi chunk bảng (tối đa 2,048 tokens) và chunk tường thuật (800 tokens, overlap 120 tokens), gọi batch model rẻ (`gemini-2.5-flash` / `gpt-4o-mini`) sinh tiền tố ngữ cảnh tiếng Việt 2 câu:
     ```text
     <context>Trích từ BCTC Hợp nhất Kiểm toán năm 2025 của CTCP FPT (HOSE: FPT), Trang 34, Thuyết minh số 18 — Vay và nợ thuê tài chính (đơn vị: tỷ VND).</context>
     ```
   * Ghép `<context>` + nội dung chunk thành `contextualized_text` dùng cho cả Dense Embedding lẫn Sparse BM25.

### 7.2. Vietnamese Hybrid Retrieval & Cohere Rerank 3.5 (`hybrid_retriever.py`)
1. **Metadata Pre-Filtering trên Qdrant:** Bắt buộc lọc `ticker == state["ticker"]` và `fiscal_year >= state["target_year"] - 1`.
2. **Tách từ Tiếng Việt cho Sparse BM25:** Tiền xử lý truy vấn và văn bản bằng `underthesea` / `pyvi` để giữ nguyên cụm từ ghép tài chính (*"nợ_ngắn_hạn"*, *"phải_thu_khó_đòi"*, *"thuyết_minh_18"*).
3. **Qdrant Universal Query API (`Prefetch` + Native `RrfFusion` $k=60$):**
   * Nhánh Dense (`text-embedding-3-small` / `cohere-embed-multilingual-v3`): `limit = 30`.
   * Nhánh Sparse (Vietnamese BM25): `limit = 30`.
   * Hợp nhất nguyên tử bằng `RrfFusion` → lấy **Top 20** ứng viên.
4. **Cross-Encoder Reranking (`Cohere Rerank 3.5`):** Chấm lại 20 ứng viên với `model="rerank-v3.5"`, giữ **Top 5–6 chunks** có `relevance_score >= 0.35`.

---

## 8. ĐẶC TẢ LANGGRAPH MULTI-AGENT & 2-STAGE CRITIC (`src/agents/`)

### 8.1. State Schema & Durable Persistence (`state.py`)
Sử dụng **`AsyncPostgresSaver`** của LangGraph để lưu checkpoint vào Neon PostgreSQL theo `thread_id`, giúp người dùng hỏi tiếp trong **Khung Chat Copilot** nhiều lượt liên tục mà hệ thống vẫn nhớ trọn vẹn bối cảnh FA + TA + BCTC đã phân tích.

```python
import operator
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict
from pydantic import BaseModel

class RetrievedChunk(BaseModel):
    chunk_id: str
    page_number: int
    section_title: str
    content_markdown: str
    bbox: Optional[List[float]] = None
    rerank_score: float

class CriticIssue(BaseModel):
    domain: Literal["FA_MATH", "TA_MATH", "CITATION", "SEMANTIC"]
    claim_text: str
    expected_truth: str
    correction_instruction: str

class AgentState(TypedDict):
    # Context & Routing
    job_id: str
    thread_id: str
    mode: Literal["FULL_REPORT", "COPILOT_CHAT"]
    ticker: str
    peer_ticker: Optional[str]
    target_year: int
    user_query: str

    # Step 1: Hybrid Router & Planner
    routed_workers: List[Literal["quant_fa", "hybrid_rag", "news", "quant_ta"]]
    sub_queries: List[str]
    focus_areas: List[str]

    # Step 2: Parallel Worker Outputs (Verified Ground Truths)
    fa_metrics: Dict[str, Any]
    ta_analysis: Dict[str, Any]
    retrieved_chunks: List[Dict[str, Any]]
    news_sentiment: Dict[str, Any]

    # Step 3: Synthesis & 2-Stage Self-Correction Loop
    draft_markdown: str
    claimed_fa_metrics: List[Dict[str, Any]]
    claimed_ta_setup: Optional[Dict[str, Any]]
    used_citation_ids: List[str]
    stage1_passed: bool
    critic_passed: bool
    critic_issues: List[Dict[str, Any]]
    retry_count: int

    # Conversation memory & telemetry
    messages: Annotated[List[Dict[str, str]], operator.add]
    execution_logs: Annotated[List[str], operator.add]
```

### 8.2. Hybrid Router (Xử lý mượt cả Form lẫn Khung Chat)
* Nếu `mode == "FULL_REPORT"` (người dùng bấm nút *"Tạo Báo cáo Thẩm định"* trên thanh chọn Mã CP): `Router` luôn kích hoạt đồng thời **cả 4 Workers** (`quant_fa`, `hybrid_rag`, `news`, `quant_ta`) và tạo 3 `sub_queries` chuyên sâu cho BCTC.
* Nếu `mode == "COPILOT_CHAT"` (người dùng gõ tự do vào khung chat, vd: *"Thuyết minh 18 của FPT có khoản vay ngoại tệ nào không?"* hoặc *"Nếu giá HPG thủng mây Kumo thì mốc cắt lỗ ở đâu?"*): `Router` tự trích xuất `ticker` (nếu đổi mã), chọn đúng tập con Workers cần thiết (tiết kiệm latency & token!), tận dụng state từ `AsyncPostgresSaver`.

### 8.3. Two-Stage Critic Guardrail (`critic_node.py`)
1. **Stage 1 — Deterministic Python Verifier (`< 20ms`, `\$0.00`):**
   * **FA Math Audit:** So sánh từng cặp trong `claimed_fa_metrics` với `fa_metrics` (sai số cho phép $\le 0.01\%$ sau khi qua hàm `normalize_vn_unit()` quy đổi `%` vs thập phân và `tỷ VND` vs `triệu VND`).
   * **TA Math Audit:** Kiểm tra các mốc giá trong `claimed_ta_setup` khớp `ta_analysis` VÀ thỏa mãn bất đẳng thức quản trị rủi ro (`stop_loss < entry_low <= entry_high < target_1`, sai số `R:R` $\le 0.05$).
   * **Citation Integrity Audit:** Quét Regex mọi thẻ `[CITE:chunk_id]` trong `draft_markdown`, đảm bảo **100% ID tồn tại** trong `retrieved_chunks` hoặc nguồn hệ thống (`FA_VAS`, `TA_POLARS`).
   * **Short-Circuit Optimization:** Nếu Stage 1 FAIL và `retry_count < 2` → **bỏ qua ngay Stage 2** (tiết kiệm 100% token LLM Critic) và trả thẳng danh sách `critic_issues` về `Synthesizer` để sửa!
2. **Stage 2 — LLM Semantic Auditor (`temperature = 0.0`):**
   * Chỉ chạy khi Stage 1 PASS 100%. Kiểm tra xem báo cáo có xuyên tạc thuyết minh BCTC, giấu nhẹm Cờ Đỏ VAS, hay đưa ra khuyến nghị mua đuổi trái với tín hiệu TA hay không.

---

## 9. CƠ SỞ DỮ LIỆU POSTGRESQL & HỢP ĐỒNG API (NEON + FASTAPI)

### 9.1. PostgreSQL Schema (8 Bảng cốt lõi + Checkpoint Tables của LangGraph)

```sql
-- 1. Danh mục doanh nghiệp niêm yết & phân ngành ICB
CREATE TABLE companies (
    ticker VARCHAR(10) PRIMARY KEY,              -- e.g., 'FPT', 'HPG', 'MWG'
    exchange VARCHAR(10) NOT NULL,               -- 'HOSE' | 'HNX' | 'UPCOM'
    name VARCHAR(255) NOT NULL,
    icb_sector VARCHAR(100) NOT NULL,            -- e.g., 'Công nghệ Thông tin', 'Thép'
    is_financial_sector BOOLEAN DEFAULT FALSE,   -- TRUE cho Ngân hàng/BH (tách chuẩn VAS)
    default_peer_ticker VARCHAR(10),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Giá lịch sử OHLCV ngày (tự động đồng bộ 15:15 qua vnstock)
CREATE TABLE ohlcv_daily (
    ticker VARCHAR(10) NOT NULL,
    trade_date DATE NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume BIGINT NOT NULL,
    PRIMARY KEY (ticker, trade_date)
);

-- 3. Ảnh chụp Radar Sức mạnh Ngành (RRG 4 góc phần tư)
CREATE TABLE sector_rrg_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_date DATE NOT NULL,
    icb_sector VARCHAR(100) NOT NULL,
    rs_ratio DOUBLE PRECISION NOT NULL,
    rs_momentum DOUBLE PRECISION NOT NULL,
    quadrant VARCHAR(20) NOT NULL,               -- LEADING | IMPROVING | WEAKENING | LAGGING
    breadth_above_ma50 DOUBLE PRECISION,
    trail_5w JSONB NOT NULL,                     -- 5 tuần tọa độ (x, y) để vẽ đuôi RRG
    UNIQUE (snapshot_date, icb_sector)
);

-- 4. BCTC Chuẩn VAS & Các chỉ số định lượng (FA Ground Truth)
CREATE TABLE financial_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker VARCHAR(10) REFERENCES companies(ticker) ON DELETE CASCADE,
    fiscal_year INT NOT NULL,
    fiscal_period VARCHAR(10) NOT NULL,          -- 'FY' | 'Q1' | 'Q2' | 'Q3' | 'Q4'
    source VARCHAR(20) DEFAULT 'VCI',
    raw_vas_statements JSONB NOT NULL,
    computed_ratios JSONB NOT NULL,
    red_flags JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (ticker, fiscal_year, fiscal_period)
);

-- 5. Kho Chunk BCTC PDF phục vụ Hybrid RAG & Click-to-Verify
CREATE TABLE filing_chunks (
    chunk_id VARCHAR(120) PRIMARY KEY,           -- e.g., 'FPT_2025_FY_P34_TBL18'
    ticker VARCHAR(10) NOT NULL,
    fiscal_year INT NOT NULL,
    report_type VARCHAR(30) NOT NULL,            -- 'AUDITED_ANNUAL' | 'QUARTERLY_BCTC'
    section_title VARCHAR(255) NOT NULL,         -- e.g., 'Thuyết minh 18 - Vay và nợ thuê TC'
    page_number INT NOT NULL,
    content_type VARCHAR(20) NOT NULL,           -- 'table' | 'narrative'
    parser_engine VARCHAR(20) NOT NULL,          -- 'docling' | 'llamaparse' | 'gemini_vision'
    context_prefix TEXT NOT NULL,                -- Anthropic Contextual Retrieval prefix
    content_markdown TEXT NOT NULL,
    bbox JSONB,                                  -- [x0, y0, x1, y1] cho highlight Click-to-Verify
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. Lưu kết quả Forensic YoY BCTC Diff (FY2024 vs FY2025)
CREATE TABLE filing_diffs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker VARCHAR(10) NOT NULL,
    base_year INT NOT NULL,
    compare_year INT NOT NULL,
    diff_items JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (ticker, base_year, compare_year)
);

-- 7. Kho tin tức & sự kiện tự động đồng bộ
CREATE TABLE news_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker VARCHAR(10) NOT NULL,
    url_hash VARCHAR(64) UNIQUE NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    source VARCHAR(50) NOT NULL,                 -- 'CafeF' | 'Vietstock' | 'VCI'
    published_at TIMESTAMPTZ NOT NULL,
    url TEXT NOT NULL
);

-- 8. Lịch sử phiên phân tích & telemetry
CREATE TABLE analysis_jobs (
    job_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id VARCHAR(100) NOT NULL,
    ticker VARCHAR(10) NOT NULL,
    target_year INT NOT NULL,
    mode VARCHAR(20) NOT NULL,
    user_query TEXT NOT NULL,
    status VARCHAR(20) NOT NULL,
    final_report TEXT,
    confluence_rating VARCHAR(40),
    stage1_errors_caught INT DEFAULT 0,
    critic_passed BOOLEAN,
    retry_count INT DEFAULT 0,
    trace_id VARCHAR(100),
    latency_ms INT,
    cost_usd DOUBLE PRECISION,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 9.2. Các API Endpoints chính (FastAPI)
* `GET /health` — Kiểm tra sống còn Postgres, Qdrant, Redis, và timestamp lần sync Cron gần nhất.
* `GET /api/v1/sectors/rrg` — Trả về toàn bộ tọa độ RRG 4 góc phần tư, đuôi 5 tuần và độ rộng ngành cho Tab 1.
* `GET /api/v1/screener?sector=...` — Trả về bảng xếp hạng cổ phiếu trong ngành theo điểm hợp lưu FA + TA.
* `GET /api/v1/chart/{ticker}?tf=1D|1W` — Trả về payload gọn cho **TradingView Lightweight Charts v5**: OHLCV, Tenkan/Kijun/Senkou A/B/Chikou, Pivot High/Low, VSA Markers và các mức Entry/SL/Target.
* `POST /api/v1/analyze/stream` — SSE stream cho **Full Report** (phát `job_started`, `node_update`, `critic_audit`, `final_report`).
* `POST /api/v1/chat/stream` — SSE stream cho **Copilot Chat đa lượt** gắn `thread_id` (lưu bền vững bằng `AsyncPostgresSaver`).
* `GET /api/v1/filings/{ticker}/{year}/chunk/{chunk_id}` — Phục vụ **Click-to-Verify Viewer** (trả Markdown gốc, trang, `bbox`, điểm Cohere Rerank).
* `POST /api/v1/ingest/document` — Cho phép user tải lên file PDF BCTC mới (BYOD) → chạy nền Dual-Mode Parser + Contextual Retrieval + Qdrant upsert.
* `GET /api/v1/forensic/{ticker}/diff` & `GET /api/v1/forensic/peers?tickers=FPT,CMG` — Phục vụ Tab 3 (Forensic Diff & Peer Compare).
* `GET /api/v1/benchmarks/report` — Trả về dữ liệu thật của **VN-FinBench-50 Ablation** & **TA Walk-Forward Backtest** cho Tab 4.

---

## 10. QUAN SÁT MLOPS & ĐÁNH GIÁ KÉP (DUAL EVALUATION HARNESS)

### 10.1. Langfuse + OpenTelemetry (`src/core/tracing.py`)
Mọi request chạy qua LangGraph đều gắn `CallbackHandler` của Langfuse (tagged `job_id`, `ticker`, `mode`) và đẩy 3 custom scores:
* `critic_first_pass` (`1.0` nếu `retry_count == 0`, ngược lại `0.0`).
* `stage1_caught_math_error` (số lỗi FA/TA bị lớp Python Verifier chặn trước khi tốn token LLM Stage 2).
* `ragas_faithfulness` (cập nhật định kỳ từ CI/CD).

### 10.2. Benchmark 1 — `VN-FinBench-50` (Đánh giá LLM & RAG trên BCTC Việt Nam)
Tự xây dựng & công bố công khai tập **50 câu hỏi thẩm định có đáp án chuẩn** từ BCTC kiểm toán thật của 5 doanh nghiệp VN30 Phi tài chính (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`):
* **15 câu** tra cứu số liệu bảng BCTC hợp nhất (CĐKT, KQKD, LCTT).
* **15 câu** tính tỷ số tài chính VAS & tăng trưởng YoY.
* **12 câu** khai thác rủi ro ẩn trong Thuyết minh kiểm toán (cơ cấu nợ vay ngân hàng, giao dịch bên liên quan, tài sản thế chấp, kiện tụng).
* **8 câu bẫy (Unanswerable / Negative Traps)** không có trong báo cáo để đo khả năng từ chối bịa đặt.

Chạy **Ablation Study 4 cấp** (`Naive RAG` → `Hybrid Dense+BM25` → `+Contextual+Cohere Rerank 3.5` → `Full Vesto + 2-Stage Critic`) với ngưỡng CI/CD Eval Gate bắt buộc:
| Chỉ số | Ngưỡng Production bắt buộc |
| :--- | :--- |
| **Faithfulness (Ragas)** | $\ge 0.95$ |
| **Numerical Exact-Match (FA + TA)** | $\ge 0.98$ |
| **Context Recall** | $\ge 0.88$ |
| **Unanswerable Refusal Rate (8 câu bẫy)** | $\ge 0.95$ |
| **P95 End-to-End Latency** | $\le 12.0\text{ s}$ |

### 10.3. Benchmark 2 — Quantitative TA Walk-Forward Sanity Check (`evaluation/run_ta_backtest.py`)
Kiểm thử định lượng bộ tín hiệu kỹ thuật (`Leading/Improving Sector` + `Weinstein Stage 2` + `Above Kumo` + `VSA Pocket Pivot / No Supply` + `ATR Stop-Loss / 2R Target`) trên **3 năm dữ liệu lịch sử VN30**:
* Tuân thủ nghiêm ngặt **Zero Look-Ahead Bias** (tín hiệu tính tại giá đóng cửa ngày $T$, khớp lệnh giả lập tại giá mở cửa ngày $T+1$).
* Trừ đủ chi phí giao dịch thị trường Việt Nam (**`0.25%`** tổng 2 chiều gồm phí môi giới + thuế bán `0.1%`, quy tắc `T+2.5`).
* Báo cáo minh bạch: **Win-Rate, Expectancy, Profit Factor, Max Drawdown** so với Buy-and-Hold `VN-Index`.

---

## 11. CẤU TRÚC THƯ MỤC DỰ ÁN (CLEAN MODULAR REPO)

```text
vesto/
├── .github/workflows/
│   ├── ci.yml                          # Ruff, Mypy, Pytest (unit + integration)
│   └── eval-gate.yml                   # Chạy VN-FinBench-50 Eval Gate trên PR
├── docker/
│   ├── Dockerfile.api
│   └── docker-compose.yml              # Local dev: Postgres 16, Qdrant, Redis 7
├── docs/
│   └── vesto_master_blueprint_v3.md
├── src/
│   ├── core/
│   │   ├── config.py                   # Pydantic BaseSettings (.env)
│   │   ├── database.py                 # SQLAlchemy 2.0 async engine + session
│   │   ├── models.py                   # ORM models (8 bảng SQL)
│   │   └── tracing.py                  # Langfuse + OTel callbacks
│   ├── data_sync/
│   │   ├── vnstock_adapter.py          # Multi-source VCI -> TCBS -> KBS adapter
│   │   ├── news_fetcher.py             # vnstock events + CafeF/Vietstock RSS
│   │   └── scheduler.py                # APScheduler (15:15 OHLCV+RRG, 30m News)
│   ├── quant_fa/
│   │   ├── vas_mapper.py               # Chuẩn hóa tài khoản BCTC VAS
│   │   ├── strategies.py               # NonFinancialVASStrategy (V1) + Bank hook (V2)
│   │   └── ratio_calculator.py         # 12 tỷ số + 5 Cờ Đỏ VN (100% deterministic)
│   ├── quant_ta/
│   │   ├── sector_rrg.py               # Polars JdK RS-Ratio & RS-Momentum vs VN-Index
│   │   ├── cycle_engine.py             # Weinstein 4-Stage + Pivot ZigZag (Weekly->Daily)
│   │   ├── ichimoku.py                 # Polars Ichimoku Kinko Hyo (9, 26, 52)
│   │   ├── vsa_detector.py             # Stopping Vol, No Supply, Pocket Pivot, Upthrust
│   │   └── setup_calculator.py         # ATR Entry/SL/Target/R:R + FA×TA Confluence
│   ├── rag/
│   │   ├── pdf_parser.py               # Dual-mode: IBM Docling + LlamaParse/Gemini fallback
│   │   ├── contextualizer.py           # Anthropic Contextual Retrieval (tiếng Việt)
│   │   ├── vn_tokenizer.py             # Tách từ ghép tiếng Việt (underthesea/pyvi)
│   │   ├── vector_store.py             # Qdrant Cloud Hybrid Dense+Sparse collection
│   │   └── hybrid_retriever.py         # Qdrant Native RRF + Cohere Rerank 3.5
│   ├── forensic/
│   │   ├── yoy_diff.py                 # Semantic YoY Diff cho Thuyết minh BCTC
│   │   └── peer_compare.py             # So sánh định lượng cùng ngành ICB
│   ├── agents/
│   │   ├── state.py                    # AgentState + Pydantic Output Schemas
│   │   ├── graph.py                    # LangGraph + AsyncPostgresSaver + RetryPolicy
│   │   ├── verifier.py                 # Stage 1 Deterministic Python Verifier (FA+TA+Cite)
│   │   ├── prompts/                    # Router, Synthesizer, Stage 2 Critic prompts
│   │   └── nodes/                      # router, fa, rag, news, ta, synthesizer, critic
│   └── api/
│       ├── main.py                     # FastAPI app + Lifespan + CORS
│       ├── dependencies.py             # DI: DB, Qdrant, Redis, Graph
│       └── routes/                     # health, sectors, chart, analyze, chat, ingest, forensic, benchmarks
├── frontend/                           # Next.js 14 + Tailwind + TradingView Lightweight Charts v5
├── evaluation/
│   ├── datasets/vn_finbench_50.json    # 50 câu hỏi BCTC kiểm toán thật VN30
│   ├── run_ablation.py                 # Ablation 4 cấp (Naive -> Full Vesto)
│   └── run_ta_backtest.py              # Walk-Forward 3 năm VN30 (trừ phí/thuế 0.25%)
├── tests/
│   ├── unit/                           # 100% coverage cho VAS math, Polars TA, Stage 1 Verifier
│   └── integration/                    # SSE stream, Chat memory, Dual-mode PDF parser
├── pyproject.toml                      # uv dependency management
└── README.md                           # Kiến trúc, Ablation Table, Backtest, Live Demo link
```

---

## 12. LỘ TRÌNH TRIỂN KHAI 7 TUẦN (PHASED EXECUTION ROADMAP)

| Giai đoạn | Tuần | Mục tiêu & Sản phẩm bàn giao (Deliverables) | Tiêu chuẩn Hoàn thành (Definition of Done) |
| :--- | :--- | :--- | :--- |
| **Phase 1** | **Tuần 1** | **Foundation, `vnstock` Sync & VAS Quant Engine (FA)**<br>Khởi tạo `uv`, Docker (Postgres/Qdrant/Redis), `vnstock_adapter.py`, `vas_mapper.py`, `ratio_calculator.py`, Cron sync cơ bản. | Pytest pass 100% trên dữ liệu VAS thật của 6 mã VN30 (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`) + toàn bộ edge cases. |
| **Phase 2** | **Tuần 2** | **Polars Sector RRG, Cycle, Ichimoku, VSA & ATR Setup (TA)**<br>Hoàn thiện toàn bộ `src/quant_ta/` + `run_ta_backtest.py` (Walk-Forward 3 năm VN30 trừ phí 0.25%). | Quét RRG toàn bộ ngành HOSE < 2 giây; unit test khớp tay từng giá trị Tenkan/Kijun/Kumo/VSA/R:R; có báo cáo Backtest sạch. |
| **Phase 3** | **Tuần 3** | **Dual-Mode VN PDF Parser & Contextual Hybrid RAG**<br>Triển khai `Docling` + fallback `LlamaParse/Gemini`, Anthropic Contextual Retrieval, `underthesea` BM25, Qdrant Native RRF, `Cohere Rerank 3.5`. Nạp sẵn BCTC 2024–2025 của 5–6 mã VN30. | Truy vấn thử 15 câu bảng biểu & thuyết minh tiếng Việt đạt Top-3 Recall >= 90%, trả về đúng `bbox` và `page_number`. |
| **Phase 4** | **Tuần 4** | **LangGraph Multi-Agent, 2-Stage Critic & FastAPI SSE**<br>Dựng Router Hybrid (Form + Chat), 4 Workers song song, `AsyncPostgresSaver`, Stage 1 Verifier (FA+TA+Cite) + Stage 2 Critic, FastAPI SSE + Langfuse + Forensic YoY Diff/Peer. | Test tiêm 4 loại lỗi (sai số VAS, bịa thuyết minh, sai logic `SL > Entry`, mâu thuẫn ngữ nghĩa) đều bị chặn & tự sửa thành công; SSE stream < 10s. |
| **Phase 5** | **Tuần 5** | **VN-FinBench-50 Ablation & CI/CD Eval Gate**<br>Hoàn thiện 50 câu hỏi `vn_finbench_50.json`, chạy Ablation 4 cấp, cấu hình GitHub Actions (`ci.yml` + `eval-gate.yml`). | Faithfulness $\ge 0.95$, Numerical Exact-Match $\ge 0.98$, Unanswerable Refusal $\ge 0.95$; lưu kết quả bảng benchmark thật. |
| **Phase 6** | **Tuần 6** | **Next.js 14 Workstation + TradingView Lightweight Charts v5**<br>Xây đủ 4 Tab (Radar RRG & Screener, Workstation FA+TA + Click-to-Verify + Chat Copilot, Critic Lab & Forensic Diff/Peer, Dual Evaluation Dashboard). | Biểu đồ Nến + Mây Ichimoku + VSA + Entry/SL/TP chạy mượt; bấm citation mở & highlight đúng trang BCTC; Chat hỏi tiếp nhớ ngữ cảnh. |
| **Phase 7** | **Tuần 7** | **Cloud Deploy (\$0 Server) & Portfolio Polish**<br>Deploy Vercel + Render + Neon + Qdrant Cloud + Upstash + Langfuse Cloud; bật Cron 15:15; hoàn thiện README + video demo 90 giây. | Link Live Demo công khai hoạt động ổn định, sẵn sàng gắn lên đầu CV AI Engineer! |
