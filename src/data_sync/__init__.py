"""Vietnam market data adapters, RSS news aggregator, and scheduled sync services."""

from src.data_sync.market_adapter import MarketDataError, VietnamMarketAdapter
from src.data_sync.news_fetcher import VietnamNewsFetcher, compute_url_hash, detect_tickers
from src.data_sync.scheduler import (
    DEFAULT_VN30_NON_FINANCIAL_TICKERS,
    MarketSyncService,
    build_sync_scheduler,
)
from src.data_sync.schemas import CompanyInfo, NewsItem, OHLCVBar, RawVASPeriodData

__all__ = [
    "CompanyInfo",
    "DEFAULT_VN30_NON_FINANCIAL_TICKERS",
    "MarketDataError",
    "MarketSyncService",
    "NewsItem",
    "OHLCVBar",
    "RawVASPeriodData",
    "VietnamMarketAdapter",
    "VietnamNewsFetcher",
    "build_sync_scheduler",
    "compute_url_hash",
    "detect_tickers",
]
