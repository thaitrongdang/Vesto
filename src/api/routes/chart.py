"""TradingView Lightweight Charts v5 technical analysis endpoint with Redis caching."""

from __future__ import annotations

import asyncio
from typing import Annotated, cast

import polars as pl
from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import ValidationError
from sqlalchemy import func, select

from src.api.dependencies import ContainerDep, cache_get_json, cache_set_json
from src.api.schemas import (
    TICKER_PATH_PATTERN,
    ChartCandlePoint,
    ChartPayloadResponse,
    TimeframeParam,
)
from src.core.models import Company, FinancialSnapshot, OHLCVDaily, SectorRRGSnapshot
from src.data_sync.schemas import OHLCVBar
from src.quant_fa.schemas import ComputedVASRatios, FinancialAnalysisResult, RedFlag
from src.quant_ta.engine import run_technical_analysis
from src.quant_ta.schemas import RRGQuadrant

router = APIRouter(prefix="/api/v1", tags=["chart"])

CHART_CACHE_TTL_SECONDS = 300
MIN_OHLCV_BARS_REQUIRED = 60
MAX_OHLCV_BARS_FETCH = 800


def _resample_weekly_candles(bars: list[OHLCVBar]) -> list[ChartCandlePoint]:
    df = pl.DataFrame(
        {
            "trade_date": [b.trade_date for b in bars],
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars],
        }
    ).sort("trade_date")

    weekly = (
        df.group_by_dynamic("trade_date", every="1w")
        .agg(
            pl.col("open").first().alias("open"),
            pl.col("high").max().alias("high"),
            pl.col("low").min().alias("low"),
            pl.col("close").last().alias("close"),
            pl.col("volume").sum().alias("volume"),
            pl.col("trade_date").last().alias("bar_date"),
        )
        .sort("bar_date")
    )
    return [
        ChartCandlePoint(
            time=row["bar_date"].isoformat(),
            open=round(float(row["open"]), 2),
            high=round(float(row["high"]), 2),
            low=round(float(row["low"]), 2),
            close=round(float(row["close"]), 2),
            volume=int(row["volume"]),
        )
        for row in weekly.iter_rows(named=True)
    ]


@router.get("/chart/{ticker}", response_model=ChartPayloadResponse)
async def get_chart_payload(
    response: Response,
    container: ContainerDep,
    ticker: Annotated[str, Path(pattern=TICKER_PATH_PATTERN)],
    tf: Annotated[TimeframeParam, Query()] = "1D",
) -> ChartPayloadResponse:
    """Return TradingView Lightweight Charts v5 OHLCV + Ichimoku + Pivots + VSA + ATR setup."""
    clean_ticker = ticker.strip().upper()
    cache_key = f"vesto:chart:{clean_ticker}:{tf}"

    cached = await cache_get_json(container.redis, cache_key)
    if cached is not None:
        try:
            validated = ChartPayloadResponse.model_validate(cached)
            response.headers["X-Cache"] = "HIT"
            return validated
        except ValidationError:
            pass

    async with container.db.session() as session:
        ohlcv_desc = (
            (
                await session.execute(
                    select(OHLCVDaily)
                    .where(OHLCVDaily.ticker == clean_ticker)
                    .order_by(OHLCVDaily.trade_date.desc())
                    .limit(MAX_OHLCV_BARS_FETCH)
                )
            )
            .scalars()
            .all()
        )
        ohlcv_rows = list(reversed(ohlcv_desc))
        if not ohlcv_rows:
            raise HTTPException(
                status_code=404,
                detail=f"No OHLCV price history found for ticker '{clean_ticker}'.",
            )
        if len(ohlcv_rows) < MIN_OHLCV_BARS_REQUIRED:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Insufficient OHLCV history for '{clean_ticker}' "
                    f"({len(ohlcv_rows)} bars; minimum {MIN_OHLCV_BARS_REQUIRED} required)."
                ),
            )

        company = await session.get(Company, clean_ticker)
        sector_quadrant: RRGQuadrant | None = None
        if company is not None:
            latest_rrg_date = (
                await session.execute(select(func.max(SectorRRGSnapshot.snapshot_date)))
            ).scalar_one_or_none()
            if latest_rrg_date is not None:
                rrg_row = (
                    await session.execute(
                        select(SectorRRGSnapshot).where(
                            SectorRRGSnapshot.snapshot_date == latest_rrg_date,
                            SectorRRGSnapshot.icb_sector == company.icb_sector,
                        )
                    )
                ).scalar_one_or_none()
                if rrg_row is not None and rrg_row.quadrant in {
                    "LEADING",
                    "IMPROVING",
                    "WEAKENING",
                    "LAGGING",
                }:
                    sector_quadrant = cast(RRGQuadrant, rrg_row.quadrant)

        latest_snap = (
            await session.execute(
                select(FinancialSnapshot)
                .where(
                    FinancialSnapshot.ticker == clean_ticker,
                    FinancialSnapshot.fiscal_period == "FY",
                )
                .order_by(FinancialSnapshot.fiscal_year.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    bars = [
        OHLCVBar(
            ticker=row.ticker,
            trade_date=row.trade_date,
            open=row.open,
            high=row.high,
            low=row.low,
            close=row.close,
            volume=row.volume,
        )
        for row in ohlcv_rows
    ]

    fa_result: FinancialAnalysisResult | None = None
    if latest_snap is not None:
        fa_result = FinancialAnalysisResult(
            ticker=clean_ticker,
            fiscal_year=latest_snap.fiscal_year,
            fiscal_period="FY",
            strategy_name="NonFinancialVASStrategy",
            is_supported=not (company.is_financial_sector if company else False),
            ratios=ComputedVASRatios.model_validate(latest_snap.computed_ratios or {}),
            red_flags=[RedFlag.model_validate(rf) for rf in (latest_snap.red_flags or [])],
        )

    ta_report = await asyncio.to_thread(
        run_technical_analysis,
        clean_ticker,
        bars,
        sector_quadrant=sector_quadrant,
        fa_result=fa_result,
    )

    candles = (
        await asyncio.to_thread(_resample_weekly_candles, bars)
        if tf == "1W"
        else [
            ChartCandlePoint(
                time=b.trade_date.isoformat(),
                open=round(b.open, 2),
                high=round(b.high, 2),
                low=round(b.low, 2),
                close=round(b.close, 2),
                volume=b.volume,
            )
            for b in bars
        ]
    )

    payload = ChartPayloadResponse(
        ticker=clean_ticker,
        timeframe=tf,
        as_of_date=ta_report.as_of_date,
        sector_quadrant=ta_report.sector_quadrant,
        candles=candles,
        cycle=ta_report.cycle.model_dump(mode="json"),
        ichimoku=ta_report.ichimoku.model_dump(mode="json"),
        vsa_markers=[s.model_dump(mode="json") for s in ta_report.recent_vsa_signals],
        trade_setup=ta_report.trade_setup.model_dump(mode="json"),
        confluence_rating=ta_report.confluence_rating,
        confluence_reasons=ta_report.confluence_reasons,
        disclaimer=ta_report.disclaimer,
    )
    await cache_set_json(
        container.redis,
        cache_key,
        payload.model_dump(mode="json"),
        ttl_seconds=CHART_CACHE_TTL_SECONDS,
    )
    response.headers["X-Cache"] = "MISS"
    return payload
