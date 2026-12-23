"""Shared ground-truth prompt context builders and citation tag helpers (Synthesizer == Critic)."""

from __future__ import annotations

import json
import re
from typing import Any

from src.agents.state import AgentState

MAX_USER_QUERY_CHARS = 4000
MAX_CONTEXT_CHUNKS = 8
MAX_CHUNK_CHARS = 1200
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS = 400
MAX_RETRY_DRAFT_CHARS = 10_000

# Captures any [CITE:...] tag including spaces, lowercase, or Vietnamese diacritics
CITE_TAG_REGEX = re.compile(r"\[CITE:\s*([^\[\]]+?)\s*\]", re.IGNORECASE)


def sanitize_user_query(raw_query: str | None) -> str:
    """Trim, bound, and escape XML tag delimiters in untrusted user queries."""
    cleaned = (raw_query or "").strip()
    if len(cleaned) > MAX_USER_QUERY_CHARS:
        cleaned = cleaned[:MAX_USER_QUERY_CHARS]
    return cleaned.replace("<", "&lt;").replace(">", "&gt;")


def strip_ichimoku_series(ta_analysis: dict[str, Any] | None) -> dict[str, Any]:
    """Return a shallow copy of ta_analysis without verbose per-bar Ichimoku series."""
    if not isinstance(ta_analysis, dict):
        return {}
    ta_copy = dict(ta_analysis)
    if isinstance(ta_copy.get("ichimoku"), dict):
        ichi_copy = dict(ta_copy["ichimoku"])
        ichi_copy.pop("series", None)
        ta_copy["ichimoku"] = ichi_copy
    return ta_copy


def format_retrieved_chunks(chunks: list[dict[str, Any]]) -> str:
    """Format verified BCTC chunks identically for Synthesizer and Stage 2 Critic."""
    if not chunks:
        return "(Không có đoạn trích BCTC PDF nào được truy xuất trong lượt này)"
    blocks: list[str] = []
    for chunk in chunks[:MAX_CONTEXT_CHUNKS]:
        cid = str(chunk.get("chunk_id", "UNKNOWN")).strip()
        page = chunk.get("page_number", "?")
        section = str(chunk.get("section_title", "")).strip()
        prefix = str(chunk.get("context_prefix", "")).strip()
        content = str(chunk.get("content_markdown", ""))[:MAX_CHUNK_CHARS]
        header = f'<chunk id="{cid}" page="{page}" section="{section}">'
        body = f"{prefix}\n{content}".strip() if prefix else content
        blocks.append(f"{header}\n{body}\n</chunk>")
    return "\n\n".join(blocks)


def format_recent_messages(messages: list[dict[str, str]] | None) -> str:
    """Format bounded recent conversation history wrapped in explicit role tags."""
    recent = (messages or [])[-MAX_HISTORY_MESSAGES:]
    if not recent:
        return "(trống)"
    lines = [
        f'<message role="{m.get("role", "user")}">{str(m.get("content", ""))[:MAX_HISTORY_CHARS]}</message>'
        for m in recent
    ]
    return "\n".join(lines)


def format_ground_truth_context(state: AgentState) -> str:
    """Build identical XML-delimited ground-truth evidence for Synthesizer and Stage 2 Critic."""
    fa_json = json.dumps(state.get("fa_metrics") or {}, ensure_ascii=False, indent=2)
    ta_json = json.dumps(
        strip_ichimoku_series(state.get("ta_analysis")), ensure_ascii=False, indent=2
    )
    news_json = json.dumps(state.get("news_sentiment") or {}, ensure_ascii=False, indent=2)
    chunks_text = format_retrieved_chunks(state.get("retrieved_chunks") or [])
    history_text = format_recent_messages(state.get("messages"))
    safe_query = sanitize_user_query(state.get("user_query"))

    return (
        f"<user_query>\n{safe_query}\n</user_query>\n\n"
        f"<conversation_history>\n{history_text}\n</conversation_history>\n\n"
        f"<fa_metrics_ground_truth>\n{fa_json}\n</fa_metrics_ground_truth>\n\n"
        f"<ta_analysis_ground_truth>\n{ta_json}\n</ta_analysis_ground_truth>\n\n"
        f"<retrieved_chunks>\n{chunks_text}\n</retrieved_chunks>\n\n"
        f"<news_sentiment>\n{news_json}\n</news_sentiment>"
    )


def strip_invalid_citations(markdown: str, allowed_ids: set[str]) -> str:
    """Remove any unverified [CITE:...] tags when emitting an unverified max-retries fallback."""

    def _replace(match: re.Match[str]) -> str:
        cid = match.group(1).strip()
        return match.group(0) if cid in allowed_ids else ""

    return CITE_TAG_REGEX.sub(_replace, markdown)
