"""Unit tests for Anthropic-style Vietnamese Contextual Retrieval chunk enricher."""

from __future__ import annotations

import pytest

from src.rag.contextualizer import (
    VietnameseContextualEnricher,
    build_deterministic_context_prefix,
)
from src.rag.schemas import ParsedChunk


def _sample_chunks() -> list[ParsedChunk]:
    return [
        ParsedChunk(
            chunk_id="FPT_2025_P034_TBL01",
            ticker="FPT",
            company_name="CTCP FPT",
            fiscal_year=2025,
            section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
            page_number=34,
            content_type="table",
            content_markdown="| Khoản mục | 2025 |\n|---|---|\n| Vay ngắn hạn | 14.210 |",
        ),
        ParsedChunk(
            chunk_id="FPT_2025_P034_NAR01",
            ticker="FPT",
            company_name="CTCP FPT",
            fiscal_year=2025,
            section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
            page_number=34,
            content_type="narrative",
            content_markdown="Các khoản vay ngắn hạn bằng VND và JPY có lãi suất thả nổi.",
        ),
    ]


@pytest.mark.unit
def test_deterministic_context_prefix_includes_metadata_and_tags() -> None:
    """Fallback metadata prefix wraps ticker, company, year, section, and page cleanly."""
    chunk = _sample_chunks()[0]
    prefix = build_deterministic_context_prefix(chunk)
    assert prefix.startswith("<context>") and prefix.endswith("</context>")
    assert "FPT" in prefix
    assert "2025" in prefix
    assert "Trang 34" in prefix
    assert "Thuyết minh 18" in prefix


@pytest.mark.unit
async def test_contextual_enricher_calls_llm_in_parallel_and_wraps_context_tags() -> None:
    """Async batch enricher invokes LLM generator and preserves exact chunk count and order."""
    calls: list[str] = []

    async def fake_llm(prompt: str) -> str:
        calls.append(prompt)
        return "Trích từ BCTC hợp nhất kiểm toán năm 2025 của CTCP FPT (Trang 34), chi tiết vay ngắn hạn."

    enricher = VietnameseContextualEnricher(llm_fn=fake_llm, max_concurrency=2)
    enriched = await enricher.enrich_chunks(_sample_chunks())

    assert len(calls) == 2
    assert len(enriched) == 2
    assert enriched[0].context_prefix.startswith("<context>")
    assert "CTCP FPT" in enriched[0].context_prefix
    assert enriched[0].contextualized_text.startswith("<context>")
    assert "| Vay ngắn hạn | 14.210 |" in enriched[0].contextualized_text


@pytest.mark.unit
async def test_contextual_enricher_falls_back_gracefully_on_llm_error() -> None:
    """If the LLM API fails, enricher falls back cleanly to deterministic Vietnamese context."""

    async def failing_llm(_: str) -> str:
        raise RuntimeError("Rate limit exceeded")

    enricher = VietnameseContextualEnricher(llm_fn=failing_llm)
    enriched = await enricher.enrich_chunks(_sample_chunks())

    assert len(enriched) == 2
    assert all(c.context_prefix.startswith("<context>") for c in enriched)
    assert all("FPT" in c.context_prefix for c in enriched)
