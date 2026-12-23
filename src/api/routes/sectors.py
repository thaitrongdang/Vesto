"""Sector Rotation RRG and VN30/HOSE Screener endpoints with Redis caching."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from pydantic import ValidationError
from sqlalchemy import func, select

from src.api.dependencies import ContainerDep, cache_get_json, cache_set_json
from src.api.schemas import (
    ScreenerItemResponse,
    ScreenerListResponse,
    SectorRRGItemResponse,
    SectorRRGListResponse,
)
from src.core.models import Company, FinancialSnapshot, SectorRRGSnapshot

router = APIRouter(prefix="/api/v1", tags=["market"])

RRG_CACHE_KEY = "vesto:sectors:rrg:latest"
RRG_CACHE_TTL_SECONDS = 300


@router.get("/sectors/rrg", response_model=SectorRRGListResponse)
async def get_sectors_rrg(
    response: Response,
    container: ContainerDep,
) -> SectorRRGListResponse:
    """Return latest Relative Rotation Graph (JdK RS-Ratio/Momentum + 5W trail) per ICB sector."""
    cached = await cache_get_json(container.redis, RRG_CACHE_KEY)
    if cached is not None:
        try:
            validated = SectorRRGListResponse.model_validate(cached)
            response.headers["X-Cache"] = "HIT"
            return validated
        except ValidationError:
            pass

    async with container.db.session() as session:
        latest_date = (
            await session.execute(select(func.max(SectorRRGSnapshot.snapshot_date)))
        ).scalar_one_or_none()

        if latest_date is None:
            response.headers["X-Cache"] = "MISS"
            return SectorRRGListResponse(snapshot_date=None, sectors=[])

        rows = (
            (
                await session.execute(
                    select(SectorRRGSnapshot)
                    .where(SectorRRGSnapshot.snapshot_date == latest_date)
                    .order_by(SectorRRGSnapshot.rs_ratio.desc())
                )
            )
            .scalars()
            .all()
        )

    payload = SectorRRGListResponse(
        snapshot_date=latest_date,
        sectors=[
            SectorRRGItemResponse(
                icb_sector=r.icb_sector,
                rs_ratio=r.rs_ratio,
                rs_momentum=r.rs_momentum,
                quadrant=r.quadrant,
                breadth_above_ma50=r.breadth_above_ma50,
                trail_5w=list(r.trail_5w or []),
            )
            for r in rows
        ],
    )
    await cache_set_json(
        container.redis,
        RRG_CACHE_KEY,
        payload.model_dump(mode="json"),
        ttl_seconds=RRG_CACHE_TTL_SECONDS,
    )
    response.headers["X-Cache"] = "MISS"
    return payload


@router.get("/screener", response_model=ScreenerListResponse)
async def get_screener(
    container: ContainerDep,
    sector: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ScreenerListResponse:
    """Return paginated Vietnamese equities enriched with VAS ratios & ICB RRG quadrant."""
    clean_sector = sector.strip() if sector and sector.strip() else None

    async with container.db.session() as session:
        count_stmt = select(func.count(Company.ticker))
        company_stmt = select(Company).order_by(Company.ticker.asc())
        if clean_sector is not None:
            count_stmt = count_stmt.where(Company.icb_sector == clean_sector)
            company_stmt = company_stmt.where(Company.icb_sector == clean_sector)

        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        page_companies = (
            (await session.execute(company_stmt.offset(offset).limit(limit))).scalars().all()
        )
        page_tickers = [c.ticker for c in page_companies]

        latest_rrg_date = (
            await session.execute(select(func.max(SectorRRGSnapshot.snapshot_date)))
        ).scalar_one_or_none()
        quadrant_by_sector: dict[str, str] = {}
        if latest_rrg_date is not None:
            rrg_rows = (
                (
                    await session.execute(
                        select(SectorRRGSnapshot).where(
                            SectorRRGSnapshot.snapshot_date == latest_rrg_date
                        )
                    )
                )
                .scalars()
                .all()
            )
            quadrant_by_sector = {r.icb_sector: r.quadrant for r in rrg_rows}

        latest_snap_by_ticker: dict[str, FinancialSnapshot] = {}
        if page_tickers:
            snaps = (
                (
                    await session.execute(
                        select(FinancialSnapshot)
                        .where(
                            FinancialSnapshot.ticker.in_(page_tickers),
                            FinancialSnapshot.fiscal_period == "FY",
                        )
                        .order_by(FinancialSnapshot.fiscal_year.desc())
                    )
                )
                .scalars()
                .all()
            )
            for snap in snaps:
                latest_snap_by_ticker.setdefault(snap.ticker, snap)

    items: list[ScreenerItemResponse] = []
    for comp in page_companies:
        latest_snap = latest_snap_by_ticker.get(comp.ticker)
        ratios = (
            latest_snap.computed_ratios
            if latest_snap and isinstance(latest_snap.computed_ratios, dict)
            else {}
        )
        red_flags = (
            latest_snap.red_flags if latest_snap and isinstance(latest_snap.red_flags, list) else []
        )
        items.append(
            ScreenerItemResponse(
                ticker=comp.ticker,
                exchange=comp.exchange,
                name=comp.name,
                icb_sector=comp.icb_sector,
                is_financial_sector=comp.is_financial_sector,
                sector_quadrant=quadrant_by_sector.get(comp.icb_sector),
                fiscal_year=latest_snap.fiscal_year if latest_snap else None,
                roe=ratios.get("roe"),
                gross_margin=ratios.get("gross_margin"),
                debt_to_equity=ratios.get("debt_to_equity"),
                revenue_yoy_growth=ratios.get("revenue_yoy_growth"),
                red_flags_count=len(red_flags),
            )
        )

    # Sort best ROE non-financials first on current page while keeping deterministic order
    items.sort(key=lambda r: (r.roe is not None, r.roe or -1.0, r.ticker), reverse=True)
    return ScreenerListResponse(
        total=total,
        limit=limit,
        offset=offset,
        sector_filter=clean_sector,
        items=items,
    )
