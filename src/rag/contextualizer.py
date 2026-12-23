"""Anthropic-style Vietnamese Contextual Retrieval chunk enricher."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import structlog

from src.rag.schemas import ParsedChunk

logger = structlog.get_logger(__name__)

ContextLLMFn = Callable[[str], Awaitable[str]]


def build_deterministic_context_prefix(chunk: ParsedChunk) -> str:
    """Construct a structured Vietnamese <context> prefix purely from verified filing metadata."""
    kind_label = "Bảng số liệu" if chunk.content_type == "table" else "Đoạn thuyết minh"
    return (
        f"<context>{kind_label} trích từ {chunk.report_type} năm {chunk.fiscal_year} của "
        f"{chunk.company_name} (Mã: {chunk.ticker}), Trang {chunk.page_number}, "
        f"Mục: {chunk.section_title}.</context>"
    )


def _normalize_context_tag(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("<context>") and cleaned.endswith("</context>"):
        return cleaned
    cleaned = cleaned.replace("<context>", "").replace("</context>", "").strip()
    return f"<context>{cleaned}</context>"


class OpenAIContextLLM:
    """Lightweight async OpenAI Chat Completions callable for generating context headers."""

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

    async def __call__(self, prompt: str) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "temperature": 0.0,
            "max_tokens": 160,
            "messages": [{"role": "user", "content": prompt}],
        }
        response = await self._client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        return str(data["choices"][0]["message"]["content"]).strip()


class GeminiContextLLM:
    """Lightweight async Google Gemini Flash callable for generating Vietnamese context headers."""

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

    async def __call__(self, prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        )
        payload: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 160},
        }
        response = await self._client.post(
            url,
            headers={"x-goog-api-key": self._api_key},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        parts = (data["candidates"][0]["content"]).get("parts") or []
        return "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()


class VietnameseContextualEnricher:
    """Prepends concise Vietnamese <context> headers to every BCTC chunk (Anthropic pattern)."""

    def __init__(
        self,
        *,
        llm_fn: ContextLLMFn | None = None,
        max_concurrency: int = 5,
    ) -> None:
        self._llm_fn = llm_fn
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))

    def _build_prompt(self, chunk: ParsedChunk) -> str:
        snippet = chunk.content_markdown[:1200]
        return (
            "Bạn là chuyên gia kiểm toán VAS. Hãy viết đúng 1–2 câu tiếng Việt ngắn gọn (tối đa 50 từ) "
            "mô tả ngữ cảnh của đoạn trích BCTC sau để tối ưu tìm kiếm RAG "
            "(nêu rõ doanh nghiệp, mã cổ phiếu, năm tài chính, số trang, mục/thuyết minh và nội dung chính; "
            "không bịa thêm số liệu):\n"
            f"- Doanh nghiệp: {chunk.company_name} ({chunk.ticker})\n"
            f"- Năm: {chunk.fiscal_year} | Loại: {chunk.report_type}\n"
            f"- Trang: {chunk.page_number} | Mục: {chunk.section_title}\n"
            f"- Nội dung:\n{snippet}"
        )

    async def _enrich_one(self, chunk: ParsedChunk) -> ParsedChunk:
        if self._llm_fn is None:
            return chunk.model_copy(
                update={"context_prefix": build_deterministic_context_prefix(chunk)}
            )

        async with self._semaphore:
            try:
                generated = await self._llm_fn(self._build_prompt(chunk))
                prefix = (
                    _normalize_context_tag(generated)
                    if generated.strip()
                    else build_deterministic_context_prefix(chunk)
                )
            except Exception as exc:
                logger.warning(
                    "contextual_enrichment_fallback",
                    chunk_id=chunk.chunk_id,
                    error_type=type(exc).__name__,
                )
                prefix = build_deterministic_context_prefix(chunk)

        return chunk.model_copy(update={"context_prefix": prefix})

    async def enrich_chunks(self, chunks: list[ParsedChunk]) -> list[ParsedChunk]:
        """Enrich a batch of chunks concurrently while preserving input order."""
        if not chunks:
            return []
        return list(await asyncio.gather(*(self._enrich_one(c) for c in chunks)))
