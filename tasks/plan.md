# MASTER IMPLEMENTATION PLAN: VESTO (END-TO-END PRODUCTION)

**Source Spec:** [docs/vesto_master_blueprint_v3.md](../docs/vesto_master_blueprint_v3.md)  
**Task Tracker:** [tasks/todo.md](./todo.md)  
**Repository:** `https://github.com/thaitrongdang/Vesto.git`  
**Target Delivery:** 10 Pull Requests · 35 Atomic Tasks · 8 Phases · Release `v1.0.0`

---

## 1. TỔNG QUAN KẾ HOẠCH (OVERVIEW)

Xây dựng **Vesto** — nền tảng **AI Phân tích & Thẩm định Chứng khoán Việt Nam (HOSE / HNX) Top-Down FA × TA** đạt chuẩn Production End-to-End với chi phí server cố định **\$0/tháng**. Hệ thống kết hợp 4 lớp năng lực cốt lõi:
1. **Top-Down Sector Rotation (RRG)** & **Multi-Timeframe Cycle / Ichimoku / VSA / ATR Engine** chạy 100% xác định bằng **Polars**.
2. **VAS Fundamental Quant Engine** (`vnstock` v3 Multi-Source Adapter + Strategy Pattern tách Phi tài chính vs Ngân hàng + 5 Cờ đỏ VN).
3. **Dual-Mode Vietnamese BCTC PDF Parser** (`IBM Docling` + `LlamaParse`/`Gemini Vision` fallback) + **Anthropic Contextual Retrieval** + **Vietnamese BM25** + **Qdrant Native RRF** + **Cohere Rerank 3.5** hỗ trợ **Click-to-Verify**.
4. **LangGraph Multi-Agent Orchestrator** (`AsyncPostgresSaver` cho **Hybrid Form + Copilot Chat**, 4 Workers song song, **2-Stage Critic Guardrail** kiểm toán đồng thời số liệu VAS + logic giá TA + Citation ID) kèm **Dual Evaluation** (`VN-FinBench-50` + Walk-Forward TA Backtest).

---

## 2. KIẾN TRÚC PHỤ THUỘC & THỨ TỰ TRIỂN KHAI (DEPENDENCY GRAPH)

Tuân thủ nguyên tắc **Foundation-First & Risk-First**: chốt hạ tầng + CI + dữ liệu chuẩn trước, xử lý các điểm rủi ro cao nhất (chênh lệch tài khoản VAS của `vnstock`, PDF scan tiếng Việt, Stage 1 Python Verifier) sớm nhất để phát hiện lỗi từ đầu.

```mermaid
flowchart TB
    P0["PR #1: Foundation, DB Models & CI\n(uv, Docker, Postgres 8 tables, Ruff/Mypy/Pytest)"]

    P1["PR #2: vnstock Adapter, VAS Quant & Cron Sync\n(VCI/TCBS fallback, 12 ratios, 5 Red Flags, News RSS)"]
    P2["PR #3: Polars Sector RRG & TA/VSA Engine\n(RRG 4 quadrants, Weinstein 1W->1D, Ichimoku, VSA, ATR)"]
    P3["PR #4: Dual-Mode VN PDF Parser & Hybrid RAG\n(Docling+Fallback, Contextual, VN BM25, Qdrant RRF, Cohere 3.5)"]

    P3B["PR #5: Forensic YoY BCTC Diff & Peer Compare\n(Semantic Diff FY24 vs FY25 + ICB Peer Matrix)"]
    P4["PR #6: LangGraph Multi-Agent & 2-Stage Critic\n(Hybrid Router, 4 Parallel Workers, AsyncPostgresSaver, S1+S2)"]

    P5["PR #7: FastAPI Async Gateway, SSE & Langfuse\n(SSE /analyze & /chat, Charts API, Click-to-Verify, BYOD Upload)"]
    P6["PR #8: Dual Evaluation & CI Eval Gate\n(VN-FinBench-50 4-Tier Ablation + 3Y VN30 TA Backtest)"]

    P7["PR #9: Next.js 14 Workstation & Charts v5\n(Tab 1 RRG, Tab 2 Chart+Memo+Chat+PDF, Tab 3 Forensic, Tab 4 Eval)"]
    P8["PR #10: Cloud Deploy ($0) & Release v1.0.0\n(Vercel, Render, Neon, Qdrant Cloud, Upstash, README + Video)"]

    P0 --> P1
    P0 --> P2
    P0 --> P3
    P1 --> P3B
    P3 --> P3B
    P1 --> P4
    P2 --> P4
    P3 --> P4
    P4 --> P5
    P3B --> P5
    P5 --> P6
    P5 --> P7
    P6 --> P7
    P7 --> P8
    P6 --> P8
```

---

## 3. QUY TRÌNH GIT CHUYÊN NGHIỆP: BRANCH · ATOMIC COMMIT · PULL REQUEST · RELEASE

Để lịch sử GitHub của **Vesto** đạt chuẩn kỹ sư Production (nhà tuyển dụng mở tab *Pull Requests*, *Commits*, *Actions* và *Releases* đều thấy sự kỷ luật cao nhất), toàn bộ quá trình code bắt buộc tuân thủ **Trunk-Based Development**:

### 3.1. Quy tắc Branching (10 Short-Lived Feature Branches)
* Nhánh `main` **luôn luôn xanh (green CI)** và có thể deploy bất kỳ lúc nào — **tuyệt đối không code trực tiếp trên `main`**.
* Mỗi Phase/Slice mở **1 nhánh ngắn hạn** tách từ `main` mới nhất theo chuẩn đặt tên:
  * `chore/<scope>` — Hạ tầng, tooling, CI/CD, deploy
  * `feat/<scope>` — Tính năng mới (1 module/slice hoàn chỉnh)
  * `eval/<scope>` — Benchmark, datasets, evaluation harness
  * `fix/<scope>` — Sửa lỗi phát sinh
* Sau khi PR được review & merge vào `main` → **xóa nhánh feature ngay** (local + remote) để giữ repo luôn gọn.

### 3.2. Bản đồ 10 Pull Requests & Semantic Version Milestones

| PR # | Tên Branch | Phạm vi Deliverables | Số Tasks | Milestone Tag |
| :--- | :--- | :--- | :---: | :--- |
| **PR #1** | `chore/bootstrap-infra-and-ci` | `uv`, `pyproject.toml`, Docker Compose, 8 bảng SQLAlchemy + Alembic, GitHub Actions CI, PR template | 4 (T01–T04) | `v0.1.0-alpha` |
| **PR #2** | `feat/vnstock-sync-and-vas-quant` | `vnstock` VCI/TCBS adapter, VAS Mapper, Strategy Pattern, 12 tỷ số + 5 Cờ đỏ VN, News RSS + Cron `15:15` | 4 (T05–T08) | — |
| **PR #3** | `feat/polars-sector-rrg-and-ta-engine` | Polars RRG 4 góc phần tư, Chu kỳ Weinstein Tuần→Ngày + Pivot, Ichimoku, VSA định lượng, ATR Setup & Confluence | 5 (T09–T13) | `v0.2.0` |
| **PR #4** | `feat/vietnamese-pdf-parser-and-hybrid-rag` | Dual-Mode Docling + LlamaParse/Gemini fallback, Anthropic Contextual Retrieval, VN BM25 (`underthesea`), Qdrant RRF, Cohere Rerank 3.5 | 4 (T14–T17) | `v0.3.0` |
| **PR #5** | `feat/forensic-yoy-diff-and-peer-compare` | Semantic YoY BCTC Diff (FY24 vs FY25) + Bảng so sánh đối thủ cùng ngành ICB | 2 (T18–T19) | — |
| **PR #6** | `feat/langgraph-multi-agent-and-2stage-critic` | `AgentState`, Hybrid Router (Form+Chat), 4 Workers song song, `AsyncPostgresSaver`, Stage 1 Python Verifier (FA+TA+Cite) + Stage 2 LLM Critic | 5 (T20–T24) | `v0.4.0` |
| **PR #7** | `feat/fastapi-sse-gateway-and-langfuse` | FastAPI Async routes, SSE `/analyze/stream` & `/chat/stream`, Chart API, Click-to-Verify API, BYOD Upload, Langfuse/OTel Tracing | 3 (T25–T27) | `v0.5.0` |
| **PR #8** | `eval/vn-finbench-50-and-ta-backtest` | Dataset mở `vn_finbench_50.json`, Ablation Runner 4 cấp, GitHub Actions `eval-gate.yml`, 3Y VN30 TA Walk-Forward Backtest (net `0.25%`) | 3 (T28–T30) | `v0.6.0` |
| **PR #9** | `feat/nextjs-workstation-and-charts-v5` | Next.js 14 Workstation 4 Tab: RRG SVG, TradingView Lightweight Charts v5 Multi-Pane, Live SSE, Click-to-Verify PDF, Copilot Chat, Eval Dashboard | 3 (T31–T33) | `v0.9.0` |
| **PR #10** | `chore/production-deploy-and-release-v1` | Production Docker/Render/Vercel configs, Cloud DB seed VN30, Smoke tests, Final README + 90s Demo Video, Changelog | 2 (T34–T35) | **`v1.0.0`** |

### 3.3. Quy tắc Atomic Commit & Conventional Commits
Mỗi Task trong `tasks/todo.md` tương ứng với **1–2 Atomic Commits** (khuyến nghị `~100–350 lines` / commit, tuyệt đối không gom cả Phase vào 1 commit khổng lồ):
```text
<type>(<scope>): <mô tả ngắn gọn bằng tiếng Anh, thì hiện tại, <= 72 ký tự>

<phần body giải thích TẠI SAO làm thay đổi này và quyết định kỹ thuật quan trọng>
```
* Ví dụ chuẩn:
  * `feat(quant-fa): add NonFinancialVASStrategy with 5 Vietnam red-flag rules`
  * `test(quant-fa): cover zero-division, negative equity, and real FPT/HPG VAS snapshots`
  * `feat(agents): implement stage-1 deterministic verifier for FA math, TA R:R, and citations`
* **Pre-Commit Hygiene bắt buộc trước MỌI commit:**
  1. `uv run ruff check . && uv run ruff format --check .` (Zero lint/format warnings)
  2. `uv run mypy src` (Strict type safety)
  3. `uv run pytest -q` (100% test suite pass)
  4. Kiểm tra tuyệt đối không lộ secrets: `git diff --staged -i -G'sk-|AIza|ghp_|cohere|langfuse_sk' --name-only` và xác nhận `.env` không nằm trong staging.

### 3.4. Quy chuẩn Mở & Merge Pull Request (PR Workflow)
Mỗi khi hoàn tất các Tasks của một nhánh:
1. Push nhánh lên GitHub: `git push -u origin <branch-name>`
2. Tạo PR chuẩn chỉnh (qua GitHub CLI `gh pr create` hoặc template `.github/pull_request_template.md`) gồm đủ 5 mục:
   * **Summary & Motivation** (liên kết tới Task IDs trong `tasks/todo.md` & mục trong Blueprint v3)
   * **Architecture / Key Decisions** (sơ đồ hoặc bảng giải thích ngắn)
   * **Verification Evidence** (paste output thực tế của `pytest`, `mypy`, `ruff`, benchmark metrics hoặc screenshot)
   * **Scope Discipline (What was NOT touched)**
   * **Checklist hoàn tất** (CI green, tests added, no secrets, docs updated)
3. **Code Review Gate** (tự chạy subagent `code-reviewer` + `security-auditor` cho các PR nhạy cảm như API/Upload PDF/Critic trước khi merge!).
4. Merge vào `main` theo kiểu **Merge Commit / Squash có kiểm soát** (giữ các atomic commits sạch khi lịch sử đẹp) → cập nhật `CHANGELOG.md` → gắn tag milestone khi hoàn tất cột mốc lớn → xóa nhánh đã merge.

---

## 4. TIÊU CHUẨN HOÀN THÀNH CHUNG (PROJECT-WIDE DEFINITION OF DONE)

Mọi Task và PR chỉ được đánh dấu `[x]` khi thỏa mãn **đồng thời**:
* [ ] Đáp ứng 100% **Acceptance Criteria** riêng của Task.
* [ ] **Zero-Hallucination Math:** Không có bất kỳ phép tính tài chính/kỹ thuật nào bị đẩy sang LLM; mọi công thức Python đều có Unit Test kiểm chứng bằng tay.
* [ ] **Type Safety & Lint:** `ruff check`, `ruff format --check`, `mypy src` pass 0 lỗi (Frontend: `npm run lint`, `npx tsc --noEmit`, `npm run build` pass 0 lỗi).
* [ ] **Test Coverage:** Code mới luôn đi kèm Unit Test (và Integration Test cho API/Graph); không mock qua loa làm mất giá trị test, không bỏ qua test bị lỗi (`skip`).
* [ ] **Clean Diff:** Không chạm code ngoài phạm vi Task, không để lại file rác/print debug, không lộ secrets.

---

## 5. CHIẾN LƯỢC PHÁT TRIỂN SONG SONG (PARALLELIZATION OPPORTUNITIES)

Sau khi **PR #1 (Foundation)** được merge vào `main`, các luồng công việc sau **độc lập hoàn toàn** và có thể triển khai song song (hoặc nối tiếp cực nhanh không chờ nhau):
* **Luồng A (FA):** PR #2 (`vnstock` + VAS Quant)
* **Luồng B (TA):** PR #3 (`Polars` Sector RRG + Cycle/Ichimoku/VSA) *(chỉ cần OHLCV schema từ PR #1 & adapter gọn)*
* **Luồng C (RAG):** PR #4 (`Docling` PDF Parser + Contextual Hybrid RAG)

Các luồng **bắt buộc tuần tự**:
* `PR #1` (DB schema) $\rightarrow$ mọi PR khác.
* `PR #2 + #3 + #4` $\rightarrow$ `PR #6` (LangGraph Multi-Agent) $\rightarrow$ `PR #7` (FastAPI SSE) $\rightarrow$ `PR #8` (VN-FinBench-50 Eval) & `PR #9` (Next.js UI) $\rightarrow$ `PR #10` (Deploy `v1.0.0`).

---

## 6. MA TRẬN RỦI RO KỸ THUẬT & BIỆN PHÁP GIẢM THIỂU

| Rủi ro | Mức độ | Biện pháp giảm thiểu chủ động (Fail-Fast) |
| :--- | :---: | :--- |
| **1. `vnstock` đổi schema hoặc rate-limit từ VCI/TCBS** | Cao | Xây Multi-Source Adapter (`VCI → TCBS → KBS`) + Rate-limiter + Lưu JSONB snapshot vào Postgres ngay khi tải; test chạy với Fixture offline trong CI (không gọi live API trong GitHub Actions!). |
| **2. BCTC PDF Việt Nam bị scan dấu đỏ hoặc bảng dài nhiều trang** | Cao | Thiết kế Dual-Mode Parser ngay từ PR #4: kiểm tra text density từng trang → Digital PDF qua **IBM Docling** (CPU), trang scan tự động qua **LlamaParse / Gemini Flash Vision**; lưu `parser_engine` để theo dõi chất lượng. |
| **3. Python 3.14 không tương thích `docling` / `vnstock` / `underthesea`** | Cao | Khóa phiên bản môi trường ảo chuẩn **`Python 3.11` hoặc `3.12`** trong `pyproject.toml` & `uv python pin 3.12` ngay từ Task 1! |
| **4. False Positive ở Stage 1 Python Verifier (lệch đơn vị tỷ/triệu VND hoặc %)** | Trung bình | Xây module `normalize_vn_unit()` chuẩn hóa triệt để đơn vị + ép Synthesizer trả `claimed_fa_metrics` & `claimed_ta_setup` theo schema chuẩn, Unit Test 100% các biến thể định dạng. |
| **5. Cold-start trên Render Free Tier làm chậm Live Demo** | Trung bình | Thiết kế Frontend hiển thị trạng thái kết nối thân thiện + pre-compute sẵn RRG, Chart, VAS snapshots trong Neon/Upstash để dữ liệu trang chủ hiện gần như tức thì. |
| **6. Tốn chi phí API LLM khi debug & chạy Ablation nhiều lần** | Trung bình | Dùng Tier 1 (`gemini-2.5-flash` / `gpt-4o-mini`) cho toàn bộ giai đoạn dev; cache kết quả embedding & contextual prefixes vào Postgres; chỉ bật flagship model cho lần chạy Official Benchmark cuối cùng. |

---

## 7. KIỂM TRA MÔI TRƯỜNG LOCAL & CÂU HỎI CẦN XÁC NHẬN TRƯỚC KHI MỞ PR #1

### Hiện trạng môi trường máy cá nhân (đã kiểm tra tự động):
* ✅ **`uv 0.12.24`** & **`Node v26.13.1`** đã sẵn sàng (`uv` sẽ tự tải và khóa **`Python 3.12`** để tránh lỗi tương thích wheel của Python `3.14.8` trên máy với `docling` / `vnstock` / `scipy`).
* ⚠️ **`docker` chưa được cài trên máy:** Không hề ảnh hưởng tiến độ — ta vẫn viết `docker/docker-compose.yml` & `Dockerfile.api` chuẩn Production, còn khi chạy dev & test trên máy sẽ hỗ trợ mượt **2 chế độ không cần Docker**: (1) Local zero-install (`SQLite async` + `Qdrant local path` + `fakeredis` cho unit/integration tests) và (2) Kết nối thẳng **Cloud Free Tier** (`Neon Postgres` + `Qdrant Cloud` + `Upstash Redis`).
* ⚠️ **`gh` (GitHub CLI) chưa được cài:** Bạn có thể cài nhanh bằng `winget install GitHub.cli` để tôi tự động mở PR & kiểm tra CI bằng lệnh `gh pr create`, hoặc tôi sẽ push branch + sinh sẵn nội dung PR chuẩn chỉnh + link mở PR 1-click trên GitHub.

### 3 điểm cần bạn xác nhận trước khi chốt Plan & bắt đầu PR #1:
1. **Dọn 7 nhánh feature cũ trên GitHub:** Bạn có muốn xóa 7 nhánh cũ của bản v1 (`feat/quant-engine`, `feat/hybrid-rag`...) trên `Vesto.git` trước khi mở **PR #1** để tab Branches/PRs hoàn toàn sạch sẽ cho Vesto không?
2. **Cách tạo Pull Request:** Bạn muốn cài `gh` CLI để tôi tạo/quản lý PR tự động từ terminal, hay bạn sẽ bấm tạo & merge PR trên giao diện GitHub sau mỗi lần tôi push branch + soạn sẵn PR body?
3. **API Keys & Cloud DB hiện có trong `.env`:** Bạn đang có sẵn key của những dịch vụ nào (ví dụ: OpenAI / Gemini / Anthropic / Cohere / Langfuse / Neon / Qdrant Cloud) để PR #1 cấu hình mặc định chuẩn ngay từ đầu?
