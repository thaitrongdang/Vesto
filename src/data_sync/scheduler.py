"""Idempotent market data sync service and APScheduler cron factory (Asia/Ho_Chi_Minh)."""

from __future__ import annotations

from datetime import date, timedelta
from zoneinfo import ZoneInfo

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from src.core.database import DatabaseManager
from src.core.models import Company, FinancialSnapshot, NewsArticle, OHLCVDaily
from src.data_sync.market_adapter import VietnamMarketAdapter
from src.data_sync.news_fetcher import VietnamNewsFetcher
from src.quant_fa.strategies import select_financial_strategy
from src.quant_fa.vas_mapper import map_raw_vas_statement

logger = structlog.get_logger(__name__)

VN_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_VN30_NON_FINANCIAL_TICKERS: tuple[str, ...] = (
    "FPT",
    "HPG",
    "MWG",
    "VNM",
    "PNJ",
    "DGC",
    "MSN",
    "GAS",
)


class MarketSyncService:
    """Coordinates idempotent persistence of OHLCV bars, VAS snapshots, and RSS news."""

    def __init__(
        self,
        *,
        db: DatabaseManager,
        adapter: VietnamMarketAdapter,
        news_fetcher: VietnamNewsFetcher,
    ) -> None:
        self._db = db
        self._adapter = adapter
        self._news_fetcher = news_fetcher

    async def sync_ticker_financials(self, ticker: str, *, years_limit: int = 3) -> int:
        """Fetch company profile + VAS statements, compute ratios/red flags, and upsert cleanly."""
        clean_ticker = ticker.strip().upper()
        info = await self._adapter.fetch_company_info(clean_ticker)
        raw_periods = await self._adapter.fetch_vas_statements(
            clean_ticker, period="annual", limit=years_limit
        )
        strategy = select_financial_strategy(
            is_financial_sector=info.is_financial_sector,
            icb_sector=info.icb_sector,
        )

        # Sort ascending so each year receives its previous fiscal year for YoY calculations
        ordered = sorted(raw_periods, key=lambda p: (p.fiscal_year, p.fiscal_period))
        normalized = [map_raw_vas_statement(p) for p in ordered]

        upserted = 0
        async with self._db.session() as session:
            existing_company = await session.get(Company, clean_ticker)
            if existing_company is None:
                session.add(
                    Company(
                        ticker=info.ticker,
                        exchange=info.exchange,
                        name=info.name,
                        icb_sector=info.icb_sector,
                        is_financial_sector=info.is_financial_sector,
                        default_peer_ticker=info.default_peer_ticker,
                    )
                )
            else:
                existing_company.exchange = info.exchange
                existing_company.name = info.name
                existing_company.icb_sector = info.icb_sector
                existing_company.is_financial_sector = info.is_financial_sector
                existing_company.default_peer_ticker = info.default_peer_ticker

            await session.flush()

            for idx, curr_stmt in enumerate(normalized):
                prev_stmt = normalized[idx - 1] if idx > 0 else None
                analysis = strategy.evaluate(curr_stmt, prev_stmt)

                stmt_query = select(FinancialSnapshot).where(
                    FinancialSnapshot.ticker == clean_ticker,
                    FinancialSnapshot.fiscal_year == curr_stmt.fiscal_year,
                    FinancialSnapshot.fiscal_period == curr_stmt.fiscal_period,
                )
                existing_snap = (await session.execute(stmt_query)).scalar_one_or_none()
                ratios_dict = analysis.ratios.model_dump() if analysis.ratios else {}
                flags_list = [flag.model_dump() for flag in analysis.red_flags]
                raw_dict = curr_stmt.model_dump()

                if existing_snap is None:
                    session.add(
                        FinancialSnapshot(
                            ticker=clean_ticker,
                            fiscal_year=curr_stmt.fiscal_year,
                            fiscal_period=curr_stmt.fiscal_period,
                            source=curr_stmt.source,
                            raw_vas_statements=raw_dict,
                            computed_ratios=ratios_dict,
                            red_flags=flags_list,
                        )
                    )
                else:
                    existing_snap.raw_vas_statements = raw_dict
                    existing_snap.computed_ratios = ratios_dict
                    existing_snap.red_flags = flags_list
                upserted += 1

        logger.info("synced_ticker_financials", ticker=clean_ticker, periods=upserted)
        return upserted

    async def sync_ticker_ohlcv(
        self,
        ticker: str,
        start_date: date,
        end_date: date,
        *,
        is_index: bool = False,
    ) -> int:
        """Fetch OHLCV bars and upsert into ohlcv_daily idempotently."""
        bars = await self._adapter.fetch_ohlcv(
            ticker, start_date, end_date, resolution="1D", is_index=is_index
        )
        if not bars:
            return 0

        upserted = 0
        async with self._db.session() as session:
            for bar in bars:
                existing = await session.get(OHLCVDaily, (bar.ticker, bar.trade_date))
                if existing is None:
                    session.add(
                        OHLCVDaily(
                            ticker=bar.ticker,
                            trade_date=bar.trade_date,
                            open=bar.open,
                            high=bar.high,
                            low=bar.low,
                            close=bar.close,
                            volume=bar.volume,
                        )
                    )
                else:
                    existing.open = bar.open
                    existing.high = bar.high
                    existing.low = bar.low
                    existing.close = bar.close
                    existing.volume = bar.volume
                upserted += 1

        logger.info("synced_ticker_ohlcv", ticker=ticker.upper(), bars=upserted)
        return upserted

    async def sync_latest_news(self, *, extra_tickers: set[str] | None = None) -> int:
        """Fetch Vietnamese RSS feeds and insert only unseen articles (dedup by url_hash)."""
        items = await self._news_fetcher.fetch_latest_news(extra_tickers=extra_tickers)
        if not items:
            return 0

        hashes = [item.url_hash for item in items]
        inserted = 0
        async with self._db.session() as session:
            existing_hashes = set(
                (
                    await session.execute(
                        select(NewsArticle.url_hash).where(NewsArticle.url_hash.in_(hashes))
                    )
                )
                .scalars()
                .all()
            )
            for item in items:
                if item.url_hash in existing_hashes:
                    continue
                session.add(
                    NewsArticle(
                        ticker=item.ticker,
                        url_hash=item.url_hash,
                        title=item.title,
                        summary=item.summary,
                        source=item.source,
                        published_at=item.published_at,
                        url=item.url,
                    )
                )
                inserted += 1

        logger.info("synced_vn_news", fetched=len(items), inserted=inserted)
        return inserted

    async def run_daily_hose_sync(self, tickers: list[str] | tuple[str, ...]) -> None:
        """Scheduled 15:15 Mon-Fri job syncing VNINDEX + tracked equities OHLCV."""
        today = date.today()
        start = today - timedelta(days=14)
        await self.sync_ticker_ohlcv("VNINDEX", start, today, is_index=True)
        for ticker in tickers:
            try:
                await self.sync_ticker_ohlcv(ticker, start, today)
            except Exception as exc:
                logger.warning("daily_ohlcv_ticker_failed", ticker=ticker, error=str(exc))


def build_sync_scheduler(
    sync_service: MarketSyncService,
    *,
    tracked_tickers: list[str] | tuple[str, ...] = DEFAULT_VN30_NON_FINANCIAL_TICKERS,
) -> AsyncIOScheduler:
    """Create an AsyncIOScheduler with 15:15 Mon-Fri HOSE OHLCV sync and 30-min News sync."""
    scheduler = AsyncIOScheduler(timezone=VN_TIMEZONE)

    scheduler.add_job(
        sync_service.run_daily_hose_sync,
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=15, timezone=VN_TIMEZONE),
        args=[list(tracked_tickers)],
        id="daily_hose_ohlcv_sync",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )

    scheduler.add_job(
        sync_service.sync_latest_news,
        trigger=IntervalTrigger(minutes=30, timezone=VN_TIMEZONE),
        kwargs={"extra_tickers": set(tracked_tickers)},
        id="periodic_vn_news_sync",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    return scheduler
