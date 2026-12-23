"""Dual Evaluation Benchmarks API serving VN-FinBench-50 Ablation & 3Y VN30 TA Backtest JSON."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from evaluation.run_ablation import (
    DEFAULT_DATASET_PATH,
    DEFAULT_OUTPUT_JSON,
    run_four_tier_ablation,
)
from evaluation.schemas import AblationReport, TABacktestReport, load_vn_finbench_50

router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])

TA_BACKTEST_REPORT_PATH = Path("evaluation/ta_backtest_report.json")


class DualBenchmarkReportResponse(BaseModel):
    """Unified payload consumed by Tab 4 (Dual Evaluation Dashboard)."""

    ablation: AblationReport
    ta_backtest: TABacktestReport | None = None


def _load_or_compute_benchmarks_sync() -> DualBenchmarkReportResponse:
    if DEFAULT_OUTPUT_JSON.exists():
        ablation = AblationReport.model_validate(
            json.loads(DEFAULT_OUTPUT_JSON.read_text(encoding="utf-8"))
        )
    else:
        dataset = load_vn_finbench_50(DEFAULT_DATASET_PATH)
        ablation = run_four_tier_ablation(dataset)

    ta_backtest: TABacktestReport | None = None
    if TA_BACKTEST_REPORT_PATH.exists():
        ta_backtest = TABacktestReport.model_validate(
            json.loads(TA_BACKTEST_REPORT_PATH.read_text(encoding="utf-8"))
        )

    return DualBenchmarkReportResponse(ablation=ablation, ta_backtest=ta_backtest)


@router.get("/report", response_model=DualBenchmarkReportResponse)
async def get_dual_benchmarks_report() -> DualBenchmarkReportResponse:
    """Return official VN-FinBench-50 4-tier ablation and 3-year VN30 TA walk-forward backtest."""
    return await asyncio.to_thread(_load_or_compute_benchmarks_sync)
