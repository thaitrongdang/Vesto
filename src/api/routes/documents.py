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
from src.core.models import (
    Company,
    FilingChunk,
    FinancialSnapshot,
    NewsArticle,
    OHLCVDaily,
)
from src.data_sync.schemas import OHLCVBar
from src.quant_ta.engine import run_technical_analysis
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


SYSTEM_ENGINE_CITATIONS = frozenset({"FA_VAS", "TA_POLARS", "NEWS_FEED"})


async def _resolve_deterministic_engine_proof(
    container: AppContainer,
    *,
    ticker: str,
    year: int,
    chunk_id: str,
) -> FilingChunkResponse:
    """Build live deterministic audit proof for FA_VAS, TA_POLARS, or NEWS_FEED citations."""
    if chunk_id == "FA_VAS":
        async with container.db.session() as session:
            company = await session.get(Company, ticker)
            snap = (
                await session.execute(
                    select(FinancialSnapshot)
                    .where(
                        FinancialSnapshot.ticker == ticker,
                        FinancialSnapshot.fiscal_year == year,
                        FinancialSnapshot.fiscal_period == "FY",
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if snap is None:
                snap = (
                    await session.execute(
                        select(FinancialSnapshot)
                        .where(
                            FinancialSnapshot.ticker == ticker,
                            FinancialSnapshot.fiscal_period == "FY",
                        )
                        .order_by(FinancialSnapshot.fiscal_year.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()

        if snap is None:
            raise HTTPException(
                status_code=404,
                detail=f"No VAS financial snapshot found for {ticker} FY{year}.",
            )

        ratios = snap.computed_ratios if isinstance(snap.computed_ratios, dict) else {}
        raw_vas = snap.raw_vas_statements if isinstance(snap.raw_vas_statements, dict) else {}
        flags = snap.red_flags if isinstance(snap.red_flags, list) else []

        def _fmt_pct(v: object) -> str:
            return f"{float(v) * 100:.2f}%" if isinstance(v, int | float) else "—"

        def _fmt_num(v: object, suffix: str = "") -> str:
            return f"{float(v):,.2f}{suffix}" if isinstance(v, int | float) else "—"

        lines = [
            f"| Chỉ tiêu chuẩn VAS TT200 ({ticker}) | FY{snap.fiscal_year} |",
            "| --- | --- |",
            f"| Doanh thu thuần | {_fmt_num(raw_vas.get('revenue'), ' tỷ VND')} |",
            f"| Lợi nhuận gộp | {_fmt_num(raw_vas.get('gross_profit'), ' tỷ VND')} |",
            f"| Lợi nhuận sau thuế | {_fmt_num(raw_vas.get('net_income'), ' tỷ VND')} |",
            f"| Biên lợi nhuận gộp | {_fmt_pct(ratios.get('gross_margin'))} |",
            f"| Biên lợi nhuận ròng | {_fmt_pct(ratios.get('net_profit_margin'))} |",
            f"| ROE / ROA | {_fmt_pct(ratios.get('roe'))} / {_fmt_pct(ratios.get('roa'))} |",
            f"| Nợ vay / VCSH (D/E) | {_fmt_num(ratios.get('debt_to_equity'), 'x')} |",
            f"| Khả năng trả lãi (EBIT/Lãi vay) | {_fmt_num(ratios.get('interest_coverage'), 'x')} |",
            f"| Dòng tiền tự do (FCF) | {_fmt_num(ratios.get('free_cash_flow'), ' tỷ VND')} |",
            f"| Chuyển đổi FCF / LNST | {_fmt_pct(ratios.get('fcf_conversion'))} |",
        ]
        if flags:
            lines.append("")
            lines.append("**Cờ đỏ kiểm toán tự động (VAS Red Flags):**")
            for f in flags:
                if isinstance(f, dict):
                    lines.append(
                        f"- `[{f.get('severity', 'INFO')}]` {f.get('code', '')}: {f.get('message', '')}"
                    )

        return FilingChunkResponse(
            chunk_id="FA_VAS",
            ticker=ticker,
            fiscal_year=snap.fiscal_year,
            report_type="DETERMINISTIC_VAS_ENGINE",
            section_title=f"Chứng cứ Định lượng VAS TT200 — {company.name if company else ticker}",
            page_number=0,
            content_type="deterministic_engine",
            parser_engine="vesto_vas_quant_engine",
            context_prefix=(
                f"[{ticker} | FY{snap.fiscal_year} | Nguồn: {snap.source}] "
                "100% tỷ số tài chính tính toán xác định bằng Python (Zero LLM Math), kiểm toán bởi Stage 1 Verifier."
            ),
            content_markdown="\n".join(lines),
            bbox=None,
        )

    if chunk_id == "TA_POLARS":
        async with container.db.session() as session:
            ohlcv_desc = (
                (
                    await session.execute(
                        select(OHLCVDaily)
                        .where(OHLCVDaily.ticker == ticker)
                        .order_by(OHLCVDaily.trade_date.desc())
                        .limit(400)
                    )
                )
                .scalars()
                .all()
            )
        ohlcv_rows = list(reversed(ohlcv_desc))
        if len(ohlcv_rows) < 60:
            raise HTTPException(
                status_code=404,
                detail=f"Insufficient OHLCV history to build TA proof for {ticker}.",
            )
        bars = [
            OHLCVBar(
                ticker=r.ticker,
                trade_date=r.trade_date,
                open=r.open,
                high=r.high,
                low=r.low,
                close=r.close,
                volume=r.volume,
            )
            for r in ohlcv_rows
        ]
        ta = await asyncio.to_thread(run_technical_analysis, ticker, bars)
        s = ta.trade_setup
        md = "\n".join(
            [
                f"| Thông số Kỹ thuật Polars ({ticker}) | Giá trị ({ta.as_of_date}) |",
                "| --- | --- |",
                f"| Chu kỳ Tuần (Stan Weinstein) | `{ta.cycle.weekly_stage}` |",
                f"| Cấu trúc thị trường | `{ta.cycle.market_structure}` |",
                f"| Vị thế giá vs Mây Kumo | `{ta.ichimoku.price_vs_kumo}` ({ta.ichimoku.current_kumo_color}) |",
                f"| Vùng Entry tham chiếu | {s.entry_low:.2f} – {s.entry_high:.2f} |",
                f"| Mốc Stop-Loss (ATR {s.atr_14:.2f}) | {s.stop_loss:.2f} |",
                f"| Mục tiêu TP1 / TP2 | {s.target_1:.2f} / {s.target_2:.2f} |",
                f"| Tỷ lệ Risk : Reward | 1 : {s.risk_reward_ratio:.2f} |",
                f"| Hợp lưu FA × TA | `{ta.confluence_rating}` |",
            ]
        )
        return FilingChunkResponse(
            chunk_id="TA_POLARS",
            ticker=ticker,
            fiscal_year=year,
            report_type="DETERMINISTIC_TA_ENGINE",
            section_title=f"Chứng cứ Định lượng Kỹ thuật Polars — {ticker}",
            page_number=0,
            content_type="deterministic_engine",
            parser_engine="vesto_polars_ta_engine",
            context_prefix=(
                f"[{ticker} | As of {ta.as_of_date}] "
                "Chu kỳ Weinstein, Ichimoku (9/26/52), VSA & ATR(14) tính toán 100% xác định từ Polars."
            ),
            content_markdown=md,
            bbox=None,
        )

    # NEWS_FEED
    async with container.db.session() as session:
        rows = (
            (
                await session.execute(
                    select(NewsArticle)
                    .where(NewsArticle.ticker == ticker)
                    .order_by(NewsArticle.published_at.desc())
                    .limit(8)
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            rows = (
                (
                    await session.execute(
                        select(NewsArticle).order_by(NewsArticle.published_at.desc()).limit(8)
                    )
                )
                .scalars()
                .all()
            )
    bullets = [
        f"- **[{r.source}]** {r.title} (`{r.published_at.date().isoformat()}`)" for r in rows
    ] or ["- Chưa có bản tin mới trong kho dữ liệu."]
    return FilingChunkResponse(
        chunk_id="NEWS_FEED",
        ticker=ticker,
        fiscal_year=year,
        report_type="LIVE_VN_NEWS_FEED",
        section_title=f"Tổng hợp Tin tức Thị trường VN (CafeF / Vietstock) — {ticker}",
        page_number=0,
        content_type="deterministic_engine",
        parser_engine="vesto_vn_rss_feed",
        context_prefix=f"[{ticker}] Các tiêu đề tin tức tài chính đã loại trùng SHA-256 trong cơ sở dữ liệu.",
        content_markdown="\n".join(bullets),
        bbox=None,
    )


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
    """Fetch exact verified BCTC chunk or live deterministic engine proof scoped to (ticker, year, chunk_id)."""
    clean_ticker = ticker.strip().upper()
    if chunk_id in SYSTEM_ENGINE_CITATIONS:
        return await _resolve_deterministic_engine_proof(
            container,
            ticker=clean_ticker,
            year=year,
            chunk_id=chunk_id,
        )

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
