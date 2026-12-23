"""Pydantic v2 schemas for VN-FinBench-50 dataset, 4-Tier Ablation, and TA Walk-Forward Backtest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

BenchmarkCategory = Literal["table_lookup", "vas_ratio", "footnote_risk", "unanswerable_trap"]


class ExpectedNumber(BaseModel):
    """Exact numerical ground truth for deterministic Numerical Exact-Match scoring."""

    metric: str
    value: float
    unit: Literal["billion_vnd", "percent", "times", "bps", "ratio"]
    tolerance_rel: float = Field(default=0.005, ge=0.0, le=0.05)


class BenchmarkItem(BaseModel):
    """Single audited Vietnamese BCTC benchmark question in VN-FinBench-50."""

    item_id: str = Field(..., pattern=r"^VNFB-\d{3}$")
    ticker: Literal["FPT", "HPG", "MWG", "VNM", "PNJ"]
    company_name: str
    fiscal_year: int = Field(default=2025, ge=2020, le=2030)
    category: BenchmarkCategory
    question: str = Field(..., min_length=10)
    ground_truth_answer: str = Field(..., min_length=5)
    expected_numbers: list[ExpectedNumber] = Field(default_factory=list)
    expected_refusal: bool = False
    source_page: int = Field(default=0, ge=0)
    source_chunk_id: str = ""
    section_title: str = ""
    evidence_markdown: str = ""
    fa_ratios_truth: dict[str, float] = Field(default_factory=dict)


class BenchmarkDataset(BaseModel):
    """Top-level container for VN-FinBench-50."""

    name: str = "VN-FinBench-50"
    version: str = "1.0.0"
    description: str
    data_source: str
    items: list[BenchmarkItem] = Field(..., min_length=50, max_length=50)


class TierMetrics(BaseModel):
    """5-axis evaluation metrics for one architecture tier on VN-FinBench-50."""

    tier_id: str
    tier_name: str
    faithfulness: float = Field(..., ge=0.0, le=1.0)
    numerical_exact_match: float = Field(..., ge=0.0, le=1.0)
    context_recall: float = Field(..., ge=0.0, le=1.0)
    unanswerable_refusal_rate: float = Field(..., ge=0.0, le=1.0)
    p95_latency_ms: float = Field(..., ge=0.0)
    est_cost_per_query_usd: float = Field(..., ge=0.0)
    stage1_errors_intercepted: int = Field(default=0, ge=0)


class AblationReport(BaseModel):
    """4-tier ablation study report consumed by CI eval-gate and Frontend Tab 4."""

    dataset_name: str = "VN-FinBench-50"
    dataset_version: str = "1.0.0"
    total_questions: int = 50
    mode: Literal["deterministic_offline", "live_llm"] = "deterministic_offline"
    generated_at: str
    thresholds: dict[str, float]
    all_thresholds_passed: bool
    tiers: list[TierMetrics]


class BacktestTradeRecord(BaseModel):
    """Single walk-forward simulated HOSE trade (T+1 open entry, T+2.5 settlement, net 0.25%)."""

    ticker: str
    signal_date: str
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    stop_loss: float
    target_1: float
    exit_reason: Literal["TARGET_HIT", "STOP_LOSS", "TREND_EXIT", "END_OF_SAMPLE"]
    gross_return_pct: float
    net_return_pct: float
    holding_bars: int


class EquityCurvePoint(BaseModel):
    date: str
    strategy_equity: float
    vnindex_equity: float


class TABacktestReport(BaseModel):
    """3-Year VN30 Walk-Forward TA Backtest summary (zero look-ahead, net 0.25% VN fees/tax)."""

    universe: list[str]
    start_date: str
    end_date: str
    data_source: str
    round_trip_cost_pct: float = 0.25
    settlement_rule: str = "T+2.5 (min 3 trading sessions)"
    execution_rule: str = "Signal at close(T) -> Entry at open(T+1) -> Zero Look-Ahead"
    total_trades: int
    win_rate: float
    avg_win_pct: float
    avg_loss_pct: float
    expectancy_pct: float
    profit_factor: float
    total_return_pct: float
    max_drawdown_pct: float
    benchmark_vnindex_return_pct: float
    benchmark_vnindex_max_drawdown_pct: float
    equity_curve: list[EquityCurvePoint] = Field(default_factory=list)
    sample_trades: list[BacktestTradeRecord] = Field(default_factory=list)
    disclaimer: str = (
        "Kết quả kiểm thử quá khứ (Walk-Forward Backtest) đã trừ 0.25% phí/thuế HOSE & quy tắc "
        "T+2.5 chỉ nhằm mục đích kiểm định định lượng, không đảm bảo lợi nhuận tương lai."
    )


def load_vn_finbench_50(path: Path | str) -> BenchmarkDataset:
    """Load and strictly validate VN-FinBench-50 JSON against BenchmarkDataset schema."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return BenchmarkDataset.model_validate(raw)
