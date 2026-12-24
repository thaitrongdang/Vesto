"""Semantic YoY BCTC footnote diff engine with PostgreSQL `filing_diffs` caching."""

from __future__ import annotations

import json
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

import httpx
import numpy as np
import structlog
from sqlalchemy import func, select

from src.core.database import DatabaseManager
from src.core.models import FilingChunk, FilingDiff
from src.forensic.schemas import (
    DiffChangeType,
    DiffSeverity,
    FilingChunkInput,
    YoYDiffItem,
    YoYDiffReport,
    YoYDiffSummaryItem,
)
from src.rag.vn_tokenizer import build_bm25_sparse_vector

logger = structlog.get_logger(__name__)


class InvalidDiffPeriodError(ValueError):
    """Raised when base_year / compare_year inputs are invalid for YoY comparison."""


EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]
DiffSummarizerFn = Callable[
    [str, int, int, list[dict[str, object]]],
    Awaitable[list[YoYDiffSummaryItem]],
]

RISK_PRIORITY_TERMS: tuple[str, ...] = (
    "kiện tụng",
    "tranh chấp",
    "nợ tiềm tàng",
    "dự phòng",
    "phải thu khó đòi",
    "bảo lãnh",
    "thế chấp",
    "cầm cố",
    "bên liên quan",
    "phạt thuế",
    "suy giảm",
    "rủi ro",
    "vay",
    "trái phiếu",
    "tái cơ cấu",
)

HIGH_RISK_REMOVAL_TERMS: tuple[str, ...] = (
    "kiện tụng",
    "tranh chấp",
    "nợ tiềm tàng",
    "phải thu khó đòi",
    "bảo lãnh",
    "phạt thuế",
)


@dataclass(slots=True)
class _RawDiffCandidate:
    change_type: DiffChangeType
    section_title: str
    base_chunk_id: str | None
    compare_chunk_id: str | None
    base_page: int | None
    compare_page: int | None
    old_text: str | None
    new_text: str | None
    similarity_score: float
    materiality_score: float


def _lexical_delta(text_a: str, text_b: str) -> float:
    """Return normalized lexical dissimilarity in [0.0, 1.0]."""
    norm_a = " ".join(text_a.lower().split())
    norm_b = " ".join(text_b.lower().split())
    if norm_a == norm_b:
        return 0.0
    return 1.0 - SequenceMatcher(None, norm_a, norm_b).ratio()


def _risk_keyword_hits(text: str, terms: tuple[str, ...] = RISK_PRIORITY_TERMS) -> int:
    low = text.lower()
    return sum(1 for term in terms if term in low)


def _cosine_similarity_matrix(
    compare_vecs: list[list[float]],
    base_vecs: list[list[float]],
) -> np.ndarray[Any, Any]:
    """Compute exact pairwise cosine similarity matrix of shape (len(compare), len(base))."""
    comp_arr = np.asarray(compare_vecs, dtype=np.float64)
    base_arr = np.asarray(base_vecs, dtype=np.float64)
    comp_norms = np.linalg.norm(comp_arr, axis=1, keepdims=True)
    base_norms = np.linalg.norm(base_arr, axis=1, keepdims=True)
    comp_unit = np.divide(comp_arr, np.maximum(comp_norms, 1e-12))
    base_unit = np.divide(base_arr, np.maximum(base_norms, 1e-12))
    clipped: np.ndarray[Any, Any] = np.clip(comp_unit @ base_unit.T, 0.0, 1.0)
    return clipped


def _sparse_cosine_matrix(
    compare_texts: list[str],
    base_texts: list[str],
) -> np.ndarray[Any, Any]:
    """Offline fallback cosine similarity matrix using Vietnamese financial BM25 tokens."""
    comp_maps: list[dict[int, float]] = []
    comp_norms: list[float] = []
    for txt in compare_texts:
        sv = build_bm25_sparse_vector(txt)
        mapping = dict(zip(sv.indices, sv.values, strict=True))
        norm = math.sqrt(sum(v * v for v in mapping.values())) or 1e-12
        comp_maps.append(mapping)
        comp_norms.append(norm)

    base_maps: list[dict[int, float]] = []
    base_norms: list[float] = []
    for txt in base_texts:
        sv = build_bm25_sparse_vector(txt)
        mapping = dict(zip(sv.indices, sv.values, strict=True))
        norm = math.sqrt(sum(v * v for v in mapping.values())) or 1e-12
        base_maps.append(mapping)
        base_norms.append(norm)

    matrix = np.zeros((len(compare_texts), len(base_texts)), dtype=np.float64)
    for i, c_map in enumerate(comp_maps):
        for j, b_map in enumerate(base_maps):
            dot = sum(val * b_map[idx] for idx, val in c_map.items() if idx in b_map)
            matrix[i, j] = min(1.0, max(0.0, dot / (comp_norms[i] * base_norms[j])))
    return matrix


def _build_deterministic_fallback(candidate: _RawDiffCandidate) -> tuple[DiffSeverity, str]:
    """Produce a factual Vietnamese audit note without LLM hallucination on fallback."""
    combined = f"{candidate.section_title} {candidate.new_text or ''} {candidate.old_text or ''}"
    risk_hits = _risk_keyword_hits(combined)
    if candidate.change_type == "NEW_RISK_ADDED":
        severity: DiffSeverity = "HIGH" if risk_hits >= 1 else "MEDIUM"
        msg = (
            f"Phát hiện thuyết minh mới xuất hiện tại mục '{candidate.section_title}' "
            f"(độ tương đồng với kỳ trước {candidate.similarity_score:.2f}); "
            "cần rà soát chi tiết tác động đến bảng cân đối kế toán và dòng tiền."
        )
        return severity, msg
    if candidate.change_type == "RISK_REMOVED":
        return (
            "MEDIUM",
            f"Thuyết minh rủi ro tại mục '{candidate.section_title}' không còn xuất hiện "
            "ở kỳ báo cáo mới; cần xác minh khoản mục đã được xử lý dứt điểm hay phân loại lại.",
        )
    severity = "HIGH" if risk_hits >= 2 else "MEDIUM"
    return (
        severity,
        f"Sắc thái và nội dung tại mục '{candidate.section_title}' thay đổi đáng kể "
        f"(cosine {candidate.similarity_score:.2f}); cần đối chiếu trực tiếp phần chênh lệch giữa 2 năm.",
    )


def _build_summarizer_prompt(
    ticker: str,
    base_year: int,
    compare_year: int,
    candidates: list[dict[str, object]],
) -> str:
    payload_json = json.dumps(candidates, ensure_ascii=False)
    return (
        f"Bạn là chuyên gia kiểm toán pháp y (Forensic Auditor) chuẩn VAS cho cổ phiếu {ticker}. "
        f"Dưới đây là các thay đổi thuyết minh BCTC giữa FY{base_year} và FY{compare_year}.\n"
        "Hãy trả về đúng 1 JSON object có khóa `items` là danh sách gồm đúng số phần tử tương ứng "
        "`item_index`, mỗi phần tử gồm: `item_index` (int), `severity` ('LOW'|'MEDIUM'|'HIGH'), "
        "`investment_implication` (1-2 câu tiếng Việt súc tích, chỉ dựa trên văn bản cung cấp, "
        "không bịa thêm số liệu).\n"
        f"Dữ liệu thay đổi:\n{payload_json}"
    )


def _parse_summarizer_json(raw_text: str) -> list[YoYDiffSummaryItem]:
    data = json.loads(raw_text)
    raw_items = data.get("items", data) if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        return []
    return [YoYDiffSummaryItem.model_validate(item) for item in raw_items]


class OpenAIDiffSummarizer:
    """Single-call OpenAI JSON structured summarizer for YoY BCTC forensic diffs."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gpt-4o-mini",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=30.0)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __call__(
        self,
        ticker: str,
        base_year: int,
        compare_year: int,
        candidates: list[dict[str, object]],
    ) -> list[YoYDiffSummaryItem]:
        prompt = _build_summarizer_prompt(ticker, base_year, compare_year, candidates)
        response = await self._client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        response.raise_for_status()
        content = str(response.json()["choices"][0]["message"]["content"])
        return _parse_summarizer_json(content)


class GeminiDiffSummarizer:
    """Single-call Gemini Flash JSON structured summarizer for YoY BCTC forensic diffs."""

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
        self._client = client or httpx.AsyncClient(timeout=30.0)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __call__(
        self,
        ticker: str,
        base_year: int,
        compare_year: int,
        candidates: list[dict[str, object]],
    ) -> list[YoYDiffSummaryItem]:
        prompt = _build_summarizer_prompt(ticker, base_year, compare_year, candidates)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        )
        response = await self._client.post(
            url,
            headers={"x-goog-api-key": self._api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.0,
                    "responseMimeType": "application/json",
                },
            },
        )
        response.raise_for_status()
        parts = (response.json()["candidates"][0]["content"]).get("parts") or []
        content = "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()
        return _parse_summarizer_json(content)


class ForensicYoYDiffEngine:
    """Aligns FY(t-1) vs FY(t) BCTC chunks by semantic cosine similarity and caches diffs."""

    def __init__(
        self,
        *,
        db: DatabaseManager | None = None,
        embed_fn: EmbedFn | None = None,
        summarizer_fn: DiffSummarizerFn | None = None,
        new_risk_threshold: float = 0.62,
        tone_shift_threshold: float = 0.88,
        min_lexical_delta: float = 0.08,
        max_items: int = 8,
    ) -> None:
        self._db = db
        self._embed_fn = embed_fn
        self._summarizer_fn = summarizer_fn
        self._new_risk_threshold = new_risk_threshold
        self._tone_shift_threshold = tone_shift_threshold
        self._min_lexical_delta = min_lexical_delta
        self._max_items = max(1, max_items)

    async def _compute_similarity_matrix(
        self,
        compare_chunks: list[FilingChunkInput],
        base_chunks: list[FilingChunkInput],
    ) -> np.ndarray[Any, Any]:
        compare_texts = [f"{c.section_title}\n{c.content_markdown}".strip() for c in compare_chunks]
        base_texts = [f"{b.section_title}\n{b.content_markdown}".strip() for b in base_chunks]
        if self._embed_fn is None:
            return _sparse_cosine_matrix(compare_texts, base_texts)

        all_vectors = await self._embed_fn(compare_texts + base_texts)
        split_at = len(compare_texts)
        return _cosine_similarity_matrix(all_vectors[:split_at], all_vectors[split_at:])

    async def compute_diff(
        self,
        *,
        ticker: str,
        base_year: int,
        compare_year: int,
        base_chunks: list[FilingChunkInput],
        compare_chunks: list[FilingChunkInput],
    ) -> YoYDiffReport:
        """Compute semantic YoY diff directly from in-memory chunks using at most 1 LLM call."""
        clean_ticker = ticker.strip().upper()
        if compare_year <= base_year:
            raise InvalidDiffPeriodError(
                f"compare_year ({compare_year}) must be strictly greater than base_year ({base_year})"
            )

        non_empty_base = [c for c in base_chunks if c.content_markdown.strip()]
        non_empty_comp = [c for c in compare_chunks if c.content_markdown.strip()]

        if not non_empty_comp and not non_empty_base:
            return YoYDiffReport(
                ticker=clean_ticker,
                base_year=base_year,
                compare_year=compare_year,
                from_cache=False,
                total_base_chunks=0,
                total_compare_chunks=0,
                items=[],
            )

        candidates: list[_RawDiffCandidate] = []

        if not non_empty_base:
            for comp in non_empty_comp:
                risk_bonus = 0.2 * _risk_keyword_hits(
                    f"{comp.section_title} {comp.content_markdown}"
                )
                candidates.append(
                    _RawDiffCandidate(
                        change_type="NEW_RISK_ADDED",
                        section_title=comp.section_title,
                        base_chunk_id=None,
                        compare_chunk_id=comp.chunk_id,
                        base_page=None,
                        compare_page=comp.page_number,
                        old_text=None,
                        new_text=comp.content_markdown,
                        similarity_score=0.0,
                        materiality_score=1.0 + risk_bonus,
                    )
                )
        elif non_empty_comp:
            sim_matrix = await self._compute_similarity_matrix(non_empty_comp, non_empty_base)

            for i, comp in enumerate(non_empty_comp):
                best_j = int(np.argmax(sim_matrix[i]))
                best_sim = round(float(sim_matrix[i, best_j]), 4)
                matched_base = non_empty_base[best_j]
                lex_delta = _lexical_delta(matched_base.content_markdown, comp.content_markdown)
                risk_bonus = 0.15 * _risk_keyword_hits(
                    f"{comp.section_title} {comp.content_markdown}"
                )

                if best_sim < self._new_risk_threshold:
                    candidates.append(
                        _RawDiffCandidate(
                            change_type="NEW_RISK_ADDED",
                            section_title=comp.section_title,
                            base_chunk_id=None,
                            compare_chunk_id=comp.chunk_id,
                            base_page=None,
                            compare_page=comp.page_number,
                            old_text=None,
                            new_text=comp.content_markdown,
                            similarity_score=best_sim,
                            materiality_score=(1.0 - best_sim) + 0.5 + risk_bonus,
                        )
                    )
                elif (
                    (best_sim < self._tone_shift_threshold and lex_delta >= self._min_lexical_delta)
                    or lex_delta >= 0.45
                    or (comp.content_type == "table" and lex_delta >= self._min_lexical_delta)
                ):
                    candidates.append(
                        _RawDiffCandidate(
                            change_type="TONE_SHIFT",
                            section_title=comp.section_title,
                            base_chunk_id=matched_base.chunk_id,
                            compare_chunk_id=comp.chunk_id,
                            base_page=matched_base.page_number,
                            compare_page=comp.page_number,
                            old_text=matched_base.content_markdown,
                            new_text=comp.content_markdown,
                            similarity_score=best_sim,
                            materiality_score=(1.0 - best_sim) + lex_delta + risk_bonus,
                        )
                    )

            # Also flag vanished high-risk disclosures present in base_year but absent in compare_year
            for j, base in enumerate(non_empty_base):
                best_col_sim = round(float(np.max(sim_matrix[:, j])), 4)
                if best_col_sim < self._new_risk_threshold and _risk_keyword_hits(
                    f"{base.section_title} {base.content_markdown}",
                    terms=HIGH_RISK_REMOVAL_TERMS,
                ):
                    candidates.append(
                        _RawDiffCandidate(
                            change_type="RISK_REMOVED",
                            section_title=base.section_title,
                            base_chunk_id=base.chunk_id,
                            compare_chunk_id=None,
                            base_page=base.page_number,
                            compare_page=None,
                            old_text=base.content_markdown,
                            new_text=None,
                            similarity_score=best_col_sim,
                            materiality_score=(1.0 - best_col_sim) + 0.3,
                        )
                    )

        candidates.sort(key=lambda c: c.materiality_score, reverse=True)
        top_candidates = candidates[: self._max_items]

        summary_map: dict[int, YoYDiffSummaryItem] = {}
        if top_candidates and self._summarizer_fn is not None:
            llm_payload: list[dict[str, object]] = [
                {
                    "item_index": idx,
                    "change_type": c.change_type,
                    "section_title": c.section_title,
                    "similarity_score": c.similarity_score,
                    "old_text": (c.old_text[:800] if c.old_text else None),
                    "new_text": (c.new_text[:800] if c.new_text else None),
                }
                for idx, c in enumerate(top_candidates)
            ]
            try:
                summaries = await self._summarizer_fn(
                    clean_ticker, base_year, compare_year, llm_payload
                )
                summary_map = {item.item_index: item for item in summaries}
            except Exception as exc:
                logger.warning(
                    "forensic_yoy_diff_summarizer_fallback",
                    ticker=clean_ticker,
                    base_year=base_year,
                    compare_year=compare_year,
                    error_type=type(exc).__name__,
                )

        items: list[YoYDiffItem] = []
        for idx, cand in enumerate(top_candidates):
            llm_item = summary_map.get(idx)
            if llm_item is not None:
                severity = llm_item.severity
                implication = llm_item.investment_implication.strip()
            else:
                severity, implication = _build_deterministic_fallback(cand)

            items.append(
                YoYDiffItem(
                    change_type=cand.change_type,
                    section_title=cand.section_title,
                    base_chunk_id=cand.base_chunk_id,
                    compare_chunk_id=cand.compare_chunk_id,
                    base_page=cand.base_page,
                    compare_page=cand.compare_page,
                    old_text=cand.old_text,
                    new_text=cand.new_text,
                    similarity_score=cand.similarity_score,
                    severity=severity,
                    investment_implication=implication,
                )
            )

        return YoYDiffReport(
            ticker=clean_ticker,
            base_year=base_year,
            compare_year=compare_year,
            from_cache=False,
            total_base_chunks=len(non_empty_base),
            total_compare_chunks=len(non_empty_comp),
            items=items,
        )

    async def get_or_compute_diff(
        self,
        *,
        ticker: str,
        base_year: int,
        compare_year: int,
        force_refresh: bool = False,
    ) -> YoYDiffReport:
        """Return cached YoY diff from `filing_diffs`, or compute from `filing_chunks` & persist."""
        if self._db is None:
            raise RuntimeError("DatabaseManager is required for get_or_compute_diff().")

        clean_ticker = ticker.strip().upper()
        if compare_year <= base_year:
            raise InvalidDiffPeriodError(
                f"compare_year ({compare_year}) must be strictly greater than base_year ({base_year})"
            )

        async with self._db.session() as session:
            cached = (
                await session.execute(
                    select(FilingDiff).where(
                        FilingDiff.ticker == clean_ticker,
                        FilingDiff.base_year == base_year,
                        FilingDiff.compare_year == compare_year,
                    )
                )
            ).scalar_one_or_none()

            if cached is not None and not force_refresh:
                parsed_items = [YoYDiffItem.model_validate(raw) for raw in cached.diff_items]
                base_count = int(
                    (
                        await session.execute(
                            select(func.count(FilingChunk.chunk_id)).where(
                                FilingChunk.ticker == clean_ticker,
                                FilingChunk.fiscal_year == base_year,
                            )
                        )
                    ).scalar_one()
                    or 0
                )
                comp_count = int(
                    (
                        await session.execute(
                            select(func.count(FilingChunk.chunk_id)).where(
                                FilingChunk.ticker == clean_ticker,
                                FilingChunk.fiscal_year == compare_year,
                            )
                        )
                    ).scalar_one()
                    or 0
                )
                return YoYDiffReport(
                    ticker=clean_ticker,
                    base_year=base_year,
                    compare_year=compare_year,
                    from_cache=True,
                    total_base_chunks=base_count,
                    total_compare_chunks=comp_count,
                    items=parsed_items,
                )

            rows = (
                (
                    await session.execute(
                        select(FilingChunk).where(
                            FilingChunk.ticker == clean_ticker,
                            FilingChunk.fiscal_year.in_([base_year, compare_year]),
                        )
                    )
                )
                .scalars()
                .all()
            )

        base_chunks: list[FilingChunkInput] = []
        compare_chunks: list[FilingChunkInput] = []
        for row in rows:
            ctype: Any = "table" if row.content_type == "table" else "narrative"
            chunk_in = FilingChunkInput(
                chunk_id=row.chunk_id,
                ticker=row.ticker,
                fiscal_year=row.fiscal_year,
                page_number=row.page_number,
                section_title=row.section_title,
                content_markdown=row.content_markdown,
                content_type=ctype,
            )
            if row.fiscal_year == base_year:
                base_chunks.append(chunk_in)
            elif row.fiscal_year == compare_year:
                compare_chunks.append(chunk_in)

        report = await self.compute_diff(
            ticker=clean_ticker,
            base_year=base_year,
            compare_year=compare_year,
            base_chunks=base_chunks,
            compare_chunks=compare_chunks,
        )

        serialized = [item.model_dump(mode="json") for item in report.items]
        async with self._db.session() as session:
            existing = (
                await session.execute(
                    select(FilingDiff).where(
                        FilingDiff.ticker == clean_ticker,
                        FilingDiff.base_year == base_year,
                        FilingDiff.compare_year == compare_year,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    FilingDiff(
                        ticker=clean_ticker,
                        base_year=base_year,
                        compare_year=compare_year,
                        diff_items=serialized,
                    )
                )
            else:
                existing.diff_items = serialized

        return report
