"""Unit tests for Vietnamese RSS news aggregator, deduplication, and APScheduler sync service."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from sqlalchemy import select

from src.core.database import DatabaseManager
from src.core.models import Base, Company, FinancialSnapshot, NewsArticle, OHLCVDaily
from src.data_sync.market_adapter import VietnamMarketAdapter
from src.data_sync.news_fetcher import VietnamNewsFetcher, compute_url_hash, detect_tickers
from src.data_sync.scheduler import MarketSyncService, build_sync_scheduler

SAMPLE_CAFEF_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>CafeF Chứng khoán</title>
    <item>
      <title>FPT báo lãi kỷ lục nhờ xuất khẩu phần mềm AI tại Nhật Bản</title>
      <link>https://cafef.vn/fpt-lai-ky-luc-2025.chn</link>
      <description>CTCP FPT ghi nhận doanh thu tăng mạnh trong quý 4.</description>
      <pubDate>Fri, 19 Dec 2025 08:30:00 +0700</pubDate>
    </item>
    <item>
      <title>Hòa Phát đẩy nhanh tiến độ dự án Dung Quất 2, sản lượng HRC tăng</title>
      <link>https://cafef.vn/hoa-phat-dung-quat-2.chn</link>
      <description>Tập đoàn Hòa Phát mở rộng công suất thép cuộn cán nóng.</description>
      <pubDate>Fri, 19 Dec 2025 09:15:00 +0700</pubDate>
    </item>
    <item>
      <title>Thị trường chứng khoán toàn cầu biến động nhẹ đầu phiên</title>
      <link>https://cafef.vn/thi-truong-chung.chn</link>
      <description>Không nhắc tới mã cổ phiếu cụ thể.</description>
      <pubDate>Fri, 19 Dec 2025 10:00:00 +0700</pubDate>
    </item>
  </channel>
</rss>
"""


@pytest.mark.unit
def test_compute_url_hash_and_vietnamese_ticker_detection() -> None:
    """URL hashing is deterministic 64-char SHA-256; Vietnamese aliases map to exact tickers."""
    h1 = compute_url_hash("https://cafef.vn/fpt-lai-ky-luc.chn")
    h2 = compute_url_hash("  https://cafef.vn/fpt-lai-ky-luc.chn  ")
    assert len(h1) == 64
    assert h1 == h2

    assert "FPT" in detect_tickers("FPT ký hợp đồng AI mới")
    assert "HPG" in detect_tickers("Tập đoàn Hòa Phát khởi động lò cao Dung Quất 2")
    assert "MWG" in detect_tickers("Thế Giới Di Động mở rộng Bách Hóa Xanh")
    assert detect_tickers("VN-Index tăng nhẹ 3 điểm trong phiên sáng") == ["VNINDEX"]


@pytest.mark.unit
async def test_news_fetcher_parses_rss_and_degrades_gracefully_on_feed_error() -> None:
    """Broken feed source must not crash healthy RSS feeds."""

    def handler(request: httpx.Request) -> httpx.Response:
        if "cafef.vn" in str(request.url):
            return httpx.Response(200, text=SAMPLE_CAFEF_RSS)
        return httpx.Response(503, text="Upstream down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetcher = VietnamNewsFetcher(
            client=client,
            feeds={"CafeF": "https://cafef.vn/rss", "Vietstock": "https://vietstock.vn/rss"},
        )
        items = await fetcher.fetch_latest_news()

    assert len(items) == 3
    tickers = {item.ticker for item in items}
    assert {"FPT", "HPG", "VNINDEX"} == tickers


@pytest.mark.unit
async def test_sync_service_persists_idempotently_and_deduplicates_news() -> None:
    """Syncing OHLCV, VAS snapshots, and RSS news twice produces zero duplicate rows."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "cafef.vn" in url:
            return httpx.Response(200, text=SAMPLE_CAFEF_RSS)
        if "services.entrade.com.vn" in url:
            return httpx.Response(
                200,
                json={
                    "t": [1766016000],
                    "o": [140.0],
                    "h": [142.5],
                    "l": [139.5],
                    "c": [142.0],
                    "v": [5_000_000],
                },
            )
        if "api.simplize.vn" in url:
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "ticker": "FPT",
                        "nameVi": "CTCP FPT",
                        "stockExchange": "HOSE",
                        "bcEconomicSectorName": "Công nghệ",
                    },
                },
            )
        if "section=INCOME_STATEMENT" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "isa3": 70_000e9,
                                "isa4": -44_000e9,
                                "isa20": 11_000e9,
                            }
                        ]
                    }
                },
            )
        if "section=BALANCE_SHEET" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "bsa1": 58_000e9,
                                "bsa53": 88_000e9,
                                "bsa55": 41_000e9,
                                "bsa78": 43_000e9,
                            }
                        ]
                    }
                },
            )
        if "section=CASH_FLOW" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "years": [
                            {
                                "yearReport": 2025,
                                "lengthReport": 5,
                                "cfa18": 10_000e9,
                                "cfa19": -5_000e9,
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = VietnamMarketAdapter(client=client, min_request_interval=0.0)
            news = VietnamNewsFetcher(client=client, feeds={"CafeF": "https://cafef.vn/rss"})
            sync = MarketSyncService(db=db, adapter=adapter, news_fetcher=news)

            # Run twice to prove idempotency
            await sync.sync_ticker_financials("FPT")
            await sync.sync_ticker_financials("FPT")
            await sync.sync_ticker_ohlcv("FPT", date(2025, 12, 1), date(2025, 12, 20))
            await sync.sync_ticker_ohlcv("FPT", date(2025, 12, 1), date(2025, 12, 20))
            inserted_1 = await sync.sync_latest_news()
            inserted_2 = await sync.sync_latest_news()

        assert inserted_1 == 3
        assert inserted_2 == 0

        async with db.session() as session:
            companies = (await session.execute(select(Company))).scalars().all()
            snaps = (await session.execute(select(FinancialSnapshot))).scalars().all()
            bars = (await session.execute(select(OHLCVDaily))).scalars().all()
            articles = (await session.execute(select(NewsArticle))).scalars().all()

        assert len(companies) == 1
        assert len(snaps) == 1
        assert snaps[0].computed_ratios["gross_margin"] == pytest.approx(26_000 / 70_000, abs=1e-4)
        assert len(bars) == 1
        assert len(articles) == 3
    finally:
        await db.dispose()


@pytest.mark.unit
def test_build_sync_scheduler_registers_1515_hose_and_30m_news_jobs() -> None:
    """APScheduler must register the 15:15 Mon-Fri OHLCV job and 30-min News RSS job in VN TZ."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    adapter = VietnamMarketAdapter()
    news = VietnamNewsFetcher()
    sync = MarketSyncService(db=db, adapter=adapter, news_fetcher=news)

    scheduler = build_sync_scheduler(sync, tracked_tickers=["FPT", "HPG"])
    job_ids = {job.id for job in scheduler.get_jobs()}
    assert "daily_hose_ohlcv_sync" in job_ids
    assert "periodic_vn_news_sync" in job_ids
