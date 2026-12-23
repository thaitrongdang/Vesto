"""Unit tests for Vesto's async multi-source Vietnam market data adapter."""

from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from src.data_sync.market_adapter import MarketDataError, VietnamMarketAdapter


def _build_mock_transport() -> httpx.MockTransport:
    """Return a deterministic HTTP mock covering DNSE, Vietcap IQ, VCI, and Simplize."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)

        if "services.entrade.com.vn/chart-api/v2/ohlcs/stock" in url:
            return httpx.Response(
                200,
                json={
                    "t": [1765929600, 1766016000],  # 2025-12-17, 2025-12-18 UTC
                    "o": [140.0, 141.5],
                    "h": [142.0, 143.2],
                    "l": [139.2, 140.8],
                    "c": [141.5, 142.8],
                    "v": [4_100_000, 5_300_000],
                },
            )

        if "services.entrade.com.vn/chart-api/v2/ohlcs/index" in url:
            return httpx.Response(
                200,
                json={
                    "t": [1765929600, 1766016000],
                    "o": [1265.0, 1272.0],
                    "h": [1275.0, 1280.5],
                    "l": [1262.0, 1270.0],
                    "c": [1272.0, 1278.4],
                    "v": [610_000_000, 680_000_000],
                },
            )

        if "iq.vietcap.com.vn" in url and "section=INCOME_STATEMENT" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "ticker": "FPT",
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "isa3": 70_112_825_100_710,
                                "isa4": -44_224_295_588_297,
                                "isa5": 25_888_529_512_413,
                                "isa8": -809_759_601_156,
                                "isa11": 12_951_675_964_776,
                                "isa16": 13_050_000_000_000,
                                "isa20": 11_232_339_450_734,
                                "isa22": 9_376_127_629_501,
                            }
                        ],
                        "quarters": [],
                    }
                },
            )

        if "iq.vietcap.com.vn" in url and "section=BALANCE_SHEET" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "ticker": "FPT",
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "bsa1": 58_137_438_254_908,
                                "bsa2": 10_522_105_729_992,
                                "bsa5": 29_630_986_737_440,
                                "bsa8": 14_402_017_450_105,
                                "bsa15": 2_193_769_802_339,
                                "bsa53": 88_141_991_634_625,
                                "bsa55": 41_524_928_721_230,
                                "bsa56": 19_169_697_497_955,
                                "bsa71": 1_903_789_988_184,
                                "bsa78": 43_748_040_747_539,
                            }
                        ],
                        "quarters": [],
                    }
                },
            )

        if "iq.vietcap.com.vn" in url and "section=CASH_FLOW" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "ticker": "FPT",
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "cfa2": 2_914_178_360_732,
                                "cfa18": 10_136_043_915_911,
                                "cfa19": -5_097_919_349_856,
                            }
                        ],
                        "quarters": [],
                    }
                },
            )

        if "api.simplize.vn/api/company/summary/FPT" in url:
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "ticker": "FPT",
                        "nameVi": "Công ty Cổ phần FPT",
                        "stockExchange": "HOSE",
                        "bcEconomicSectorName": "Công nghệ Thông tin",
                        "industryActivity": "Phần mềm và dịch vụ CNTT",
                    },
                },
            )

        if "trading.vietcap.com.vn/api/price/symbols/getAll" in url:
            return httpx.Response(
                200,
                content=json.dumps(
                    [
                        {
                            "symbol": "FPT",
                            "board": "HSX",
                            "organName": "Công ty Cổ phần FPT",
                            "type": "STOCK",
                        },
                        {
                            "symbol": "HPG",
                            "board": "HSX",
                            "organName": "Tập đoàn Hòa Phát",
                            "type": "STOCK",
                        },
                        {
                            "symbol": "CW_IGNORE",
                            "board": "HSX",
                            "organName": "Covered Warrant",
                            "type": "CW",
                        },
                    ]
                ),
                headers={"Content-Type": "application/json"},
            )

        return httpx.Response(404, json={"detail": "Not found"})

    return httpx.MockTransport(handler)


@pytest.mark.unit
async def test_fetch_stock_and_index_ohlcv_parses_bars_cleanly() -> None:
    """Adapter parses DNSE stock and VNINDEX OHLCV bars into sorted Pydantic models."""
    async with httpx.AsyncClient(transport=_build_mock_transport()) as client:
        adapter = VietnamMarketAdapter(client=client, min_request_interval=0.0)

        bars = await adapter.fetch_ohlcv("fpt", date(2025, 12, 1), date(2025, 12, 20))
        assert len(bars) == 2
        assert bars[0].ticker == "FPT"
        assert bars[-1].close == 142.8
        assert bars[-1].volume == 5_300_000

        idx_bars = await adapter.fetch_ohlcv(
            "VNINDEX", date(2025, 12, 1), date(2025, 12, 20), is_index=True
        )
        assert len(idx_bars) == 2
        assert idx_bars[-1].ticker == "VNINDEX"
        assert idx_bars[-1].close == 1278.4


@pytest.mark.unit
async def test_fetch_vas_financial_statements_merges_is_bs_cf_by_year() -> None:
    """Adapter fetches IS, BS, and CF concurrently and merges them per fiscal year."""
    async with httpx.AsyncClient(transport=_build_mock_transport()) as client:
        adapter = VietnamMarketAdapter(client=client, min_request_interval=0.0)
        statements = await adapter.fetch_vas_statements("FPT", period="annual", limit=3)

        assert len(statements) == 1
        fy25 = statements[0]
        assert fy25.ticker == "FPT"
        assert fy25.fiscal_year == 2025
        assert fy25.fiscal_period == "FY"
        assert fy25.source == "VCI"
        assert fy25.income_statement["isa3"] == 70_112_825_100_710
        assert fy25.balance_sheet["bsa53"] == 88_141_991_634_625
        assert fy25.cash_flow["cfa19"] == -5_097_919_349_856


@pytest.mark.unit
async def test_fetch_company_info_and_hose_listings() -> None:
    """Adapter retrieves Vietnamese company metadata and filters real STOCK listings."""
    async with httpx.AsyncClient(transport=_build_mock_transport()) as client:
        adapter = VietnamMarketAdapter(client=client, min_request_interval=0.0)

        info = await adapter.fetch_company_info("FPT")
        assert info.ticker == "FPT"
        assert info.exchange == "HOSE"
        assert info.icb_sector == "Công nghệ Thông tin"
        assert info.is_financial_sector is False

        listings = await adapter.fetch_listed_stocks(exchange="HOSE")
        assert [c.ticker for c in listings] == ["FPT", "HPG"]


@pytest.mark.unit
async def test_adapter_retries_transient_http_500_then_succeeds() -> None:
    """Transient upstream 5xx responses are retried before succeeding."""
    attempts = 0

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, text="Service temporarily unavailable")
        return httpx.Response(
            200,
            json={
                "t": [1766016000],
                "o": [27.0],
                "h": [28.0],
                "l": [26.5],
                "c": [27.6],
                "v": [100],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(flaky_handler)) as client:
        adapter = VietnamMarketAdapter(
            client=client, min_request_interval=0.0, max_retries=2, backoff_base=0.0
        )
        bars = await adapter.fetch_ohlcv("HPG", date(2025, 12, 1), date(2025, 12, 20))
        assert attempts == 2
        assert len(bars) == 1
        assert bars[0].close == 27.6


@pytest.mark.unit
async def test_adapter_raises_market_data_error_when_exhausted() -> None:
    """Persistent upstream failure raises a typed MarketDataError instead of silent empty data."""

    def broken_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    async with httpx.AsyncClient(transport=httpx.MockTransport(broken_handler)) as client:
        adapter = VietnamMarketAdapter(
            client=client, min_request_interval=0.0, max_retries=1, backoff_base=0.0
        )
        with pytest.raises(MarketDataError, match="Failed to fetch"):
            await adapter.fetch_ohlcv("FPT", date(2025, 12, 1), date(2025, 12, 20))
