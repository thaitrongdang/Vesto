"""Forensic YoY BCTC Diff and Deterministic ICB Peer Comparison endpoints."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from src.api.dependencies import ContainerDep
from src.api.schemas import TICKER_PATH_PATTERN
from src.forensic.peer_compare import PeerComparisonError, compare_peers_from_db
from src.forensic.schemas import PeerComparisonReport, YoYDiffReport
from src.forensic.yoy_diff import ForensicYoYDiffEngine

router = APIRouter(prefix="/api/v1/forensic", tags=["forensic"])

_TICKER_TOKEN_RE = re.compile(r"^[A-Z0-9]{2,10}$")


@router.get("/{ticker}/diff", response_model=YoYDiffReport)
async def get_forensic_yoy_diff(
    container: ContainerDep,
    ticker: Annotated[str, Path(pattern=TICKER_PATH_PATTERN)],
    base_year: Annotated[int, Query(ge=2015, le=2035)] = 2024,
    compare_year: Annotated[int, Query(ge=2016, le=2036)] = 2025,
    force_refresh: bool = False,
) -> YoYDiffReport:
    """Return cached or freshly aligned semantic YoY footnote diff between two fiscal years."""
    if compare_year <= base_year:
        raise HTTPException(
            status_code=422,
            detail=f"compare_year ({compare_year}) must be strictly greater than base_year ({base_year}).",
        )

    engine = container.forensic_diff_engine or ForensicYoYDiffEngine(db=container.db)
    try:
        report: YoYDiffReport = await engine.get_or_compute_diff(
            ticker=ticker.strip().upper(),
            base_year=base_year,
            compare_year=compare_year,
            force_refresh=force_refresh,
        )
        return report
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/peers", response_model=PeerComparisonReport)
async def get_forensic_peer_comparison(
    container: ContainerDep,
    tickers: Annotated[str, Query(min_length=4, max_length=80)],
    year: Annotated[int, Query(ge=2015, le=2035)] = 2025,
    period: Annotated[str, Query(pattern=r"^(FY|Q1|Q2|Q3|Q4)$")] = "FY",
) -> PeerComparisonReport:
    """Compare 2-5 ICB peers deterministically from persisted VAS `financial_snapshots`."""
    parsed = [part.strip().upper() for part in tickers.split(",") if part.strip()]
    if not parsed or any(not _TICKER_TOKEN_RE.match(tk) for tk in parsed):
        raise HTTPException(
            status_code=422,
            detail="Invalid ticker list. Provide 2 to 5 comma-separated symbols (e.g. FPT,CMG).",
        )

    try:
        return await compare_peers_from_db(
            db=container.db,
            tickers=parsed,
            fiscal_year=year,
            fiscal_period=period,
        )
    except PeerComparisonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
