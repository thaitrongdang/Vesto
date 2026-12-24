"""Unit tests for Forensic Semantic YoY BCTC Diff Engine (Task 18)."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import func, select

from src.core.database import DatabaseManager
from src.core.models import Base, FilingChunk, FilingDiff
from src.forensic.schemas import FilingChunkInput, YoYDiffSummaryItem
from src.forensic.yoy_diff import (
    ForensicYoYDiffEngine,
    GeminiDiffSummarizer,
    OpenAIDiffSummarizer,
)


async def _deterministic_embedder(texts: list[str]) -> list[list[float]]:
    """Topic-aligned 5-dim embeddings for deterministic cosine similarity testing."""
    vectors: list[list[float]] = []
    for text in texts:
        low = text.lower()
        vectors.append(
            [
                1.0 if ("phải thu" in low or "dự phòng" in low) else 0.0,
                1.0 if ("vay" in low or "ngân hàng" in low or "lãi suất" in low) else 0.0,
                1.0 if ("tài sản cố định" in low or "khấu hao" in low) else 0.0,
                1.0 if ("kiện tụng" in low or "tranh chấp" in low or "thuế" in low) else 0.0,
                0.05,  # tiny non-zero floor to keep vectors finite
            ]
        )
    return vectors


@pytest.mark.unit
async def test_yoy_diff_detects_new_risk_tone_shift_and_ignores_boilerplate() -> None:
    """Semantic cosine matcher separates NEW_RISK_ADDED, TONE_SHIFT, and unchanged boilerplate."""
    base_chunks = [
        FilingChunkInput(
            chunk_id="FPT_2024_P010_NAR01",
            ticker="FPT",
            fiscal_year=2024,
            page_number=10,
            section_title="Thuyết minh 04 - Chính sách khấu hao tài sản cố định",
            content_markdown=(
                "Tài sản cố định hữu hình được khấu hao theo phương pháp đường thẳng "
                "dựa trên thời gian hữu dụng ước tính theo Thông tư 45/2013/TT-BTC."
            ),
        ),
        FilingChunkInput(
            chunk_id="FPT_2024_P034_NAR02",
            ticker="FPT",
            fiscal_year=2024,
            page_number=34,
            section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
            content_markdown=(
                "Tổng dư nợ vay ngắn hạn ngân hàng tại 31/12/2024 là 10.500 tỷ VND, "
                "lãi suất thả nổi ổn định 4,5%/năm, không có tài sản thế chấp."
            ),
        ),
    ]

    compare_chunks = [
        # 1. Identical boilerplate -> MUST be ignored
        FilingChunkInput(
            chunk_id="FPT_2025_P010_NAR01",
            ticker="FPT",
            fiscal_year=2025,
            page_number=10,
            section_title="Thuyết minh 04 - Chính sách khấu hao tài sản cố định",
            content_markdown=(
                "Tài sản cố định hữu hình được khấu hao theo phương pháp đường thẳng "
                "dựa trên thời gian hữu dụng ước tính theo Thông tư 45/2013/TT-BTC."
            ),
        ),
        # 2. Same topic (vay ngân hàng + thêm dự phòng phải thu) -> moderate cosine -> TONE_SHIFT
        FilingChunkInput(
            chunk_id="FPT_2025_P035_NAR02",
            ticker="FPT",
            fiscal_year=2025,
            page_number=35,
            section_title="Thuyết minh 18 - Vay và nợ thuê tài chính",
            content_markdown=(
                "Tổng dư nợ vay ngân hàng tăng mạnh lên 16.800 tỷ VND với lãi suất 7,2%/năm, "
                "đồng thời phát sinh khoản phải thu và dự phòng bảo lãnh tín dụng mới."
            ),
        ),
        # 3. Brand-new litigation/tax dispute disclosure -> low cosine -> NEW_RISK_ADDED
        FilingChunkInput(
            chunk_id="FPT_2025_P052_NAR09",
            ticker="FPT",
            fiscal_year=2025,
            page_number=52,
            section_title="Thuyết minh 31 - Nợ tiềm tàng và tranh chấp thuế",
            content_markdown=(
                "Trong năm 2025, công ty con tại nước ngoài phát sinh tranh chấp thuế và "
                "vụ kiện tụng hành chính có giá trị rủi ro ước tính 420 tỷ VND."
            ),
        ),
    ]

    llm_calls = 0

    async def fake_summarizer(
        ticker: str,
        base_year: int,
        compare_year: int,
        candidates: list[dict[str, object]],
    ) -> list[YoYDiffSummaryItem]:
        nonlocal llm_calls
        llm_calls += 1
        assert ticker == "FPT"
        assert (base_year, compare_year) == (2024, 2025)
        return [
            YoYDiffSummaryItem(
                item_index=idx,
                severity="HIGH" if item["change_type"] == "NEW_RISK_ADDED" else "MEDIUM",
                investment_implication=f"Tác động kiểm toán cho mục {item['section_title']}.",
            )
            for idx, item in enumerate(candidates)
        ]

    engine = ForensicYoYDiffEngine(
        embed_fn=_deterministic_embedder,
        summarizer_fn=fake_summarizer,
    )
    report = await engine.compute_diff(
        ticker="fpt",
        base_year=2024,
        compare_year=2025,
        base_chunks=base_chunks,
        compare_chunks=compare_chunks,
    )

    assert report.ticker == "FPT"
    assert report.from_cache is False
    assert llm_calls == 1  # Strictly 1 batched structured LLM call!

    types_by_chunk = {item.compare_chunk_id: item for item in report.items}
    assert "FPT_2025_P010_NAR01" not in types_by_chunk  # Boilerplate filtered out
    assert types_by_chunk["FPT_2025_P052_NAR09"].change_type == "NEW_RISK_ADDED"
    assert types_by_chunk["FPT_2025_P052_NAR09"].old_text is None
    assert types_by_chunk["FPT_2025_P052_NAR09"].severity == "HIGH"
    assert types_by_chunk["FPT_2025_P035_NAR02"].change_type == "TONE_SHIFT"
    assert types_by_chunk["FPT_2025_P035_NAR02"].old_text is not None
    assert types_by_chunk["FPT_2025_P035_NAR02"].base_chunk_id == "FPT_2024_P034_NAR02"
    assert "Tác động kiểm toán" in types_by_chunk["FPT_2025_P035_NAR02"].investment_implication


@pytest.mark.unit
async def test_yoy_diff_caches_in_filing_diffs_and_skips_second_llm_call() -> None:
    """Second call for same (ticker, base_year, compare_year) serves from DB cache with 0 LLM calls."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with db.session() as session:
            session.add_all(
                [
                    FilingChunk(
                        chunk_id="HPG_2024_P020_NAR01",
                        ticker="HPG",
                        fiscal_year=2024,
                        report_type="AUDITED_ANNUAL",
                        section_title="Thuyết minh 12 - Vay ngân hàng",
                        page_number=20,
                        content_type="narrative",
                        parser_engine="pdfplumber",
                        context_prefix="<context>HPG FY2024</context>",
                        content_markdown="Dư nợ vay ngân hàng dài hạn 30.000 tỷ VND cho dự án Dung Quất 2.",
                        bbox=None,
                    ),
                    FilingChunk(
                        chunk_id="HPG_2025_P021_NAR01",
                        ticker="HPG",
                        fiscal_year=2025,
                        report_type="AUDITED_ANNUAL",
                        section_title="Thuyết minh 29 - Kiện tụng chống bán phá giá",
                        page_number=21,
                        content_type="narrative",
                        parser_engine="pdfplumber",
                        context_prefix="<context>HPG FY2025</context>",
                        content_markdown="Phát sinh vụ kiện tụng và tranh chấp thuế phòng vệ thương mại mới.",
                        bbox=None,
                    ),
                ]
            )

        embed_calls = 0
        llm_calls = 0

        async def counting_embed(texts: list[str]) -> list[list[float]]:
            nonlocal embed_calls
            embed_calls += 1
            return await _deterministic_embedder(texts)

        async def counting_llm(
            ticker: str,
            base_year: int,
            compare_year: int,
            candidates: list[dict[str, object]],
        ) -> list[YoYDiffSummaryItem]:
            nonlocal llm_calls
            llm_calls += 1
            return [
                YoYDiffSummaryItem(
                    item_index=i,
                    severity="HIGH",
                    investment_implication="Rủi ro phòng vệ thương mại mới cần theo dõi biên LNG.",
                )
                for i in range(len(candidates))
            ]

        engine = ForensicYoYDiffEngine(
            db=db,
            embed_fn=counting_embed,
            summarizer_fn=counting_llm,
        )

        # First run: computes from DB filing_chunks and writes cache to filing_diffs
        first = await engine.get_or_compute_diff(ticker="HPG", base_year=2024, compare_year=2025)
        assert first.from_cache is False
        assert len(first.items) >= 1
        assert embed_calls >= 1
        assert llm_calls == 1

        # Second run: MUST hit cache -> 0 additional embed or LLM calls, preserving real chunk counts
        prev_embed_calls = embed_calls
        second = await engine.get_or_compute_diff(ticker="HPG", base_year=2024, compare_year=2025)
        assert second.from_cache is True
        assert second.total_base_chunks == 1
        assert second.total_compare_chunks == 1
        assert len(second.items) == len(first.items)
        assert embed_calls == prev_embed_calls
        assert llm_calls == 1

        async with db.session() as session:
            row_count = (await session.execute(select(func.count(FilingDiff.id)))).scalar_one()
        assert row_count == 1
    finally:
        await db.dispose()


@pytest.mark.unit
async def test_yoy_diff_degrades_gracefully_when_llm_fails_and_validates_years() -> None:
    """Engine falls back cleanly on LLM failure and rejects invalid base_year >= compare_year."""

    async def broken_llm(
        ticker: str,
        base_year: int,
        compare_year: int,
        candidates: list[dict[str, object]],
    ) -> list[YoYDiffSummaryItem]:
        raise RuntimeError("Upstream LLM timeout")

    engine = ForensicYoYDiffEngine(
        embed_fn=_deterministic_embedder,
        summarizer_fn=broken_llm,
    )

    with pytest.raises(ValueError, match="compare_year"):
        await engine.compute_diff(
            ticker="FPT",
            base_year=2025,
            compare_year=2025,
            base_chunks=[],
            compare_chunks=[],
        )

    report = await engine.compute_diff(
        ticker="MWG",
        base_year=2024,
        compare_year=2025,
        base_chunks=[],
        compare_chunks=[
            FilingChunkInput(
                chunk_id="MWG_2025_P040_NAR01",
                ticker="MWG",
                fiscal_year=2025,
                page_number=40,
                section_title="Thuyết minh 22 - Dự phòng giảm giá hàng tồn kho",
                content_markdown="Dự phòng giảm giá hàng tồn kho tăng mạnh do tái cơ cấu chuỗi.",
            )
        ],
    )
    assert len(report.items) == 1
    assert report.items[0].change_type == "NEW_RISK_ADDED"
    assert report.items[0].investment_implication  # Deterministic Vietnamese fallback populated


@pytest.mark.unit
async def test_yoy_diff_offline_sparse_fallback_detects_removed_risk_and_http_summarizers() -> None:
    """Offline sparse cosine fallback flags RISK_REMOVED and HTTP summarizers parse JSON cleanly."""
    engine = ForensicYoYDiffEngine(embed_fn=None, summarizer_fn=None)
    report = await engine.compute_diff(
        ticker="PNJ",
        base_year=2024,
        compare_year=2025,
        base_chunks=[
            FilingChunkInput(
                chunk_id="PNJ_2024_P041_NAR01",
                ticker="PNJ",
                fiscal_year=2024,
                page_number=41,
                section_title="Thuyết minh 30 - Kiện tụng và bảo lãnh nợ tiềm tàng",
                content_markdown="Công ty đang theo đuổi vụ kiện tụng tranh chấp hợp đồng thuê mặt bằng.",
            )
        ],
        compare_chunks=[
            FilingChunkInput(
                chunk_id="PNJ_2025_P012_NAR01",
                ticker="PNJ",
                fiscal_year=2025,
                page_number=12,
                section_title="Thuyết minh 08 - Doanh thu bán lẻ trang sức",
                content_markdown="Doanh thu bán lẻ vàng 24K và trang sức tăng trưởng ổn định trên toàn quốc.",
            )
        ],
    )
    change_types = {item.change_type for item in report.items}
    assert "NEW_RISK_ADDED" in change_types
    assert "RISK_REMOVED" in change_types

    def openai_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"items": [{"item_index": 0, "severity": "HIGH", '
                                '"investment_implication": "Cần theo dõi khoản nợ mới."}]}'
                            )
                        }
                    }
                ]
            },
        )

    def gemini_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        '{"items": [{"item_index": 0, "severity": "LOW", '
                                        '"investment_implication": "Biến động không trọng yếu."}]}'
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(openai_handler)) as client:
        oa = OpenAIDiffSummarizer(api_key="test-key", client=client)
        oa_items = await oa("PNJ", 2024, 2025, [{"item_index": 0}])
        assert oa_items[0].severity == "HIGH"

    async with httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler)) as client:
        gm = GeminiDiffSummarizer(api_key="test-key", client=client)
        gm_items = await gm("PNJ", 2024, 2025, [{"item_index": 0}])
        assert gm_items[0].severity == "LOW"


@pytest.mark.unit
async def test_yoy_diff_detects_quantitative_table_shift_despite_high_embedding_similarity() -> (
    None
):
    """Financial statement tables with materially changed YoY numbers trigger TONE_SHIFT even at high cosine."""

    async def near_identical_embedder(texts: list[str]) -> list[list[float]]:
        return [[0.99, 0.01] if "doanh thu" in t.lower() else [0.01, 0.99] for t in texts]

    engine = ForensicYoYDiffEngine(embed_fn=near_identical_embedder, summarizer_fn=None)
    report = await engine.compute_diff(
        ticker="FPT",
        base_year=2024,
        compare_year=2025,
        base_chunks=[
            FilingChunkInput(
                chunk_id="FPT_2024_P007_TBL01",
                ticker="FPT",
                fiscal_year=2024,
                page_number=7,
                section_title="Báo cáo kết quả hoạt động kinh doanh hợp nhất FY2024",
                content_type="table",
                content_markdown=(
                    "| Chỉ tiêu (tỷ VND) | FY2024 |\n"
                    "| --- | --- |\n"
                    "| Doanh thu thuần | 62,849.00 |\n"
                    "| Lợi nhuận sau thuế | 9,427.00 |\n"
                    "| ROE | 28.72% |"
                ),
            ),
            FilingChunkInput(
                chunk_id="FPT_2024_P005_TBL01",
                ticker="FPT",
                fiscal_year=2024,
                page_number=5,
                section_title="Bảng cân đối kế toán hợp nhất FY2024",
                content_type="table",
                content_markdown="| Khoản mục | 31/12/2024 |\n| --- | --- |\n| Vốn điều lệ | 14,710.69 |",
            ),
        ],
        compare_chunks=[
            FilingChunkInput(
                chunk_id="FPT_2025_P007_TBL01",
                ticker="FPT",
                fiscal_year=2025,
                page_number=7,
                section_title="Báo cáo kết quả hoạt động kinh doanh hợp nhất FY2025",
                content_type="table",
                content_markdown=(
                    "| Chỉ tiêu (tỷ VND) | FY2025 |\n"
                    "| --- | --- |\n"
                    "| Doanh thu thuần | 70,113.00 |\n"
                    "| Lợi nhuận sau thuế | 11,226.00 |\n"
                    "| ROE | 28.27% |"
                ),
            ),
            # Identical table must still be filtered out as boilerplate
            FilingChunkInput(
                chunk_id="FPT_2025_P005_TBL01",
                ticker="FPT",
                fiscal_year=2025,
                page_number=5,
                section_title="Bảng cân đối kế toán hợp nhất FY2025",
                content_type="table",
                content_markdown="| Khoản mục | 31/12/2024 |\n| --- | --- |\n| Vốn điều lệ | 14,710.69 |",
            ),
        ],
    )

    assert len(report.items) == 1
    assert report.items[0].change_type == "TONE_SHIFT"
    assert report.items[0].base_chunk_id == "FPT_2024_P007_TBL01"
    assert report.items[0].compare_chunk_id == "FPT_2025_P007_TBL01"
