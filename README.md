# Vesto — Vietnam Top-Down FA × TA Multi-Agent Financial Intelligence Platform

> **Deterministic Math for Truth · Agentic LLMs for Reasoning · Click-to-Verify for Trust**

**Vesto** là nền tảng AI phân tích & thẩm định cổ phiếu Việt Nam (`HOSE` / `HNX`) chuẩn Production theo quy trình **Top-Down 4 Tầng**:
1. **Radar Sức mạnh Ngành (Sector Rotation RRG vs VN-Index):** Tính toán xác định bằng `Polars` (*JdK RS-Ratio*, *RS-Momentum*, đuôi 5 tuần, độ rộng `% > MA50`).
2. **Thẩm định Cơ bản VAS (`src/quant_fa/`):** Đồng bộ dữ liệu chuẩn hóa từ `vnstock` (`VCI` → `TCBS` → `KBS`), Strategy Pattern tách nhóm Phi tài chính vs Ngân hàng, 12 tỷ số định lượng + 5 Cờ đỏ đặc thù thị trường Việt Nam.
3. **Phân tích Kỹ thuật, Chu kỳ & VSA (`src/quant_ta/`):** 100% xác định bằng `Polars` (*Chu kỳ 4 pha Stan Weinstein Tuần→Ngày*, *Pivot ZigZag*, *Ichimoku Kinko Hyo*, *VSA Định lượng*, *Kịch bản Entry/Stop-Loss/Target theo ATR* + *Ma trận Hợp lưu FA × TA*).
4. **Dual-Mode Vietnamese BCTC PDF RAG & 2-Stage Critic Guardrail:** `IBM Docling` (TableFormer + `bbox`) + fallback `LlamaParse`/`Gemini Vision`, *Anthropic Contextual Retrieval*, tách từ tiếng Việt BM25 + *Qdrant Native RRF* + *Cohere Rerank 3.5*, điều phối bằng `LangGraph` (`AsyncPostgresSaver`) với Guardrail 2 tầng (Stage 1 Python `<20ms / $0` + Stage 2 LLM `temp=0.0`).

---

## Documentation & Roadmap

* **Master Technical Blueprint (v3 — 2026 SOTA):** [docs/vesto_master_blueprint_v3.md](docs/vesto_master_blueprint_v3.md)
* **Implementation Plan & 10-PR Roadmap:** [tasks/plan.md](tasks/plan.md)
* **Granular 35-Task Tracker:** [tasks/todo.md](tasks/todo.md)

---

## Quickstart (Local Development)

```bash
# 1. Install dependencies (auto-provisions Python 3.12 via uv)
uv sync --all-extras

# 2. Copy environment template and configure API keys
cp .env.example .env

# 3. Start local Postgres / Qdrant / Redis (optional if using Neon / Qdrant Cloud / Upstash)
docker compose -f docker/docker-compose.yml up -d

# 4. Run quality gates
uv run ruff check .
uv run mypy src
uv run pytest
```

---

> **Disclaimer:** Các chỉ số định lượng và kịch bản kỹ thuật (Entry Zone, Stop-Loss, Target, R:R) được sinh từ mô hình toán học nhằm phục vụ nghiên cứu và quản trị rủi ro, không phải khuyến nghị mua/bán chứng khoán.
