# VESTO — GRANULAR TASK LIST & PR CHECKPOINTS

> **Master Plan:** [tasks/plan.md](./plan.md)  
> **Source Spec:** [docs/vesto_master_blueprint_v3.md](../docs/vesto_master_blueprint_v3.md)  
> **Quy ước:** Mỗi Task có kích thước `XS` / `S` / `M` (tối đa ~5 files), có tiêu chí nghiệm thu rõ ràng, lệnh kiểm chứng cụ thể và ánh xạ thẳng tới Atomic Commit + Pull Request.

---

# PR #1 — Phase 0: Foundation, Database Schema & CI Safety Net
**Branch:** `chore/bootstrap-infra-and-ci`  
**Target Tag sau merge:** `v0.1.0-alpha`

## Task 1: Khởi tạo môi trường `uv`, `pyproject.toml`, `.env.example` & `README.md` skeleton
**Commit:** `chore(bootstrap): initialize uv project with Python 3.12, ruff, mypy, and pytest config`  
**Description:** Thiết lập quản lý dependency chuẩn `uv` (pin Python 3.12 để tương thích hoàn hảo với `polars`, `vnstock`, `docling`, `langgraph`), cấu hình linter `ruff`, type-checker `mypy` (strict mode cho `src/`), `pytest-asyncio`, cùng file `.env.example` liệt kê đầy đủ biến môi trường cần thiết cho Vesto.

**Acceptance criteria:**
- [x] `uv sync --all-extras` cài đặt thành công không xung đột trên Python 3.12.
- [x] `.env.example` liệt kê đủ nhóm biến: LLM keys, Cohere, Neon Postgres, Qdrant Cloud, Upstash Redis, Langfuse (không chứa secret thật).
- [x] `README.md` phác thảo rõ tầm nhìn Vesto, kiến trúc 5 tầng và hướng dẫn setup local 1 lệnh.

**Verification:**
- [x] `uv run python --version` trả về `3.12.x`
- [x] `uv run ruff check .` pass 0 lỗi
- [x] `uv run pytest` chạy sạch (0 collection errors)

**Dependencies:** None  
**Files likely touched:** `pyproject.toml`, `.python-version`, `.env.example`, `README.md`, `src/__init__.py`  
**Estimated scope:** Small (5 files)

---

## Task 2: Cấu hình Docker Compose local + Core Config & Async DB Engine
**Commit:** `chore(infra): add local docker-compose and async Pydantic config/database layer`  
**Description:** Dựng file `docker/docker-compose.yml` chạy cục bộ PostgreSQL 16, Qdrant và Redis 7 (có healthcheck + volume bền vững), cùng `src/core/config.py` (Pydantic `BaseSettings` validate toàn bộ `.env`) và `src/core/database.py` (SQLAlchemy 2.0 `create_async_engine`, `async_sessionmaker`, Redis client factory).

**Acceptance criteria:**
- [x] `docker/docker-compose.yml` khai báo đủ 3 services (`postgres`, `qdrant`, `redis`) kèm healthcheck.
- [x] `Settings` trong `src/core/config.py` có default an toàn cho môi trường test và ép kiểu chặt bằng Pydantic v2.
- [x] `DatabaseManager.session()` quản lý lifecycle an toàn với `async with` và rollback khi lỗi.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_core_config.py`
- [x] Type check: `uv run mypy src/core`
- [x] Unit test verify `docker/docker-compose.yml` manifest structure

**Dependencies:** Task 1  
**Files likely touched:** `docker/docker-compose.yml`, `src/core/__init__.py`, `src/core/config.py`, `src/core/database.py`, `tests/unit/test_core_config.py`  
**Estimated scope:** Medium (5 files)

---

## Task 3: Khai báo 8 Bảng ORM SQLAlchemy 2.0 & Thiết lập Alembic Migration
**Commit:** `feat(db): define 8 core PostgreSQL models and initial Alembic migration`  
**Description:** Triển khai đầy đủ 8 bảng dữ liệu theo Section 9.1 của Blueprint v3 (`companies`, `ohlcv_daily`, `sector_rrg_snapshots`, `financial_snapshots`, `filing_chunks`, `filing_diffs`, `news_articles`, `analysis_jobs`) với đầy đủ khóa ngoại, unique constraints và index truy vấn nhanh; khởi tạo Alembic async migration đầu tiên.

**Acceptance criteria:**
- [x] Đủ 8 ORM models khớp chính xác kiểu dữ liệu (`JSONB`, `TIMESTAMPTZ`, `UUID`, `DOUBLE PRECISION`) và constraints trong Blueprint v3.
- [x] Alembic `upgrade head` và `downgrade -1` hỗ trợ rollback sạch.
- [x] Unit test kiểm tra toàn bộ table metadata, primary keys và unique constraints.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_db_models.py`
- [x] Type check: `uv run mypy src/core/models.py`
- [x] Manual check: Kiểm tra SQL DDL sinh ra từ Alembic migration (`alembic upgrade head --sql` & `downgrade --sql`)

**Dependencies:** Task 2  
**Files likely touched:** `src/core/models.py`, `alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial_schema.py`, `tests/unit/test_db_models.py`  
**Estimated scope:** Medium (5 files)

---

## Task 4: Thiết lập GitHub Actions CI, PR Template & Changelog
**Commit:** `ci(github): add CI workflow (ruff, mypy, pytest), PR template, and CHANGELOG`  
**Description:** Tạo pipeline CI tự động chạy trên mọi PR và push vào `main` kiểm tra lint, format, mypy và pytest; bổ sung `.github/pull_request_template.md` chuẩn kỹ sư và khởi tạo `CHANGELOG.md`.

**Acceptance criteria:**
- [x] `.github/workflows/ci.yml` dùng `astral-sh/setup-uv`, cache dependencies và chạy đủ các bước (`ruff check`, `ruff format --check`, `mypy`, `pytest --cov`, Alembic offline SQL check).
- [x] PR template có đủ phần Summary, Architecture Decisions, Verification Evidence, Scope Discipline và Checklist.

**Verification:**
- [x] Lint & Test local pass 100% trước khi mở PR
- [ ] GitHub Actions trên PR #1 chuyển xanh toàn bộ

**Dependencies:** Task 3  
**Files likely touched:** `.github/workflows/ci.yml`, `.github/pull_request_template.md`, `CHANGELOG.md`  
**Estimated scope:** Small (3 files)

### Checkpoint 1 — Merge PR #1 (`chore/bootstrap-infra-and-ci`)
- [x] Toàn bộ checks trên PR #1 xanh (`ruff`, `mypy`, `pytest`)
- [x] Merge PR #1 vào `main`, tạo tag `v0.1.0-alpha`, xóa nhánh feature
- [x] Xác nhận với người dùng trước khi sang Phase 1

---

# PR #2 — Phase 1: Vietnam Market Data Sync & Deterministic VAS Quant Engine (FA)
**Branch:** `feat/vnstock-sync-and-vas-quant`

## Task 5: Xây dựng Async Multi-Source Vietnam Market Data Adapter (DNSE + Vietcap IQ + Simplize)
**Commit:** `feat(data-sync): implement resilient async Vietnam market data adapter`  
**Description:** Xây dựng adapter bất đồng bộ thuần `httpx` kết nối trực tiếp các nguồn JSON công khai chuẩn của thị trường Việt Nam (DNSE Entrade cho giá OHLCV cổ phiếu & `VNINDEX`, Vietcap IQ cho BCTC VAS nhiều năm chuẩn mã `isa/bsa/cfa`, Vietcap Trading & Simplize cho phân ngành ICB) có rate-limiter, exponential backoff retry và 100% test offline qua `MockTransport`.

**Acceptance criteria:**
- [x] Tự động retry trên lỗi tạm thời (`429/5xx`) và raise typed `MarketDataError` thay vì trả rỗng âm thầm.
- [x] Áp dụng async rate limiter an toàn và không phụ thuộc private PyPI index (CI chạy xanh 100%).
- [x] Unit tests chạy 100% offline với `httpx.MockTransport` + smoke check live thành công cho `FPT`, `VNINDEX`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_market_adapter.py`
- [x] Manual check: Smoke check live kéo dữ liệu thật `FPT`, `VNINDEX` thành công

**Dependencies:** Task 3  
**Files likely touched:** `src/data_sync/__init__.py`, `src/data_sync/schemas.py`, `src/data_sync/market_adapter.py`, `tests/unit/test_market_adapter.py`  
**Estimated scope:** Medium (4 files)

---

## Task 6: Xây dựng VAS Account Mapper & Strategy Pattern (Phi tài chính vs Ngân hàng)
**Commit:** `feat(quant-fa): add VAS accounting mapper and NonFinancial/Bank strategy boundary`  
**Description:** Ánh xạ các mã tài khoản Vietcap IQ (`isa/bsa/cfa`) và nhãn tiếng Việt/Anh về bộ `NormalizedVASStatement` thống nhất (đơn vị chuẩn hóa: **Tỷ VND**, tự động chuẩn hóa dấu dương cho COGS/Interest/CapEx); cài đặt Strategy Pattern gồm `NonFinancialVASStrategy` (V1) và lớp bảo vệ `BankVASStrategy` (nhận diện nhóm Ngân hàng/Tài chính/Bảo hiểm).

**Acceptance criteria:**
- [x] Chuẩn hóa chính xác 15 trường kế toán cốt lõi từ dữ liệu sống của `FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`.
- [x] Khi truyền vào mã Ngân hàng/Tài chính (`VCB`, `TCB`), hệ thống tự nhận diện `is_financial_sector=True` và định tuyến vào `BankVASStrategy`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_vas_mapper.py`
- [x] Type check: `uv run mypy src/quant_fa`

**Dependencies:** Task 5  
**Files likely touched:** `src/quant_fa/__init__.py`, `src/quant_fa/schemas.py`, `src/quant_fa/vas_mapper.py`, `src/quant_fa/strategies.py`, `tests/unit/test_vas_mapper.py`  
**Estimated scope:** Medium (5 files)

---

## Task 7: Xây dựng Deterministic VAS Ratio Calculator & 5 Cờ Đỏ Đặc Thù Việt Nam
**Commit:** `feat(quant-fa): implement deterministic 12 VAS ratios and 5 Vietnam red-flag rules`  
**Description:** Viết bộ tính toán thuần Python cho đủ 12 chỉ số bắt buộc (Current/Quick/Cash Ratio, Gross/Operating/Net Margin, ROE, ROA, D/E, Interest Coverage, Net Debt/EBITDA, FCF, FCF Conversion + YoY Growth) với `safe_divide()` an toàn tuyệt đối trước mẫu số 0 và bộ 5 cờ đỏ VN (`LIQUIDITY_RISK`, `FCF_DIVERGENCE` vs `CAPEX_DRIVEN_FCF_NEGATIVE`, `RECEIVABLES_SURGE`, `INVENTORY_BLOAT`, `LEVERAGE_STRESS`/`NEGATIVE_EQUITY`).

**Acceptance criteria:**
- [x] 97%–100% coverage các công thức toán học và trường hợp biên: chia cho 0, VCSH âm (`total_equity <= 0`), Net Income âm, năm trước âm khi tính YoY Growth (`|prev|`).
- [x] Kiểm chứng chính xác từng con số bằng tay (hand-calculated assertions) + kiểm chứng sống trên 6 mã VN30 (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC`) + `VCB`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_ratio_calculator.py --cov=src/quant_fa`
- [x] Lint & Mypy pass 0 lỗi

**Dependencies:** Task 6  
**Files likely touched:** `src/quant_fa/ratio_calculator.py`, `tests/unit/test_ratio_calculator.py`  
**Estimated scope:** Small (2 files)

---

## Task 8: News & Events Aggregator (CafeF/Vietstock RSS) & APScheduler Cron
**Commit:** `feat(data-sync): add CafeF/Vietstock RSS news fetcher and 15:15/30m APScheduler jobs`  
**Description:** Triển khai bộ thu thập tin tức tự động từ RSS công khai (CafeF, Vietstock), chống trùng lặp bằng SHA-256 `url_hash`, gắn tag mã CP tiếng Việt tự động, và viết dịch vụ đồng bộ nền idempotent (`APScheduler` múi giờ `Asia/Ho_Chi_Minh`: `15:15` T2–T6 kéo OHLCV, `30 phút` quét tin mới).

**Acceptance criteria:**
- [x] Chống trùng bài báo bằng `url_hash`; chạy lại nhiều lần không sinh bản ghi thừa trong Postgres/SQLite.
- [x] Parser RSS xử lý lỗi mạng/feed hỏng một cách êm ái (graceful degradation), không làm sập scheduler.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_news_and_scheduler.py`
- [x] Type check: `uv run mypy src/data_sync`

**Dependencies:** Task 5, Task 7  
**Files likely touched:** `src/data_sync/news_fetcher.py`, `src/data_sync/scheduler.py`, `tests/unit/test_news_and_scheduler.py`  
**Estimated scope:** Small (3 files)

### Checkpoint 2 — Merge PR #2 (`feat/vnstock-sync-and-vas-quant`)
- [x] Tất cả unit tests FA + Data Sync pass 100%, CI xanh
- [x] Smoke test thật trên dữ liệu `FPT`, `HPG`, `MWG`, `VNM`, `PNJ`, `DGC` ra tỷ số khớp BCTC thực tế
- [x] Review PR #2 → Merge vào `main` → Xóa nhánh

---

# PR #3 — Phase 2: Polars Sector Rotation (RRG), Cycle, Ichimoku, VSA & ATR Setup (TA)
**Branch:** `feat/polars-sector-rrg-and-ta-engine`  
**Target Tag sau merge:** `v0.2.0`

## Task 9: Polars Sector Rotation RRG Engine (vs `VN-Index`)
**Commit:** `feat(quant-ta): build Polars JdK RRG sector rotation and breadth engine`  
**Description:** Tính toán xác định bằng `Polars` chỉ số **JdK RS-Ratio**, **JdK RS-Momentum**, 4 góc phần tư (`LEADING`, `IMPROVING`, `WEAKENING`, `LAGGING`), đuôi 5 tuần (`trail_5w`) và **Độ rộng ngành (`% mã > MA50`)** cho toàn bộ nhóm ngành ICB trên HOSE so với `VN-Index`.

**Acceptance criteria:**
- [x] Quét và tính RRG cho 10 ngành (~100 mã × 260 phiên) trong **< 2.0 giây** trên CPU laptop.
- [x] Xử lý an toàn mã mới niêm yết (thiếu lịch sử < 50 phiên) và ngày nghỉ lễ không lệch align ngày với `VN-Index`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_sector_rrg.py`
- [x] Benchmark latency local < 2.0s

**Dependencies:** Task 5  
**Files likely touched:** `src/quant_ta/__init__.py`, `src/quant_ta/schemas.py`, `src/quant_ta/sector_rrg.py`, `tests/unit/test_sector_rrg.py`  
**Estimated scope:** Medium (4 files)

---

## Task 10: Multi-Timeframe Cycle (Stan Weinstein 4 Pha) & Pivot ZigZag Engine
**Commit:** `feat(quant-ta): implement Weekly->Daily Weinstein 4-stage cycle and Pivot structure detector`  
**Description:** Tự động resample OHLCV ngày sang **Khung Tuần (1W)** bằng Polars, xác định độ dốc `MA30W`, phát hiện Đỉnh/Đáy xoay (`Pivot High/Low`) bằng `scipy.signal.argrelextrema`, và phân loại chính xác 4 pha chu kỳ Stan Weinstein (`STAGE_1_BASE`, `STAGE_2_UPTREND`, `STAGE_3_TOP`, `STAGE_4_DOWNTREND`) kèm cấu trúc `HH/HL` hoặc `LH/LL`.

**Acceptance criteria:**
- [x] Phát hiện chính xác 4 pha chu kỳ trên 4 chuỗi giá tổng hợp chuẩn và không bị look-ahead leak khi tính cho ngày `T`.
- [x] Trả về tọa độ danh sách Pivot High/Low confirmed sẵn sàng vẽ trên biểu đồ Frontend.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_cycle_engine.py`
- [x] Type check: `uv run mypy src/quant_ta/cycle_engine.py`

**Dependencies:** Task 9  
**Files likely touched:** `src/quant_ta/cycle_engine.py`, `tests/unit/test_cycle_engine.py`  
**Estimated scope:** Small (2 files)

---

## Task 11: Polars Ichimoku Kinko Hyo Engine (9, 26, 52)
**Commit:** `feat(quant-ta): implement Polars Ichimoku Kinko Hyo cloud and signal extractor`  
**Description:** Tính toàn bộ 5 đường Ichimoku (`Tenkan`, `Kijun`, `Senkou Span A`, `Senkou Span B`, `Chikou`) bằng Polars Expressions và xuất bộ tín hiệu xác định: vị trí giá so với Mây Kumo, màu Mây tương lai (Kumo Twist), giao cắt TK, độ thoáng Chikou và `% khoảng cách tới Kijun` (phát hiện quá mua).

**Acceptance criteria:**
- [x] Giá trị Tenkan, Kijun, Senkou A/B (dịch đúng +26 phiên), Chikou (-26 phiên) khớp chính xác công thức toán học chuẩn tới 4 chữ số thập phân.
- [x] Xuất payload chuỗi thời gian gọn sẵn sàng cho TradingView Lightweight Charts v5.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_ichimoku.py`

**Dependencies:** Task 9  
**Files likely touched:** `src/quant_ta/ichimoku.py`, `tests/unit/test_ichimoku.py`  
**Estimated scope:** Small (2 files)

---

## Task 12: Quantitative VSA (Volume Spread Analysis) Detector
**Commit:** `feat(quant-ta): add deterministic VSA detector (Stopping Vol, No Supply, Pocket Pivot, Upthrust)`  
**Description:** Tính `Spread Ratio`, `Close Location Value (CLV)`, `Relative Volume (RVol)` bằng Polars và phát hiện tự động 5 mẫu hình VSA kinh điển (`STOPPING_VOLUME`, `NO_SUPPLY`, `POCKET_PIVOT_BREAKOUT`, `UPTHRUST_DISTRIBUTION`, `EFFORT_VS_RESULT_WARN`) kèm timestamp/giá để gắn Marker lên biểu đồ.

**Acceptance criteria:**
- [x] Mỗi trong 5 mẫu hình VSA đều có Unit Test kiểm chứng đúng mẫu (True Positive) và không báo giả khi khối lượng/CLV không đạt ngưỡng (True Negative).
- [x] Xử lý an toàn trường hợp phiên nến Doji/Trần-Sàn cứng (`High == Low` → tránh chia cho 0 khi tính `CLV`).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_vsa_detector.py`

**Dependencies:** Task 9  
**Files likely touched:** `src/quant_ta/vsa_detector.py`, `tests/unit/test_vsa_detector.py`  
**Estimated scope:** Small (2 files)

---

## Task 13: ATR Trade Setup Calculator & Ma trận Hợp lưu FA × TA
**Commit:** `feat(quant-ta): implement ATR Entry/SL/Target setup calculator and FA-TA confluence matrix`  
**Description:** Tổng hợp kết quả từ RRG, Cycle, Ichimoku, VSA và `ATR(14)` để tính vùng giá tham chiếu (`entry_zone`, `stop_loss`, `target_1`, `target_2`, `risk_reward_ratio`) thỏa mãn bất đẳng thức quản trị rủi ro (`SL < Entry < Target`), đồng thời phân loại 5 trạng thái Hợp lưu FA × TA (`HIGH_CONVICTION_SETUP`, `CONSTRUCTIVE_WATCHLIST`, `WAIT_FOR_PULLBACK`, `SPECULATIVE_TRAP_WARNING`, `AVOID_OR_DEFENSIVE`).

**Acceptance criteria:**
- [x] Mọi kịch bản Mua sinh ra luôn thỏa `0 < stop_loss < entry_low <= entry_high < target_1 < target_2` và `R:R` chính xác.
- [x] Nếu FA có Cờ Đỏ nghiêm trọng dù TA đang Breakout, tự động gắn nhãn `SPECULATIVE_TRAP_WARNING`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_setup_calculator.py`
- [x] Full suite pass: `uv run pytest -m "not live" --cov=src` (43 passed, 94% coverage)

**Dependencies:** Task 7, Task 10, Task 11, Task 12  
**Files likely touched:** `src/quant_ta/setup_calculator.py`, `src/quant_ta/engine.py`, `tests/unit/test_setup_calculator.py`  
**Estimated scope:** Small (3 files)

### Checkpoint 3 — Merge PR #3 (`feat/polars-sector-rrg-and-ta-engine`)
- [x] Toàn bộ FA + TA Engine chạy 100% deterministic bằng Python/Polars, CI xanh
- [x] Merge PR #3 vào `main`, tạo milestone tag **`v0.2.0`**, xóa nhánh

---

# PR #4 — Phase 3: Dual-Mode Vietnamese BCTC PDF Parser & Contextual Hybrid RAG
**Branch:** `feat/vietnamese-pdf-parser-and-hybrid-rag`  
**Target Tag sau merge:** `v0.3.0`

## Task 14: Dual-Mode Vietnamese PDF Parser (`IBM Docling` + `LlamaParse`/`Gemini Vision` Fallback)
**Commit:** `feat(rag): build dual-mode Vietnamese BCTC PDF parser with Docling TableFormer and scan fallback`  
**Description:** Xây dựng bộ bóc tách BCTC PDF tiếng Việt tự động kiểm tra mật độ ký tự từng trang: trang Digital PDF chạy qua **IBM Docling** (TableFormer, giữ nguyên bảng Markdown + trích tọa độ `bbox` và `page_number` cho Click-to-Verify); trang scan dấu đỏ hoặc bảng lỗi tự động định tuyến sang **LlamaParse** / **Gemini Flash Vision**.

**Acceptance criteria:**
- [x] Bảng số liệu tài chính được giữ nguyên vẹn thành 1 chunk Markdown (không bị cắt giữa chừng hàng/cột), tối đa 2,048 tokens.
- [x] Văn bản thuyết minh tường thuật cắt theo đoạn (`800` tokens, overlap `120` tokens) có đủ `section_title`, `page_number`, `bbox`, `parser_engine`.
- [x] Unit test kiểm chứng cả 2 nhánh (Digital PDF mẫu + Simulated Scanned Page kích hoạt fallback).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_pdf_parser.py`

**Dependencies:** Task 3  
**Files likely touched:** `src/rag/__init__.py`, `src/rag/schemas.py`, `src/rag/pdf_parser.py`, `tests/unit/test_pdf_parser.py`  
**Estimated scope:** Medium (4 files)

---

## Task 15: Anthropic Contextual Retrieval Enricher (Tiếng Việt)
**Commit:** `feat(rag): add Anthropic-style Vietnamese contextual retrieval enricher`  
**Description:** Triển khai `contextualizer.py` sử dụng Tier 1 LLM (`gemini-2.5-flash` / `gpt-4o-mini`, chạy bất đồng bộ có concurrency limit) để tạo tiền tố ngữ cảnh tiếng Việt 2 câu `<context>...</context>` gắn lên đầu mỗi chunk/bảng trước khi tạo embedding và BM25 index.

**Acceptance criteria:**
- [x] Mỗi chunk đều có `context_prefix` nêu rõ Tên công ty, Mã CP, Năm tài chính, Số trang/Thuyết minh và Đơn vị tiền tệ.
- [x] Hỗ trợ batch async với `asyncio.Semaphore` + fallback an toàn về template metadata nếu API LLM tạm thời lỗi.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_contextualizer.py`

**Dependencies:** Task 14  
**Files likely touched:** `src/rag/contextualizer.py`, `tests/unit/test_contextualizer.py`  
**Estimated scope:** Small (2 files)

---

## Task 16: Vietnamese Word Tokenizer (`underthesea`/`pyvi`) & Qdrant Cloud Hybrid Vector Store
**Commit:** `feat(rag): add Vietnamese compound-word BM25 tokenizer and Qdrant hybrid collection`  
**Description:** Cài đặt bộ tách từ tiếng Việt bảo toàn từ ghép tài chính (*"nợ_ngắn_hạn"*, *"phải_thu_khó_đòi"*, *"thuyết_minh_18"*) để sinh Sparse Vector (BM25/TF-IDF) chuẩn xác cho Qdrant; cấu hình `QdrantHybridStore` (AsyncQdrantClient) tạo collection có cả Dense vector + Sparse vector + Payload Index trên `ticker`, `fiscal_year`, `content_type`.

**Acceptance criteria:**
- [x] Tokenizer giữ nguyên các mã thuyết minh (`V.14`, `TM 18`) và cụm từ kế toán ghép tiếng Việt.
- [x] `upsert_chunks()` đồng bộ lưu đồng thời vào bảng `filing_chunks` (Postgres — phục vụ Click-to-Verify) và Qdrant (Dense + Sparse).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_vn_tokenizer_and_store.py`

**Dependencies:** Task 15  
**Files likely touched:** `src/rag/vn_tokenizer.py`, `src/rag/vector_store.py`, `tests/unit/test_vn_tokenizer_and_store.py`  
**Estimated scope:** Small (3 files)

---

## Task 17: Hybrid Retriever (Qdrant Native RRF + Cohere Rerank 3.5) & Script Pre-Index VN30
**Commit:** `feat(rag): implement Qdrant native RRF hybrid retriever with Cohere Rerank 3.5 and VN30 seed CLI`  
**Description:** Xây dựng truy xuất lai bằng Qdrant Universal Query API (`Prefetch` Dense Top 30 + Sparse Top 30 → Native `RrfFusion` $k=60$ → Top 20) lọc chặt theo `ticker` và `fiscal_year`, sau đó chấm lại qua **`Cohere Rerank 3.5`** giữ Top 5–6 chunks có `relevance_score >= 0.35`; viết script CLI nạp sẵn BCTC PDF FY2024–FY2025 cho bộ VN30 Phi tài chính.

**Acceptance criteria:**
- [x] Chunks có `relevance_score < 0.35` bị loại bỏ triệt để (chống nhiễu ngữ cảnh & hỗ trợ từ chối câu bẫy).
- [x] Hỗ trợ fallback an toàn về thứ hạng RRF nếu Cohere API tạm thời hết quota/timeout.
- [x] CLI script `scripts/ingest_vn30_pdfs.py` chạy idempotent (nạp lại không nhân đôi chunks).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_hybrid_retriever.py`
- [x] Full suite pass: `uv run pytest -m "not live" --cov=src` (55 passed)

**Dependencies:** Task 16  
**Files likely touched:** `src/rag/hybrid_retriever.py`, `scripts/ingest_vn30_pdfs.py`, `tests/unit/test_hybrid_retriever.py`  
**Estimated scope:** Small (3 files)

### Checkpoint 4 — Merge PR #4 (`feat/vietnamese-pdf-parser-and-hybrid-rag`)
- [x] Toàn bộ pipeline PDF → Contextual → Qdrant RRF → Cohere Rerank 3.5 chạy mượt và bảo toàn `bbox` Click-to-Verify
- [x] Merge PR #4 vào `main`, tạo milestone tag **`v0.3.0`**, xóa nhánh

---

# PR #5 — Phase 3B: Forensic YoY BCTC Diff & ICB Peer Comparison
**Branch:** `feat/forensic-yoy-diff-and-peer-compare`

## Task 18: Forensic YoY BCTC Diff Engine (FY2024 vs FY2025)
**Commit:** `feat(forensic): implement semantic YoY BCTC footnote diff engine`  
**Description:** Ghép cặp ngữ nghĩa các đoạn thuyết minh & báo cáo ban lãnh đạo giữa 2 năm tài chính (`base_year` vs `compare_year`) bằng Cosine Similarity, phân loại `NEW_RISK_ADDED` (đoạn mới hoàn toàn) và `TONE_SHIFT` (thay đổi sắc thái đáng kể), dùng 1 call LLM structured output tóm tắt hàm ý đầu tư và lưu cache vào bảng `filing_diffs`.

**Acceptance criteria:**
- [x] Trả về cấu trúc diff có cả trích đoạn cũ (`old_text`), trích đoạn mới (`new_text`), nhãn phân loại, và `investment_implication`.
- [x] Kết quả được cache trong bảng `filing_diffs` (không gọi lại LLM cho cùng cặp năm).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_yoy_diff.py`

**Dependencies:** Task 17  
**Files likely touched:** `src/forensic/__init__.py`, `src/forensic/schemas.py`, `src/forensic/yoy_diff.py`, `tests/unit/test_yoy_diff.py`  
**Estimated scope:** Medium (4 files)

---

## Task 19: Quantitative ICB Peer Comparator
**Commit:** `feat(forensic): add deterministic ICB peer comparison matrix builder`  
**Description:** So sánh song song 2–3 doanh nghiệp cùng ngành ICB (vd `FPT vs CMG`, `HPG vs HSG`, `MWG vs FRT`) trên toàn bộ chỉ số VAS xác định từ `financial_snapshots`, kèm nhận định chênh lệch cơ cấu định lượng.

**Acceptance criteria:**
- [x] Chặn và cảnh báo hợp lý nếu người dùng cố so sánh chéo mã Phi tài chính với Ngân hàng.
- [x] 100% giá trị số liệu lấy từ `financial_snapshots` (zero LLM math).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_peer_compare.py`

**Dependencies:** Task 7  
**Files likely touched:** `src/forensic/peer_compare.py`, `tests/unit/test_peer_compare.py`  
**Estimated scope:** Small (2 files)

### Checkpoint 5 — Merge PR #5 (`feat/forensic-yoy-diff-and-peer-compare`)
- [x] Unit tests Forensic + Peer pass 100%, CI xanh
- [x] Merge PR #5 vào `main`, xóa nhánh

---

# PR #6 — Phase 4: LangGraph Multi-Agent Orchestrator & 2-Stage Critic Guardrail
**Branch:** `feat/langgraph-multi-agent-and-2stage-critic`  
**Target Tag sau merge:** `v0.4.0`

## Task 20: Định nghĩa `AgentState` & Tiered LLM Factory (`RetryPolicy`)
**Commit:** `feat(agents): define AgentState schemas and tiered LLM provider factory`  
**Description:** Triển khai `src/agents/state.py` theo Section 8.1 của Blueprint v3 (gồm reducers `operator.add` cho `messages` và `execution_logs`) và `src/agents/llm_factory.py` hỗ trợ phân tầng Tier 1 (rẻ/nhanh: Router, News Batch) vs Tier 2 (suy luận sâu: Synthesizer, Stage 2 Critic) có `temperature=0.0` cho Audit & Structured Output.

**Acceptance criteria:**
- [x] Toàn bộ structured outputs (`RouterDecision`, `NewsBatchSentiment`, `SynthesisPayload`, `CriticEvaluation`) được ép kiểu chặt bằng Pydantic v2.
- [x] Dễ dàng đổi provider (OpenAI / Gemini / Anthropic) qua `.env` mà không sửa code node.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_agent_state.py`
- [x] Type check: `uv run mypy src/agents/state.py src/agents/llm_factory.py`

**Dependencies:** Task 2  
**Files likely touched:** `src/agents/__init__.py`, `src/agents/state.py`, `src/agents/llm_factory.py`, `tests/unit/test_agent_state.py`  
**Estimated scope:** Medium (4 files)

---

## Task 21: Hybrid Router/Planner Node & 4 Parallel Worker Nodes (FA, RAG, News, TA)
**Commit:** `feat(agents): implement Hybrid Router (Form+Chat) and 4 parallel worker nodes`  
**Description:** Viết `router_node.py` xử lý mượt cả 2 chế độ (`FULL_REPORT` chạy đủ 4 workers; `COPILOT_CHAT` tự trích xuất `ticker` và chọn đúng tập con workers cần thiết để giảm latency) cùng 4 worker nodes chạy bất đồng bộ: `fa_node.py`, `rag_node.py`, `news_node.py` (chấm 15 tin tiếng Việt trong 1 batch structured call), `ta_node.py`.

**Acceptance criteria:**
- [x] Khi hỏi riêng về kỹ thuật/cắt lỗ trong Chat, Router chỉ gọi `quant_ta` (bỏ qua RAG & News).
- [x] Khi chạy `FULL_REPORT`, Router tạo đủ 3 `sub_queries` chuyên sâu và kích hoạt đồng thời cả 4 workers.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_agent_workers.py`

**Dependencies:** Task 7, Task 8, Task 13, Task 17, Task 20  
**Files likely touched:** `src/agents/prompts/router.py`, `src/agents/nodes/router_node.py`, `src/agents/nodes/workers.py`, `tests/unit/test_agent_workers.py`  
**Estimated scope:** Medium (4 files)

---

## Task 22: FA × TA Confluence Synthesizer Node & Institutional Vietnamese Prompts
**Commit:** `feat(agents): add FA-TA confluence synthesizer node with structured citation claims`  
**Description:** Viết `synthesizer_node.py` và system prompt chuẩn quỹ đầu tư tiếng Việt bắt buộc tuân thủ: chỉ dùng số liệu từ `fa_metrics` & `ta_analysis`, gắn thẻ trích dẫn `[CITE:chunk_id]`, đính kèm Disclaimer pháp lý, và xuất đồng thời `draft_markdown` + `claimed_fa_metrics` + `claimed_ta_setup` + `used_citation_ids` để phục vụ Stage 1 Verifier. Khi `retry_count > 0`, đọc và sửa triệt để từng lỗi trong `critic_issues`.

**Acceptance criteria:**
- [x] Output luôn đúng schema `SynthesisPayload` gồm cả Markdown và danh sách claims để kiểm toán xác định.
- [x] Khi nhận `critic_issues` ở lượt retry, prompt truyền thẳng lỗi cụ thể và hướng dẫn sửa bắt buộc.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_synthesizer_node.py`

**Dependencies:** Task 21  
**Files likely touched:** `src/agents/prompts/synthesizer.py`, `src/agents/nodes/synthesizer_node.py`, `tests/unit/test_synthesizer_node.py`  
**Estimated scope:** Small (3 files)

---

## Task 23: Two-Stage Critic Guardrail (Stage 1 Python FA+TA+Cite Verifier + Stage 2 LLM Auditor)
**Commit:** `feat(agents): implement 2-stage Critic guardrail with <20ms Python verifier and short-circuit`  
**Description:** Xây dựng trái tim chống ảo giác của Vesto:
- `verifier.py` (**Stage 1 Python, \$0, <20ms**): chuẩn hóa đơn vị VN (`normalize_vn_unit`), so khớp 100% số liệu VAS ($\le 0.01\%$), kiểm tra bất đẳng thức & công thức TA (`SL < Entry < Target`, `R:R`), và kiểm tra 100% `[CITE:id]` tồn tại trong retrieved chunks.
- `critic_node.py`: nếu Stage 1 FAIL → **short-circuit** bỏ qua Stage 2, trả thẳng lỗi về Synthesizer; chỉ gọi **Stage 2 LLM Semantic Auditor (`temp=0.0`)** khi Stage 1 PASS 100%.

**Acceptance criteria:**
- [x] **Adversarial Test Suite bắt 100% 4 loại lỗi tiêm giả lập:** (A) Sai số liệu VAS (`42.5%` vs `38.6%`), (B) Sai logic TA (`Stop-Loss > Entry` hoặc sai `R:R`), (C) Trích dẫn thuyết minh ảo (`[CITE:TM_31_FAKE]`), (D) Mâu thuẫn định tính FA×TA (xúi mua đuổi khi `WAIT_FOR_PULLBACK`).
- [x] Chứng minh qua mock spy rằng Stage 2 LLM **không bị gọi** (0 token) khi Stage 1 đã bắt lỗi.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_two_stage_critic.py`

**Dependencies:** Task 22  
**Files likely touched:** `src/agents/verifier.py`, `src/agents/prompts/critic.py`, `src/agents/nodes/critic_node.py`, `tests/unit/test_two_stage_critic.py`  
**Estimated scope:** Medium (4 files)

---

## Task 24: Compile LangGraph Cyclic Workflow + `AsyncPostgresSaver` Checkpointer
**Commit:** `feat(agents): compile stateful LangGraph workflow with AsyncPostgresSaver and RetryPolicy`  
**Description:** Ráp nối toàn bộ đồ thị trong `src/agents/graph.py` với Parallel Fan-Out cho 4 workers, Conditional Edge cho vòng lặp tự sửa sai (`max_retries = 2`), bọc `RetryPolicy` cho các node gọi API, và tích hợp `AsyncPostgresSaver` để lưu lịch sử phiên phân tích + Copilot Chat đa lượt theo `thread_id`.

**Acceptance criteria:**
- [x] Integration test (mock LLM) xác nhận trọn vẹn luồng: `Router → 4 Workers song song → Synthesizer Draft #1 (bơm lỗi) → Stage 1 FAIL → Synthesizer Draft #2 (đã sửa) → Stage 1 & 2 PASS → END`.
- [x] Test hội thoại 2 lượt trên cùng `thread_id` xác nhận lượt 2 đọc được ngữ cảnh từ lượt 1 qua checkpointer.

**Verification:**
- [x] Tests pass: `uv run pytest tests/integration/test_langgraph_workflow.py`

**Dependencies:** Task 23  
**Files likely touched:** `src/agents/graph.py`, `tests/integration/test_langgraph_workflow.py`  
**Estimated scope:** Small (2 files)

### Checkpoint 6 — Merge PR #6 (`feat/langgraph-multi-agent-and-2stage-critic`)
- [x] Review kỹ với subagent `code-reviewer` cho toàn bộ logic `verifier.py` & `graph.py`
- [x] CI xanh 100%, Merge PR #6 vào `main`, tạo milestone tag **`v0.4.0`**, xóa nhánh

---

# PR #7 — Phase 5: FastAPI Streaming Gateway, Click-to-Verify API & Langfuse Observability
**Branch:** `feat/fastapi-sse-gateway-and-langfuse`  
**Target Tag sau merge:** `v0.5.0`

## Task 25: FastAPI Bootstrap, Lifespan, Health Endpoint & Langfuse/OTel Tracing
**Commit:** `feat(api): setup FastAPI async lifespan, DI, health check, and Langfuse tracing`  
**Description:** Khởi tạo `src/api/main.py` (CORS cấu hình chặt cho Vercel/localhost, lifespan khởi tạo DB pool, Qdrant, Redis, `AsyncPostgresSaver`, `APScheduler`), `src/api/dependencies.py`, `GET /health` (báo trạng thái sống còn 3 DB + timestamp lần sync Cron gần nhất) và `src/core/tracing.py` (Langfuse `CallbackHandler` + ghi 3 custom scores).

**Acceptance criteria:**
- [x] `GET /health` trả về trạng thái chi tiết của Postgres, Qdrant, Redis và `last_ohlcv_sync_at`.
- [x] Langfuse tracer an toàn khi chạy local không có key (no-op fallback sạch sẽ).

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_health_and_tracing.py`

**Dependencies:** Task 24  
**Files likely touched:** `src/core/tracing.py`, `src/api/__init__.py`, `src/api/main.py`, `src/api/dependencies.py`, `src/api/routes/health.py`, `tests/unit/test_health_and_tracing.py`  
**Estimated scope:** Medium (6 -> tách gọn `tracing.py` vào commit riêng nếu cần)

---

## Task 26: Endpoints Radar Ngành RRG, Screener, Chart TradingView v5 & Forensic
**Commit:** `feat(api): add sector RRG, VN30 screener, chart payload, and forensic diff/peer endpoints`  
**Description:** Triển khai bộ REST endpoints đọc nhanh (có cache Redis): `GET /api/v1/sectors/rrg`, `GET /api/v1/screener`, `GET /api/v1/chart/{ticker}?tf=1D|1W` (format chuẩn TradingView Lightweight Charts v5), `GET /api/v1/forensic/{ticker}/diff`, và `GET /api/v1/forensic/peers`.

**Acceptance criteria:**
- [x] Response models được định nghĩa tường minh bằng Pydantic v2, tự sinh OpenAPI docs (`/docs`) chuẩn xác.
- [x] Cache Redis hoạt động (hit/miss rõ ràng) giúp thời gian phản hồi chart & RRG < 100ms.

**Verification:**
- [x] Tests pass: `uv run pytest tests/integration/test_market_routes.py`

**Dependencies:** Task 13, Task 18, Task 19, Task 25  
**Files likely touched:** `src/api/schemas.py`, `src/api/routes/sectors.py`, `src/api/routes/chart.py`, `src/api/routes/forensic.py`, `tests/integration/test_market_routes.py`  
**Estimated scope:** Medium (5 files)

---

## Task 27: SSE Streaming Endpoints (`/analyze/stream`, `/chat/stream`), Click-to-Verify & BYOD PDF Upload
**Commit:** `feat(api): add SSE streaming for analysis/chat, Click-to-Verify chunk API, and BYOD PDF upload`  
**Description:** Triển khai `POST /api/v1/analyze/stream` & `POST /api/v1/chat/stream` sử dụng `sse-starlette` phát sự kiện theo từng node LangGraph (`job_started`, `node_update`, `critic_audit`, `final_report`), endpoint `GET /api/v1/filings/{ticker}/{year}/chunk/{chunk_id}` cho Click-to-Verify, và `POST /api/v1/ingest/document` (validate file PDF <= 25MB, magic bytes `%PDF-`, xử lý background an toàn).

**Acceptance criteria:**
- [x] Integration test xác nhận SSE stream phát đầy đủ chuỗi event hợp lệ JSON và đóng stream sạch sẽ.
- [x] Upload PDF chặn mọi file giả mạo không phải PDF hoặc vượt dung lượng cho phép (`400`/`413`).
- [x] Lưu đầy đủ metadata phiên phân tích (`latency_ms`, `cost_usd`, `critic_passed`, `stage1_errors_caught`) vào bảng `analysis_jobs`.

**Verification:**
- [x] Tests pass: `uv run pytest tests/integration/test_sse_and_documents.py`
- [x] Security check: Review input validation & upload handling với `security-auditor`

**Dependencies:** Task 25, Task 26  
**Files likely touched:** `src/api/routes/analysis.py`, `src/api/routes/documents.py`, `tests/integration/test_sse_and_documents.py`  
**Estimated scope:** Small (3 files)

### Checkpoint 7 — Merge PR #7 (`feat/fastapi-sse-gateway-and-langfuse`)
- [x] Toàn bộ Backend API chạy end-to-end với Swagger UI sạch, SSE stream mượt, trace hiện trên Langfuse
- [x] Chạy `security-auditor` review file upload + CORS + error handling
- [x] Merge PR #7 vào `main`, tạo milestone tag **`v0.5.0`**, xóa nhánh

---

# PR #8 — Phase 6: Dual Evaluation (`VN-FinBench-50` Ablation + TA Walk-Forward Backtest) & Eval Gate
**Branch:** `eval/vn-finbench-50-and-ta-backtest`  
**Target Tag sau merge:** `v0.6.0`

## Task 28: Xây dựng Dataset Chuẩn Mở `VN-FinBench-50`
**Commit:** `eval(dataset): curate VN-FinBench-50 audited Vietnamese BCTC benchmark dataset`  
**Description:** Soạn thảo `evaluation/datasets/vn_finbench_50.json` gồm 50 câu hỏi thẩm định có đáp án chuẩn từ BCTC kiểm toán thật của 5 mã VN30 (`FPT`, `HPG`, `MWG`, `VNM`, `PNJ`): 15 câu tra cứu bảng, 15 câu tính tỷ số VAS, 12 câu rủi ro thuyết minh kiểm toán, và 8 câu hỏi bẫy không có trong BCTC (kèm `expected_refusal: true`).

**Acceptance criteria:**
- [x] Đủ 50 mẫu validate qua Pydantic `BenchmarkItem` schema, mọi câu đều ghi rõ `ticker`, `fiscal_year`, `category`, `ground_truth_answer`, `expected_numbers`, `source_page`.
- [x] Đảm bảo phân bố cân bằng trên cả 5 mã doanh nghiệp và đủ 8 câu bẫy chống ảo giác.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_benchmark_dataset.py`

**Dependencies:** Task 17  
**Files likely touched:** `evaluation/__init__.py`, `evaluation/schemas.py`, `evaluation/datasets/vn_finbench_50.json`, `tests/unit/test_benchmark_dataset.py`  
**Estimated scope:** Medium (4 files)

---

## Task 29: 4-Tier RAG Ablation Runner & GitHub Actions CI Eval Gate
**Commit:** `eval(rag): implement 4-tier VN-FinBench-50 ablation harness and CI eval-gate workflow`  
**Description:** Viết `evaluation/run_ablation.py` chạy so sánh công bằng 4 kiến trúc (`Naive RAG` → `Hybrid Dense+BM25` → `+Contextual+Cohere Rerank 3.5` → `Full Vesto + 2-Stage Critic`) trên `VN-FinBench-50`, xuất `evaluation/benchmark_results.md` & JSON cho Frontend, và cấu hình `.github/workflows/eval-gate.yml` tự động chặn PR nếu tụt ngưỡng (`Faithfulness < 0.95` hoặc `Exact-Match < 0.98`).

**Acceptance criteria:**
- [x] Tính tự động đủ 5 trục: Ragas `Faithfulness`, Python `Numerical Exact-Match`, `Context Recall`, `Unanswerable Refusal Rate`, `P95 Latency` & `Cost/Query ($)`.
- [x] Cờ `--assert-thresholds` trả về exit code `1` nếu bất kỳ chỉ số nào dưới ngưỡng Production.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_ablation_metrics.py`
- [x] Manual check: Chạy Official Ablation ghi lại bảng số liệu thật vào `evaluation/benchmark_results.md`

**Dependencies:** Task 27, Task 28  
**Files likely touched:** `evaluation/metrics.py`, `evaluation/run_ablation.py`, `evaluation/benchmark_results.md`, `.github/workflows/eval-gate.yml`, `tests/unit/test_ablation_metrics.py`  
**Estimated scope:** Medium (5 files)

---

## Task 30: Quantitative TA Walk-Forward Backtest (3 Năm VN30 · Net 0.25%) & Benchmark API
**Commit:** `eval(quant-ta): add 3-year VN30 walk-forward TA backtest (net 0.25% VN fees) and API endpoint`  
**Description:** Viết `evaluation/run_ta_backtest.py` kiểm thử bộ tín hiệu hợp lưu trên 3 năm dữ liệu lịch sử VN30: tuân thủ tuyệt đối **Zero Look-Ahead Bias** (khớp lệnh tại giá mở cửa `T+1`), quy tắc `T+2.5` của HOSE, trừ đủ **0.25% phí giao dịch + thuế bán**, báo cáo *Win-Rate, Expectancy, Profit Factor, Max Drawdown* so với `VN-Index`; nối endpoint `GET /api/v1/benchmarks/report`.

**Acceptance criteria:**
- [x] Unit test kiểm chứng chặt chẽ **Zero Look-Ahead Bias** (thay đổi giá tương lai từ `T+2` trở đi không làm thay đổi tín hiệu ngày `T`).
- [x] Kết quả backtest được xuất JSON phục vụ trực tiếp Tab 4 của Frontend.

**Verification:**
- [x] Tests pass: `uv run pytest tests/unit/test_ta_backtest.py`
- [x] Manual check: Chạy `uv run python -m evaluation.run_ta_backtest --live` xuất báo cáo sạch

**Dependencies:** Task 13, Task 26  
**Files likely touched:** `evaluation/run_ta_backtest.py`, `src/api/routes/benchmarks.py`, `tests/unit/test_ta_backtest.py`  
**Estimated scope:** Small (3 files)

### Checkpoint 8 — Merge PR #8 (`eval/vn-finbench-50-and-ta-backtest`)
- [x] Có bảng số liệu thật từ cả `VN-FinBench-50` Ablation lẫn 3Y VN30 TA Backtest
- [x] CI xanh, Merge PR #8 vào `main`, tạo milestone tag **`v0.6.0`**, xóa nhánh

---

# PR #9 — Phase 7: Next.js 14 Interactive Workstation & TradingView Lightweight Charts v5
**Branch:** `feat/nextjs-workstation-and-charts-v5`  
**Target Tag sau merge:** `v0.9.0`

## Task 31: Khởi tạo Next.js 14 App + Typed API/SSE Client + Tab 1 (RRG & VN30 Screener)
**Commit:** `feat(frontend): scaffold Next.js 14 app with typed SSE client and Sector RRG Tab`  
**Description:** Dựng frontend Next.js 14 (App Router, TypeScript strict, TailwindCSS), viết typed API & SSE client (`frontend/lib/api.ts`), thanh Header trạng thái Auto-Sync DB + chọn mã CP, và **Tab 1** hiển thị biểu đồ tương tác **Radar Sức mạnh Ngành RRG (4 góc phần tư + đuôi 5 tuần)** kết nối trực tiếp bảng lọc cổ phiếu VN30.

**Acceptance criteria:**
- [x] `npm run lint`, `npx tsc --noEmit`, `npm run build` pass 0 lỗi.
- [x] Bấm vào 1 nhóm ngành trên RRG lọc tức thì bảng cổ phiếu và bấm "Phân tích →" chuyển mượt sang Tab 2.

**Verification:**
- [x] Build & Type check: `cd frontend && npm run lint && npx tsc --noEmit && npm run build`

**Dependencies:** Task 26  
**Files likely touched:** `frontend/package.json`, `frontend/lib/api.ts`, `frontend/app/layout.tsx`, `frontend/components/SectorRRGTab.tsx`, `frontend/app/page.tsx`  
**Estimated scope:** Medium (5 files)

---

## Task 32: Tab 2 — TradingView Lightweight Charts v5 (Ichimoku/VSA/ATR) + Live SSE + Click-to-Verify PDF + Copilot Chat
**Commit:** `feat(frontend): build FA-TA workstation with Lightweight Charts v5, Click-to-Verify, and Copilot Chat`  
**Description:** Xây dựng màn hình trung tâm của Vesto gồm: (1) Live SSE Agent Execution Visualizer (4 workers song song + trạng thái Critic retry), (2) Biểu đồ **`TradingView Lightweight Charts v5`** Multi-Pane (Nến Nhật + Mây Ichimoku + VSA Markers + Đường Entry/SL/Target ATR + Volume/RSI, đổi khung `1D`/`1W`), (3) Split View Báo cáo Memo có nút trích dẫn `[1]`–`[4]` highlight tức thì trang BCTC gốc bên phải, (4) **Khung Chat Copilot** đa lượt gắn `thread_id` + nút Upload PDF bổ sung.

**Acceptance criteria:**
- [x] Biểu đồ Lightweight Charts v5 vẽ mượt trên cả desktop & mobile, bật/tắt được các lớp Ichimoku/VSA/ATR không gây memory leak khi unmount.
- [x] Bấm vào bất kỳ thẻ citation `[CITE]` trong cả Memo lẫn Chat đều gọi đúng API chunk và highlight vùng trích dẫn bên khung phải.

**Verification:**
- [x] Build & Type check: `cd frontend && npm run lint && npx tsc --noEmit && npm run build`
- [x] Manual check: Verify thực tế luồng Live SSE + Click-to-Verify + Chat 2 lượt trên browser

**Dependencies:** Task 27, Task 31  
**Files likely touched:** `frontend/components/IchimokuChart.tsx`, `frontend/components/LiveAgentGraph.tsx`, `frontend/components/MemoAndChatPane.tsx`, `frontend/components/FilingViewerPane.tsx`, `frontend/components/WorkstationTab.tsx`  
**Estimated scope:** Medium (5 files)

---

## Task 33: Tab 3 (Forensic YoY Diff & Peer Matrix) + Tab 4 (Dual Evaluation Dashboard)
**Commit:** `feat(frontend): add Forensic YoY Diff/Peer tab and Dual Evaluation benchmark dashboard`  
**Description:** Hoàn thiện 2 tab còn lại: **Tab 3** hiển thị Forensic YoY BCTC Diff (FY2024 vs FY2025) + Bảng so sánh đối thủ cùng ngành + nhật ký kiểm toán 2-Stage Critic; **Tab 4** hiển thị biểu đồ **VN-FinBench-50 Ablation (4 cấp)** và kết quả **TA Walk-Forward Backtest VN30** tải trực tiếp từ `/api/v1/benchmarks/report`.

**Acceptance criteria:**
- [x] Cả 4 tab responsive mượt trên mobile (`375px`) lẫn desktop (`1440px`), có trạng thái loading skeleton & error boundary lịch sự.
- [x] Hiển thị rõ Disclaimer tài chính trên các màn hình có kịch bản TA.

**Verification:**
- [x] Build & Type check: `cd frontend && npm run lint && npx tsc --noEmit && npm run build`
- [x] Manual check: Duyệt kiểm tra trực quan toàn bộ 4 tab trên trình duyệt thật

**Dependencies:** Task 30, Task 32  
**Files likely touched:** `frontend/components/ForensicTab.tsx`, `frontend/components/BenchmarkTab.tsx`, `frontend/app/page.tsx`  
**Estimated scope:** Small (3 files)

### Checkpoint 9 — Merge PR #9 (`feat/nextjs-workstation-and-charts-v5`)
- [x] Full-stack Frontend ↔ Backend chạy end-to-end mượt mà trên local
- [x] Review UI/Accessibility & Performance, CI xanh cả Python lẫn Next.js
- [x] Merge PR #9 vào `main`, tạo milestone tag **`v0.9.0`**, xóa nhánh

---

# PR #10 — Phase 8: Zero-Cost Production Cloud Deploy & `v1.0.0` Portfolio Release
**Branch:** `chore/production-deploy-and-release-v1`  
**Target Tag sau merge:** **`v1.0.0`**

## Task 34: Production Dockerfile, Render/Vercel Configs & Cloud DB Seed (VN30)
**Commit:** `chore(deploy): configure production Dockerfile, Render/Vercel manifests, and cloud seed script`  
**Description:** Viết `docker/Dockerfile.api` multi-stage gọn nhẹ (không chứa dev deps), cấu hình `render.yaml` (Backend FastAPI + Cron sync) và cấu hình Vercel (Frontend Next.js), chạy Alembic migration lên **Neon Postgres**, khởi tạo **Qdrant Cloud** & **Upstash Redis**, và chạy seed nạp sẵn dữ liệu VN30 + BCTC kiểm toán lên Production.

**Acceptance criteria:**
- [x] `docker/Dockerfile.api` multi-stage non-root, `.dockerignore` loại trừ tuyệt đối `.env` và dev files; `render.yaml` & `frontend/vercel.json` hợp lệ.
- [x] `scripts/seed_production.py` chạy idempotent và vượt qua unit test kiểm định không trùng lặp bản ghi.

**Verification:**
- [x] Unit test idempotency: `uv run pytest tests/unit/test_seed_production.py` + Alembic offline SQL upgrade/downgrade

**Dependencies:** Task 33  
**Files likely touched:** `.dockerignore`, `docker/Dockerfile.api`, `render.yaml`, `frontend/vercel.json`, `scripts/seed_production.py`, `tests/unit/test_seed_production.py`  
**Estimated scope:** Small (6 files)

---

## Task 35: Final Portfolio `README.md`, `CHANGELOG.md` & Release `v1.0.0`
**Commit:** `docs(release): publish final Vesto v1.0.0 README with live demo, benchmarks, and changelog`  
**Description:** Hoàn thiện `README.md` chuẩn kỹ sư Senior gồm: Sơ đồ kiến trúc 5 tầng (Mermaid), Bảng kết quả thật **VN-FinBench-50 Ablation (4 cấp)**, Bảng kết quả thật **3Y VN30 TA Walk-Forward Backtest**, hướng dẫn chạy local 1 lệnh, runbook triển khai Cloud `$0/mo` + Rollback Plan, và cập nhật đầy đủ `CHANGELOG.md` cho bản phát hành chính thức `v1.0.0`.

**Acceptance criteria:**
- [x] Mọi con số benchmark trong `README.md` khớp 100% với file kết quả trong `evaluation/`.
- [x] Không có broken links, không lộ API keys ở bất kỳ file hay commit nào.

**Verification:**
- [x] Full CI verification (Python `ruff`, `mypy`, `pytest --cov=src`, `eval-gate`, Alembic SQL + Frontend `npm audit`, `eslint`, `tsc --noEmit`, `next build`)

**Dependencies:** Task 34  
**Files likely touched:** `README.md`, `CHANGELOG.md`, `tasks/todo.md`  
**Estimated scope:** Small (3 files)

### Checkpoint 10 — Final Production Release (`v1.0.0`)
- [ ] Merge PR #10 vào `main`
- [ ] Tạo annotated release tag: `git tag -a v1.0.0 -m "Release Vesto v1.0.0 — Production Vietnam FA+TA Multi-Agent Platform"` & push tag
- [ ] Sẵn sàng triển khai lên Render + Vercel và đưa lên đầu CV AI Engineer!
