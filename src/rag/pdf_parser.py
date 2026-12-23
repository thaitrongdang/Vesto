"""Dual-mode Vietnamese BCTC PDF parser (Digital table-preserving + Vision OCR fallback)."""

from __future__ import annotations

import asyncio
import base64
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pdfplumber
import pymupdf
import structlog

from src.rag.schemas import ParsedChunk, ParserEngine

logger = structlog.get_logger(__name__)

VisionOCRFn = Callable[[bytes, int], Awaitable[str]]

SECTION_HEADING_PATTERNS = (
    re.compile(r"(?i)^\s*(thuyết\s+minh|thuyet\s+minh)\s*(số\s*)?\d+[^\n]{0,120}"),
    re.compile(r"(?i)^\s*(báo\s+cáo|bao\s+cao|bảng\s+cân\s+đối|bang\s+can\s+doi)[^\n]{0,120}"),
    re.compile(r"^\s*[IVXLC]+\.\d*[\.\s]+[^\n]{4,120}"),
)

GEMINI_VISION_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def table_rows_to_markdown(rows: list[list[str | None]]) -> str:
    """Convert a 2D extracted PDF table matrix into clean GitHub-flavored Markdown."""
    cleaned_rows: list[list[str]] = []
    for row in rows:
        cleaned = [re.sub(r"\s+", " ", (cell or "")).strip().replace("|", "\\|") for cell in row]
        if any(cleaned):
            cleaned_rows.append(cleaned)
    if not cleaned_rows:
        return ""

    col_count = max(len(r) for r in cleaned_rows)
    padded = [r + [""] * (col_count - len(r)) for r in cleaned_rows]

    header = "| " + " | ".join(padded[0]) + " |"
    separator = "| " + " | ".join("---" for _ in range(col_count)) + " |"
    body = ["| " + " | ".join(row) + " |" for row in padded[1:]]
    return "\n".join([header, separator, *body])


def detect_section_title(text: str, *, fallback: str) -> str:
    """Detect Vietnamese BCTC heading lines such as 'Thuyết minh 18 - Vay và nợ'."""
    for line in text.splitlines():
        candidate = line.strip()
        if not candidate or len(candidate) < 4:
            continue
        for pattern in SECTION_HEADING_PATTERNS:
            if pattern.match(candidate):
                return candidate[:240]
    return fallback


def chunk_narrative_text(
    text: str,
    *,
    max_chars: int = 2400,
    overlap_chars: int = 320,
) -> list[str]:
    """Split narrative text along paragraph boundaries while preserving overlap."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buffer = ""

    for para in paragraphs:
        if len(buffer) + len(para) + 2 <= max_chars:
            buffer = f"{buffer}\n\n{para}".strip() if buffer else para
        else:
            if buffer:
                chunks.append(buffer)
                tail = buffer[-overlap_chars:] if overlap_chars > 0 else ""
                buffer = f"{tail}\n\n{para}".strip()
            else:
                # Single very long paragraph: hard slice with overlap
                step = max(1, max_chars - overlap_chars)
                for start in range(0, len(para), step):
                    chunks.append(para[start : start + max_chars].strip())
                buffer = ""
    if buffer:
        chunks.append(buffer)
    return chunks


class GeminiVisionOCRBackend:
    """Async Gemini Flash multimodal OCR backend for scanned Vietnamese red-stamp BCTC pages."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gemini-3.5-flash-lite",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=45.0)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __call__(self, image_bytes: bytes, page_number: int) -> str:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            f"Trích xuất chính xác 100% nội dung trang {page_number} của Báo cáo tài chính "
            "kiểm toán Việt Nam (giữ đúng dấu tiếng Việt, giữ nguyên mọi bảng số liệu dưới dạng "
            "Markdown Table chuẩn `| Cột | ... |`, không bịa hoặc làm tròn số)."
        )
        payload: dict[str, Any] = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/png", "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.0},
        }
        url = GEMINI_VISION_URL.format(model=self._model)
        response = await self._client.post(
            url,
            headers={"x-goog-api-key": self._api_key},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()


def _bbox_contains_word(
    word: dict[str, Any], table_bboxes: list[tuple[float, float, float, float]]
) -> bool:
    wx0, wtop, wx1, wbottom = (
        float(word["x0"]),
        float(word["top"]),
        float(word["x1"]),
        float(word["bottom"]),
    )
    cx = (wx0 + wx1) / 2.0
    cy = (wtop + wbottom) / 2.0
    return any(bx0 <= cx <= bx1 and by0 <= cy <= by1 for bx0, by0, bx1, by1 in table_bboxes)


def _extract_digital_page_sync(
    pdf_path: Path,
    page_index: int,
) -> tuple[str, list[tuple[list[list[str | None]], list[float]]], str]:
    """Extract raw text, structured tables+bboxes, and non-table narrative from one PDF page."""
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_index]
        full_text = page.extract_text() or ""
        found_tables = page.find_tables() or []

        tables_out: list[tuple[list[list[str | None]], list[float]]] = []
        raw_bboxes: list[tuple[float, float, float, float]] = []
        for tbl in found_tables:
            rows = tbl.extract()
            if not rows:
                continue
            bx0, by0, bx1, by1 = (float(c) for c in tbl.bbox)
            raw_bboxes.append((bx0, by0, bx1, by1))
            tables_out.append((rows, [round(bx0, 1), round(by0, 1), round(bx1, 1), round(by1, 1)]))

        if not raw_bboxes:
            narrative_text = full_text
        else:
            # Exclude characters inside detected table bounding boxes to prevent duplicate text
            def _outside_tables(obj: dict[str, Any]) -> bool:
                if "x0" not in obj or "top" not in obj:
                    return True
                return not _bbox_contains_word(obj, raw_bboxes)

            filtered_page = page.filter(_outside_tables)
            narrative_text = filtered_page.extract_text() or ""

        return full_text, tables_out, narrative_text


MAX_RASTER_DIM_PX = 2400


def _render_page_png_sync(pdf_path: Path, page_index: int, dpi: int = 180) -> bytes:
    with pymupdf.open(pdf_path) as doc:
        page = doc.load_page(page_index)
        # Guard against PDF MediaBox pixel-flood bombs on 512MB containers
        rect = page.rect
        max_side_pts = max(float(rect.width), float(rect.height), 1.0)
        safe_dpi = min(float(dpi), (MAX_RASTER_DIM_PX * 72.0) / max_side_pts)
        pix = page.get_pixmap(dpi=max(36, int(safe_dpi)))
        return bytes(pix.tobytes("png"))


def _get_pdf_page_count_sync(pdf_path: Path) -> int:
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    with pymupdf.open(pdf_path) as doc:
        return len(doc)


class DualModeVietnamesePDFParser:
    """Layout-aware Vietnamese BCTC parser with automatic Vision OCR routing for scanned pages."""

    def __init__(
        self,
        *,
        vision_ocr_fn: VisionOCRFn | None = None,
        vision_engine_name: ParserEngine = "gemini_vision",
        min_digital_text_chars: int = 40,
        narrative_max_chars: int = 2400,
        narrative_overlap_chars: int = 320,
    ) -> None:
        self._vision_ocr_fn = vision_ocr_fn
        self._vision_engine_name = vision_engine_name
        self._min_digital_text_chars = min_digital_text_chars
        self._narrative_max_chars = narrative_max_chars
        self._narrative_overlap_chars = narrative_overlap_chars

    async def parse_pdf(
        self,
        pdf_path: str | Path,
        *,
        ticker: str,
        company_name: str,
        fiscal_year: int,
        report_type: str = "AUDITED_ANNUAL",
        chunk_id_prefix: str = "",
    ) -> list[ParsedChunk]:
        """Parse every page into intact table chunks (with bbox) and narrative chunks."""
        path = Path(pdf_path)
        clean_ticker = ticker.strip().upper()
        id_prefix = f"{chunk_id_prefix.strip()}_" if chunk_id_prefix.strip() else ""
        page_count = await asyncio.to_thread(_get_pdf_page_count_sync, path)

        chunks: list[ParsedChunk] = []
        current_section = f"BCTC {clean_ticker} FY{fiscal_year}"

        for page_idx in range(page_count):
            page_num = page_idx + 1
            full_text, tables, narrative_text = await asyncio.to_thread(
                _extract_digital_page_sync, path, page_idx
            )

            # Route low-text scanned pages to Vision OCR fallback when configured
            if len(full_text.strip()) < self._min_digital_text_chars:
                if self._vision_ocr_fn is None:
                    logger.warning(
                        "scanned_page_skipped_no_ocr", ticker=clean_ticker, page=page_num
                    )
                    continue
                png_bytes = await asyncio.to_thread(_render_page_png_sync, path, page_idx)
                ocr_markdown = await self._vision_ocr_fn(png_bytes, page_num)
                if not ocr_markdown.strip():
                    continue
                current_section = detect_section_title(ocr_markdown, fallback=current_section)
                has_table = "| --- |" in ocr_markdown or "|---|" in ocr_markdown
                chunks.append(
                    ParsedChunk(
                        chunk_id=f"{id_prefix}{clean_ticker}_{fiscal_year}_P{page_num:03d}_OCR01",
                        ticker=clean_ticker,
                        company_name=company_name,
                        fiscal_year=fiscal_year,
                        report_type=report_type,
                        section_title=current_section,
                        page_number=page_num,
                        content_type="table" if has_table else "narrative",
                        parser_engine=self._vision_engine_name,
                        content_markdown=ocr_markdown.strip(),
                        bbox=None,
                    )
                )
                continue

            current_section = detect_section_title(full_text, fallback=current_section)

            # 1. Emit intact Markdown tables with Click-to-Verify bounding boxes
            for t_idx, (rows, bbox) in enumerate(tables, start=1):
                md_table = table_rows_to_markdown(rows)
                if not md_table:
                    continue
                chunks.append(
                    ParsedChunk(
                        chunk_id=f"{id_prefix}{clean_ticker}_{fiscal_year}_P{page_num:03d}_TBL{t_idx:02d}",
                        ticker=clean_ticker,
                        company_name=company_name,
                        fiscal_year=fiscal_year,
                        report_type=report_type,
                        section_title=current_section,
                        page_number=page_num,
                        content_type="table",
                        parser_engine="pdfplumber",
                        content_markdown=md_table,
                        bbox=bbox,
                    )
                )

            # 2. Emit narrative chunks outside table regions
            for n_idx, piece in enumerate(
                chunk_narrative_text(
                    narrative_text,
                    max_chars=self._narrative_max_chars,
                    overlap_chars=self._narrative_overlap_chars,
                ),
                start=1,
            ):
                chunks.append(
                    ParsedChunk(
                        chunk_id=f"{id_prefix}{clean_ticker}_{fiscal_year}_P{page_num:03d}_NAR{n_idx:02d}",
                        ticker=clean_ticker,
                        company_name=company_name,
                        fiscal_year=fiscal_year,
                        report_type=report_type,
                        section_title=current_section,
                        page_number=page_num,
                        content_type="narrative",
                        parser_engine="pdfplumber",
                        content_markdown=piece,
                        bbox=None,
                    )
                )

        return chunks
