"""Unit tests for Vesto's Dual-Mode Vietnamese BCTC PDF parser (Digital + Vision OCR fallback)."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from src.rag.pdf_parser import DualModeVietnamesePDFParser, table_rows_to_markdown


def _create_digital_bctc_pdf(pdf_path: Path) -> None:
    """Create a real digital PDF containing a gridded financial table and narrative text."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    # Section heading
    page.insert_text((50, 60), "Thuyet minh 18 - Vay va no thue tai chinh", fontsize=13)

    # Draw a crisp 3x3 gridded financial table with explicit lines so pdfplumber detects exact bbox
    x_cols = [50, 260, 390, 520]
    y_rows = [90, 120, 150, 180]
    for y in y_rows:
        page.draw_line((x_cols[0], y), (x_cols[-1], y))
    for x in x_cols:
        page.draw_line((x, y_rows[0]), (x, y_rows[-1]))

    grid_text = [
        ["Khoan muc", "FY2024", "FY2025"],
        ["Vay ngan han", "13150", "14210"],
        ["Tien gui ky han", "24380", "26450"],
    ]
    for r_idx, row in enumerate(grid_text):
        for c_idx, cell in enumerate(row):
            page.insert_text((x_cols[c_idx] + 8, y_rows[r_idx] + 20), cell, fontsize=10)

    # Narrative paragraph below the table
    page.insert_text(
        (50, 230),
        "Cac khoan vay ngan han bang VND va ngoai te co lai suat tha noi tu 3.6% den 5.1% mot nam.",
        fontsize=10,
    )
    doc.save(pdf_path)
    doc.close()


def _create_scanned_image_only_pdf(pdf_path: Path) -> None:
    """Create a PDF page with zero embedded text (simulating a scanned red-stamp audit page)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # Draw a rectangle without any text layer
    page.draw_rect(pymupdf.Rect(60, 60, 500, 300), color=(0.8, 0.1, 0.1))
    doc.save(pdf_path)
    doc.close()


@pytest.mark.unit
def test_table_rows_to_markdown_formats_clean_table() -> None:
    """Raw 2D table matrices format into valid GitHub-flavored Markdown tables."""
    md = table_rows_to_markdown(
        [
            ["Khoản mục", "2024", "2025"],
            ["Doanh thu thuần", "62.849", "70.112"],
        ]
    )
    assert "| Khoản mục | 2024 | 2025 |" in md
    assert "| --- | --- | --- |" in md
    assert "| Doanh thu thuần | 62.849 | 70.112 |" in md


@pytest.mark.unit
async def test_digital_pdf_preserves_intact_markdown_table_bbox_and_narrative(
    tmp_path: Path,
) -> None:
    """Digital PDF extracts intact table chunk with bbox + separate narrative chunk."""
    pdf_path = tmp_path / "FPT_FY2025.pdf"
    _create_digital_bctc_pdf(pdf_path)

    parser = DualModeVietnamesePDFParser()
    chunks = await parser.parse_pdf(
        pdf_path,
        ticker="FPT",
        company_name="CTCP FPT",
        fiscal_year=2025,
    )

    table_chunks = [c for c in chunks if c.content_type == "table"]
    narrative_chunks = [c for c in chunks if c.content_type == "narrative"]

    assert len(table_chunks) == 1
    tbl = table_chunks[0]
    assert tbl.ticker == "FPT"
    assert tbl.fiscal_year == 2025
    assert tbl.page_number == 1
    assert tbl.parser_engine == "pdfplumber"
    assert tbl.bbox is not None and len(tbl.bbox) == 4
    assert "14210" in tbl.content_markdown
    assert "| Khoan muc | FY2024 | FY2025 |" in tbl.content_markdown
    assert "Thuyet minh 18" in tbl.section_title

    assert len(narrative_chunks) >= 1
    assert any("lai suat tha noi" in c.content_markdown for c in narrative_chunks)


@pytest.mark.unit
async def test_scanned_pdf_routes_low_text_page_to_vision_ocr_fallback(tmp_path: Path) -> None:
    """Pages with insufficient text density automatically trigger the Vision OCR fallback."""
    pdf_path = tmp_path / "SCANNED_BCTC.pdf"
    _create_scanned_image_only_pdf(pdf_path)

    captured_pages: list[int] = []

    async def fake_vision_ocr(image_bytes: bytes, page_number: int) -> str:
        assert len(image_bytes) > 100
        captured_pages.append(page_number)
        return (
            "Thuyết minh 12 - Xây dựng cơ bản dở dang\n\n"
            "| Dự án | FY2025 |\n| --- | --- |\n| Dung Quất 2 | 64.300 |"
        )

    parser = DualModeVietnamesePDFParser(
        vision_ocr_fn=fake_vision_ocr,
        vision_engine_name="gemini_vision",
    )
    chunks = await parser.parse_pdf(
        pdf_path,
        ticker="HPG",
        company_name="Tập đoàn Hòa Phát",
        fiscal_year=2025,
    )

    assert captured_pages == [1]
    assert len(chunks) >= 1
    assert all(c.parser_engine == "gemini_vision" for c in chunks)
    assert any("64.300" in c.content_markdown for c in chunks)
