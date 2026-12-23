"""Forensic analysis modules: Semantic YoY BCTC Diff and Quantitative ICB Peer Comparator."""

from __future__ import annotations

from src.forensic.peer_compare import (
    PEER_METRIC_SPECS,
    PeerComparisonError,
    build_peer_comparison_matrix,
    compare_peers_from_db,
)
from src.forensic.schemas import (
    DiffChangeType,
    DiffSeverity,
    FilingChunkInput,
    PeerCompanySnapshot,
    PeerCompanySummary,
    PeerComparisonReport,
    PeerMetricRow,
    YoYDiffItem,
    YoYDiffReport,
    YoYDiffSummaryItem,
)
from src.forensic.yoy_diff import (
    ForensicYoYDiffEngine,
    GeminiDiffSummarizer,
    OpenAIDiffSummarizer,
)

__all__ = [
    "PEER_METRIC_SPECS",
    "DiffChangeType",
    "DiffSeverity",
    "FilingChunkInput",
    "ForensicYoYDiffEngine",
    "GeminiDiffSummarizer",
    "OpenAIDiffSummarizer",
    "PeerCompanySnapshot",
    "PeerCompanySummary",
    "PeerComparisonError",
    "PeerComparisonReport",
    "PeerMetricRow",
    "YoYDiffItem",
    "YoYDiffReport",
    "YoYDiffSummaryItem",
    "build_peer_comparison_matrix",
    "compare_peers_from_db",
]
