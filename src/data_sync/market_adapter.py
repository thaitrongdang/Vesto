"""Resilient async multi-source Vietnam stock market data adapter.

Uses clean public JSON APIs with zero anti-bot bypasses:
- OHLCV (Stocks & Indices such as VNINDEX/VN30): DNSE Entrade chart API
- VAS Financial Statements (Annual & Quarterly): Vietcap IQ Insight API
- Company Listings & ICB Sector Classification: Vietcap Trading + Simplize API
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, date, datetime
from typing import Any, Literal

import httpx

from src.data_sync.schemas import CompanyInfo, OHLCVBar, RawVASPeriodData

DNSE_STOCK_OHLC_URL = "https://services.entrade.com.vn/chart-api/v2/ohlcs/stock"
DNSE_INDEX_OHLC_URL = "https://services.entrade.com.vn/chart-api/v2/ohlcs/index"
VCI_IQ_FINANCE_URL = (
    "https://iq.vietcap.com.vn/api/iq-insight-service/v1/company/{ticker}/financial-statement"
)
VCI_SYMBOLS_URL = "https://trading.vietcap.com.vn/api/price/symbols/getAll"
SIMPLIZE_SUMMARY_URL = "https://api.simplize.vn/api/company/summary/{ticker}"

FINANCIAL_SECTOR_KEYWORDS = (
    "ngân hàng",
    "bảo hiểm",
    "tài chính",
    "chứng khoán",
    "bank",
    "insurance",
    "financial",
)

BOARD_NORMALIZATION = {
    "HSX": "HOSE",
    "HOSE": "HOSE",
    "HNX": "HNX",
    "UPCOM": "UPCOM",
}

DEFAULT_PEERS: dict[str, str] = {
    "FPT": "CMG",
    "CMG": "FPT",
    "HPG": "HSG",
    "HSG": "HPG",
    "NKG": "HSG",
    "MWG": "FRT",
    "FRT": "MWG",
    "PNJ": "MWG",
    "VNM": "MSN",
    "MSN": "VNM",
    "DGC": "DCM",
    "GAS": "PVS",
}


class MarketDataError(RuntimeError):
    """Raised when upstream market data sources fail after retries."""


def is_financial_sector_name(sector_name: str | None) -> bool:
    """Return True if an ICB sector belongs to Banks, Insurance, or Financial Services."""
    if not sector_name:
        return False
    lowered = sector_name.strip().lower()
    return any(keyword in lowered for keyword in FINANCIAL_SECTOR_KEYWORDS)


class _AsyncRateLimiter:
    """Simple async spacing limiter to respect upstream API rate limits."""

    def __init__(self, min_interval_seconds: float) -> None:
        self._min_interval = max(0.0, min_interval_seconds)
        self._lock = asyncio.Lock()
        self._last_call = 0.0

    async def wait(self) -> None:
        if self._min_interval <= 0.0:
            return
        async with self._lock:
            now = time.monotonic()
            remaining = self._min_interval - (now - self._last_call)
            if remaining > 0:
                await asyncio.sleep(remaining)
            self._last_call = time.monotonic()


class VietnamMarketAdapter:
    """Async multi-source adapter for HOSE/HNX prices, company metadata, and VAS financials."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 15.0,
        min_request_interval: float = 0.2,
        max_retries: int = 2,
        backoff_base: float = 0.5,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout_seconds,
            headers={"User-Agent": "Vesto/0.1 (Vietnam Financial Research Platform)"},
        )
        self._limiter = _AsyncRateLimiter(min_request_interval)
        self._max_retries = max_retries
        self._backoff_base = backoff_base

    async def __aenter__(self) -> VietnamMarketAdapter:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the internally managed HTTP client if owned."""
        if self._owns_client:
            await self._client.aclose()

    async def _get_json(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        """Execute a rate-limited GET request with retry on transient 429/5xx/network errors."""
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            await self._limiter.wait()
            try:
                response = await self._client.get(url, params=params)
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise httpx.HTTPStatusError(
                        f"Upstream returned {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(self._backoff_base * (2**attempt))
        raise MarketDataError(f"Failed to fetch {url}: {last_error}") from last_error

    async def fetch_ohlcv(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        *,
        resolution: Literal["1D", "1W"] = "1D",
        is_index: bool = False,
    ) -> list[OHLCVBar]:
        """Fetch OHLCV bars for a Vietnamese stock or index (e.g. FPT, HPG, VNINDEX)."""
        clean_symbol = symbol.strip().upper()
        url = DNSE_INDEX_OHLC_URL if is_index else DNSE_STOCK_OHLC_URL

        from_ts = int(
            datetime(start_date.year, start_date.month, start_date.day, tzinfo=UTC).timestamp()
        )
        to_ts = int(
            datetime(
                end_date.year, end_date.month, end_date.day, 23, 59, 59, tzinfo=UTC
            ).timestamp()
        )

        payload = await self._get_json(
            url,
            params={
                "symbol": clean_symbol,
                "resolution": resolution,
                "from": from_ts,
                "to": to_ts,
            },
        )
        timestamps = payload.get("t") or []
        opens = payload.get("o") or []
        highs = payload.get("h") or []
        lows = payload.get("l") or []
        closes = payload.get("c") or []
        volumes = payload.get("v") or []

        bars = [
            OHLCVBar(
                ticker=clean_symbol,
                trade_date=datetime.fromtimestamp(int(ts), tz=UTC).date(),
                open=float(o),
                high=float(h),
                low=float(lo),
                close=float(c),
                volume=max(0, int(v)),
            )
            for ts, o, h, lo, c, v in zip(
                timestamps, opens, highs, lows, closes, volumes, strict=False
            )
        ]
        bars.sort(key=lambda bar: bar.trade_date)
        return bars

    async def fetch_vas_statements(
        self,
        ticker: str,
        *,
        period: Literal["annual", "quarter"] = "annual",
        limit: int = 5,
    ) -> list[RawVASPeriodData]:
        """Fetch and merge Income Statement, Balance Sheet, and Cash Flow from Vietcap IQ."""
        clean_ticker = ticker.strip().upper()
        url = VCI_IQ_FINANCE_URL.format(ticker=clean_ticker)

        is_raw, bs_raw, cf_raw = await asyncio.gather(
            self._get_json(url, params={"section": "INCOME_STATEMENT"}),
            self._get_json(url, params={"section": "BALANCE_SHEET"}),
            self._get_json(url, params={"section": "CASH_FLOW"}),
        )

        bucket_key = "years" if period == "annual" else "quarters"
        is_rows: list[dict[str, Any]] = (is_raw.get("data") or {}).get(bucket_key) or []
        bs_rows: list[dict[str, Any]] = (bs_raw.get("data") or {}).get(bucket_key) or []
        cf_rows: list[dict[str, Any]] = (cf_raw.get("data") or {}).get(bucket_key) or []

        FiscalPeriod = Literal["FY", "Q1", "Q2", "Q3", "Q4"]
        merged: dict[tuple[int, FiscalPeriod], dict[str, dict[str, Any]]] = {}

        def _period_key(row: dict[str, Any]) -> tuple[int, FiscalPeriod]:
            year = int(row["yearReport"])
            length = int(row.get("lengthReport", 5))
            if period == "annual" or length == 5:
                return (year, "FY")
            quarter_map: dict[int, FiscalPeriod] = {
                1: "Q1",
                2: "Q2",
                3: "Q3",
                4: "Q4",
            }
            return (year, quarter_map.get(length, "Q4"))

        for section_name, rows in (
            ("income_statement", is_rows),
            ("balance_sheet", bs_rows),
            ("cash_flow", cf_rows),
        ):
            for row in rows:
                if "yearReport" not in row:
                    continue
                key = _period_key(row)
                merged.setdefault(key, {})[section_name] = row

        periods = [
            RawVASPeriodData(
                ticker=clean_ticker,
                fiscal_year=year,
                fiscal_period=fp,
                source="VCI",
                income_statement=sections.get("income_statement", {}),
                balance_sheet=sections.get("balance_sheet", {}),
                cash_flow=sections.get("cash_flow", {}),
            )
            for (year, fp), sections in merged.items()
        ]
        periods.sort(key=lambda item: (item.fiscal_year, item.fiscal_period), reverse=True)
        return periods[:limit]

    async def fetch_company_info(self, ticker: str) -> CompanyInfo:
        """Fetch Vietnamese company profile and ICB sector metadata from Simplize."""
        clean_ticker = ticker.strip().upper()
        payload = await self._get_json(SIMPLIZE_SUMMARY_URL.format(ticker=clean_ticker))
        data = payload.get("data") or {}
        if not data:
            raise MarketDataError(f"No company metadata found for ticker {clean_ticker}")

        sector = str(
            data.get("bcEconomicSectorName") or data.get("industryActivity") or "Chưa phân loại"
        )
        industry_detail = data.get("industryActivity")
        raw_exchange = str(data.get("stockExchange") or "HOSE").upper()

        return CompanyInfo(
            ticker=clean_ticker,
            exchange=BOARD_NORMALIZATION.get(raw_exchange, raw_exchange),
            name=str(data.get("nameVi") or data.get("name") or clean_ticker),
            icb_sector=sector,
            industry_detail=industry_detail,
            is_financial_sector=(
                is_financial_sector_name(sector) or is_financial_sector_name(industry_detail)
            ),
            default_peer_ticker=DEFAULT_PEERS.get(clean_ticker),
        )

    async def fetch_listed_stocks(self, *, exchange: str | None = None) -> list[CompanyInfo]:
        """Fetch listed equity tickers from Vietcap Trading, filtering out warrants/bonds."""
        rows = await self._get_json(VCI_SYMBOLS_URL)
        target_exchange = exchange.upper() if exchange else None
        results: list[CompanyInfo] = []

        for row in rows or []:
            if str(row.get("type", "")).upper() != "STOCK":
                continue
            raw_board = str(row.get("board", "")).upper()
            normalized_board = BOARD_NORMALIZATION.get(raw_board, raw_board)
            if target_exchange and normalized_board != target_exchange:
                continue
            symbol = str(row.get("symbol", "")).strip().upper()
            if not symbol:
                continue
            results.append(
                CompanyInfo(
                    ticker=symbol,
                    exchange=normalized_board,
                    name=str(row.get("organName") or symbol),
                    default_peer_ticker=DEFAULT_PEERS.get(symbol),
                )
            )
        return results
