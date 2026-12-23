"""Click-to-Verify BCTC chunk lookup and hardened BYOD PDF upload endpoints."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import httpx
import pymupdf
import structlog
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi import Path as PathParam
from pydantic import BaseModel
from sqlalchemy import select

from src.api.dependencies import AppContainer, AuthDep, ContainerDep, RateLimitDep
from src.api.schemas import TICKER_PATH_PATTERN
from src.core.models import FilingChunk
from src.rag import (
    DualModeVietnamesePDFParser,
    GeminiContextLLM,
    GeminiVisionOCRBackend,
    OpenAIContextLLM,
    OpenAIEmbeddingClient,
    QdrantHybridStore,
    VietnameseContextualEnricher,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["documents"])

MAX_PDF_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB hard ceiling
MAX_PDF_PAGES = 150
UPLOAD_STREAM_CHUNK_BYTES = 64 * 1024  # 64 KiB streaming read window
PDF_MAGIC_HEADER = b"%PDF-"
CHUNK_ID_PATTERN = r"^[A-Za-z0-9_.\-]{1,120}$"
_UNSAFE_COMPANY_CHARS_RE = re.compile(r"[\r\n\t<>]")

ReportTypeParam = Literal["AUDITED_ANNUAL", "QUARTERLY_BCTC", "SEMI_ANNUAL"]

_INGEST_SEMAPHORE = asyncio.Semaphore(2)


class FilingChunkResponse(BaseModel):
    chunk_id: str
    ticker: str
    fiscal_year: int
    report_type: str
    section_title: str
    page_number: int
    content_type: str
    parser_engine: str
    context_prefix: str
    content_markdown: str
    bbox: list[float] | None = None


class DocumentIngestAcceptedResponse(BaseModel):
    status: Literal["accepted"] = "accepted"
    ticker: str
    fiscal_year: int
    report_type: ReportTypeParam
    size_bytes: int
    sha256: str
    page_count: int


@router.get(
    "/filings/{ticker}/{year}/chunk/{chunk_id}",
    response_model=FilingChunkResponse,
)
async def get_filing_chunk_for_click_to_verify(
    container: ContainerDep,
    ticker: Annotated[str, PathParam(pattern=TICKER_PATH_PATTERN)],
    year: Annotated[int, PathParam(ge=2015, le=2035)],
    chunk_id: Annotated[str, PathParam(pattern=CHUNK_ID_PATTERN)],
) -> FilingChunkResponse:
    """Fetch exact verified BCTC Markdown chunk & PDF bbox scoped strictly to (ticker, year, chunk_id)."""
    clean_ticker = ticker.strip().upper()
    async with container.db.session() as session:
        row = (
            await session.execute(
                select(FilingChunk).where(
                    FilingChunk.chunk_id == chunk_id,
                    FilingChunk.ticker == clean_ticker,
                    FilingChunk.fiscal_year == year,
                )
            )
        ).scalar_one_or_none()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Chunk '{chunk_id}' was not found for {clean_ticker} FY{year}.",
        )

    return FilingChunkResponse(
        chunk_id=row.chunk_id,
        ticker=row.ticker,
        fiscal_year=row.fiscal_year,
        report_type=row.report_type,
        section_title=row.section_title,
        page_number=row.page_number,
        content_type=row.content_type,
        parser_engine=row.parser_engine,
        context_prefix=row.context_prefix,
        content_markdown=row.content_markdown,
        bbox=row.bbox,
    )


def _validate_pdf_structure_sync(path: Path) -> int:
    """Open uploaded PDF with PyMuPDF to verify structure, non-encryption, and page count cap."""
    try:
        with pymupdf.open(path) as doc:
            if doc.is_encrypted:
                raise ValueError("Encrypted or password-protected PDF files are not supported.")
            pages = len(doc)
            if pages <= 0:
                raise ValueError("PDF file contains no readable pages.")
            if pages > MAX_PDF_PAGES:
                raise ValueError(
                    f"PDF exceeds maximum allowed page count ({pages} > {MAX_PDF_PAGES})."
                )
            return pages
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Uploaded file is not a valid readable PDF document.") from exc


async def _default_ingest_pdf(
    container: AppContainer,
    *,
    pdf_path: Path,
    ticker: str,
    company_name: str,
    fiscal_year: int,
    report_type: str,
    byod_prefix: str,
) -> int:
    settings = container.settings
    if settings.openai_api_key is None or container.qdrant is None:
        logger.warning("byod_ingest_skipped_unconfigured", ticker=ticker, year=fiscal_year)
        return 0

    async with httpx.AsyncClient(timeout=45.0) as http_client:
        vision_ocr = (
            GeminiVisionOCRBackend(settings.gemini_api_key.get_secret_value(), client=http_client)
            if settings.gemini_api_key
            else None
        )
        parser = DualModeVietnamesePDFParser(vision_ocr_fn=vision_ocr)
        raw_chunks = await parser.parse_pdf(
            pdf_path,
            ticker=ticker,
            company_name=company_name,
            fiscal_year=fiscal_year,
            report_type=report_type,
            chunk_id_prefix=byod_prefix,
        )
        if not raw_chunks:
            return 0

        context_llm = (
            GeminiContextLLM(settings.gemini_api_key.get_secret_value(), client=http_client)
            if settings.gemini_api_key
            else OpenAIContextLLM(settings.openai_api_key.get_secret_value(), client=http_client)
        )
        enricher = VietnameseContextualEnricher(llm_fn=context_llm)
        enriched = await enricher.enrich_chunks(raw_chunks)

        embedder = OpenAIEmbeddingClient(
            api_key=settings.openai_api_key.get_secret_value(),
            model=settings.embedding_model,
            client=http_client,
        )
        vectors = await embedder([c.contextualized_text for c in enriched])

    store = QdrantHybridStore(client=container.qdrant, db=container.db)
    await store.ensure_collection()
    return await store.upsert_chunks(enriched, vectors)


async def _run_background_ingest_and_cleanup(
    container: AppContainer,
    *,
    temp_path: Path,
    ticker: str,
    company_name: str,
    fiscal_year: int,
    report_type: str,
    byod_prefix: str,
) -> None:
    try:
        async with _INGEST_SEMAPHORE:
            if container.ingest_handler is not None:
                indexed = await container.ingest_handler(
                    temp_path, ticker, company_name, fiscal_year, report_type
                )
            else:
                indexed = await _default_ingest_pdf(
                    container,
                    pdf_path=temp_path,
                    ticker=ticker,
                    company_name=company_name,
                    fiscal_year=fiscal_year,
                    report_type=report_type,
                    byod_prefix=byod_prefix,
                )
            logger.info(
                "byod_pdf_ingest_completed",
                ticker=ticker,
                fiscal_year=fiscal_year,
                indexed_chunks=indexed,
            )
    except Exception:
        logger.error(
            "byod_pdf_ingest_failed",
            ticker=ticker,
            fiscal_year=fiscal_year,
            exc_info=True,
        )
    finally:
        await asyncio.to_thread(_safe_unlink, temp_path)


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("temp_upload_cleanup_failed", path_name=path.name, exc_info=True)


def _create_isolated_temp_pdf() -> tuple[int, Path]:
    fd, raw_path = tempfile.mkstemp(prefix="vesto_upload_", suffix=".pdf")
    return fd, Path(raw_path)


@router.post(
    "/ingest/document",
    response_model=DocumentIngestAcceptedResponse,
    status_code=202,
)
async def ingest_byod_pdf_document(
    background_tasks: BackgroundTasks,
    container: ContainerDep,
    _auth: AuthDep,
    _rl: RateLimitDep,
    ticker: Annotated[str, Form(pattern=TICKER_PATH_PATTERN)],
    company_name: Annotated[str, Form(min_length=1, max_length=200)],
    fiscal_year: Annotated[int, Form(ge=2015, le=2035)],
    file: Annotated[UploadFile, File()],
    report_type: Annotated[ReportTypeParam, Form()] = "AUDITED_ANNUAL",
) -> DocumentIngestAcceptedResponse:
    """Validate and queue a user-uploaded Vietnamese BCTC PDF (%PDF-, structure, <=150p, <=25 MiB)."""
    clean_ticker = ticker.strip().upper()
    clean_company = _UNSAFE_COMPANY_CHARS_RE.sub(" ", company_name).strip()
    if not clean_company:
        raise HTTPException(status_code=422, detail="company_name must contain valid text.")

    temp_path: Path | None = None
    hasher = hashlib.sha256()
    total_bytes = 0
    header_buf = bytearray()
    header_checked = False
    tail_window = b""
    keep_temp = False

    try:
        fd, temp_path = await asyncio.to_thread(_create_isolated_temp_pdf)
        with os.fdopen(fd, "wb") as handle:
            while True:
                chunk = await file.read(UPLOAD_STREAM_CHUNK_BYTES)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > MAX_PDF_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Uploaded PDF exceeds the maximum allowed size of "
                            f"{MAX_PDF_UPLOAD_BYTES // (1024 * 1024)} MB."
                        ),
                    )

                if not header_checked:
                    header_buf.extend(chunk[: len(PDF_MAGIC_HEADER) - len(header_buf)])
                    if len(header_buf) >= len(PDF_MAGIC_HEADER):
                        if bytes(header_buf) != PDF_MAGIC_HEADER:
                            raise HTTPException(
                                status_code=400,
                                detail="Invalid file format: uploaded file must begin with valid PDF magic bytes (%PDF-).",
                            )
                        header_checked = True

                hasher.update(chunk)
                tail_window = (tail_window + chunk)[-1024:]
                await asyncio.to_thread(handle.write, chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        if not header_checked:
            raise HTTPException(
                status_code=400,
                detail="Invalid file format: uploaded file must begin with valid PDF magic bytes (%PDF-).",
            )
        if b"%%EOF" not in tail_window:
            raise HTTPException(
                status_code=400,
                detail="Invalid or truncated PDF file: missing %%EOF trailer marker.",
            )

        try:
            page_count = await asyncio.to_thread(_validate_pdf_structure_sync, temp_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        keep_temp = True
    finally:
        await file.close()
        if not keep_temp and temp_path is not None:
            await asyncio.to_thread(_safe_unlink, temp_path)

    digest = hasher.hexdigest()
    # Namespace BYOD chunk IDs with sha256 prefix so user uploads can never overwrite official filings
    byod_prefix = f"byod_{digest[:10]}"
    assert temp_path is not None
    background_tasks.add_task(
        _run_background_ingest_and_cleanup,
        container,
        temp_path=temp_path,
        ticker=clean_ticker,
        company_name=clean_company,
        fiscal_year=fiscal_year,
        report_type=report_type,
        byod_prefix=byod_prefix,
    )

    return DocumentIngestAcceptedResponse(
        status="accepted",
        ticker=clean_ticker,
        fiscal_year=fiscal_year,
        report_type=report_type,
        size_bytes=total_bytes,
        sha256=digest,
        page_count=page_count,
    )
