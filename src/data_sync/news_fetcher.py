"""Async Vietnamese market RSS news aggregator with SHA-256 deduplication and ticker tagging."""

from __future__ import annotations

import asyncio
import hashlib
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any

import feedparser
import httpx
import structlog

from src.data_sync.schemas import NewsItem

logger = structlog.get_logger(__name__)

DEFAULT_VN_RSS_FEEDS: dict[str, str] = {
    "CafeF": "https://cafef.vn/thi-truong-chung-khoan.rss",
    "Vietstock": "https://vietstock.vn/830/chung-khoan/co-phieu.rss",
}

# Known VN30 / liquid ticker aliases for accurate Vietnamese headline tagging
TICKER_ALIASES: dict[str, tuple[str, ...]] = {
    "FPT": ("fpt",),
    "HPG": ("hpg", "hòa phát", "hoa phat"),
    "HSG": ("hsg", "hoa sen"),
    "NKG": ("nkg", "nam kim"),
    "MWG": ("mwg", "thế giới di động", "the gioi di dong", "bách hóa xanh", "bach hoa xanh"),
    "FRT": ("frt", "fpt retail", "long châu", "long chau"),
    "PNJ": ("pnj", "phú nhuận"),
    "VNM": ("vnm", "vinamilk", "sữa việt nam"),
    "MSN": ("msn", "masan"),
    "DGC": ("dgc", "đức giang", "duc giang"),
    "GAS": ("gas", "pv gas", "khí việt nam"),
    "VJC": ("vjc", "vietjet"),
    "CMG": ("cmg", "cmc"),
    "SSI": ("ssi",),
    "VCB": ("vcb", "vietcombank"),
    "TCB": ("tcb", "techcombank"),
    "MBB": ("mbb", "mbbank"),
    "VHM": ("vhm", "vinhomes"),
    "VIC": ("vic", "vingroup"),
}

HTML_TAG_RE = re.compile(r"<[^>]+>")


def compute_url_hash(url: str) -> str:
    """Return a deterministic 64-char SHA-256 hex digest for news deduplication."""
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


def _strip_html(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = HTML_TAG_RE.sub(" ", unescape(raw))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or None


def detect_tickers(text: str, extra_tickers: set[str] | None = None) -> list[str]:
    """Detect Vietnamese equity tickers mentioned in a headline/summary, defaulting to VNINDEX."""
    lowered = text.lower()
    matched: list[str] = []

    for ticker, aliases in TICKER_ALIASES.items():
        for alias in aliases:
            if len(alias) <= 3 and alias.isascii():
                if re.search(rf"\b{re.escape(alias)}\b", lowered):
                    matched.append(ticker)
                    break
            elif alias in lowered:
                matched.append(ticker)
                break

    if extra_tickers:
        upper_tokens = set(re.findall(r"\b[A-Z]{3}\b", text))
        for candidate in sorted(upper_tokens & extra_tickers):
            if candidate not in matched:
                matched.append(candidate)

    return matched or ["VNINDEX"]


def _parse_pub_date(entry: Any) -> datetime:
    raw_date = entry.get("published") or entry.get("updated")
    if isinstance(raw_date, str) and raw_date.strip():
        try:
            dt = parsedate_to_datetime(raw_date.strip())
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            pass
    return datetime.now(UTC)


class VietnamNewsFetcher:
    """Async RSS news collector for Vietnamese equities with fault-isolated per-feed fetching."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        feeds: dict[str, str] | None = None,
        timeout_seconds: float = 12.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout_seconds,
            headers={"User-Agent": "Vesto/0.1 (Vietnam Financial Research Platform)"},
        )
        self._feeds = feeds or DEFAULT_VN_RSS_FEEDS

    async def __aenter__(self) -> VietnamNewsFetcher:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _fetch_single_feed(
        self, source_name: str, url: str, extra_tickers: set[str] | None
    ) -> list[NewsItem]:
        try:
            response = await self._client.get(url)
            response.raise_for_status()
            parsed = feedparser.parse(response.text)
        except Exception as exc:
            logger.warning("rss_feed_fetch_failed", source=source_name, url=url, error=str(exc))
            return []

        items: list[NewsItem] = []
        for entry in getattr(parsed, "entries", []):
            link = str(entry.get("link") or "").strip()
            title = _strip_html(str(entry.get("title") or ""))
            if not link or not title:
                continue
            summary = _strip_html(str(entry.get("summary") or entry.get("description") or ""))
            combined_text = f"{title} {summary or ''}"
            primary_ticker = detect_tickers(combined_text, extra_tickers=extra_tickers)[0]
            items.append(
                NewsItem(
                    ticker=primary_ticker,
                    url_hash=compute_url_hash(link),
                    title=title,
                    summary=summary,
                    source=source_name,
                    published_at=_parse_pub_date(entry),
                    url=link,
                )
            )
        return items

    async def fetch_latest_news(
        self, *, extra_tickers: set[str] | None = None, limit_per_feed: int = 30
    ) -> list[NewsItem]:
        """Fetch all configured RSS feeds concurrently and deduplicate by URL hash."""
        results = await asyncio.gather(
            *(
                self._fetch_single_feed(name, url, extra_tickers)
                for name, url in self._feeds.items()
            )
        )
        seen: set[str] = set()
        merged: list[NewsItem] = []
        for feed_items in results:
            for item in feed_items[:limit_per_feed]:
                if item.url_hash not in seen:
                    seen.add(item.url_hash)
                    merged.append(item)
        merged.sort(key=lambda item: item.published_at, reverse=True)
        return merged
