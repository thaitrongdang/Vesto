"""Unit tests validating the VN-FinBench-50 curated Vietnamese BCTC benchmark dataset (Task 28)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from evaluation.schemas import BenchmarkDataset, load_vn_finbench_50

DATASET_PATH = Path("evaluation/datasets/vn_finbench_50.json")


@pytest.mark.unit
def test_vn_finbench_50_validates_schema_and_exact_category_balance() -> None:
    """VN-FinBench-50 must contain exactly 50 unique, balanced items matching Blueprint v3 spec."""
    dataset: BenchmarkDataset = load_vn_finbench_50(DATASET_PATH)

    assert dataset.version == "1.0.0"
    assert len(dataset.items) == 50

    ids = [item.item_id for item in dataset.items]
    assert len(set(ids)) == 50, "Every benchmark item_id must be unique"

    # Exact Blueprint v3 category split: 15 table + 15 ratio + 12 footnote + 8 unanswerable traps
    cat_counts = Counter(item.category for item in dataset.items)
    assert cat_counts == {
        "table_lookup": 15,
        "vas_ratio": 15,
        "footnote_risk": 12,
        "unanswerable_trap": 8,
    }

    # Even ticker balance across all 5 VN30 non-financial corporations (10 each)
    ticker_counts = Counter(item.ticker for item in dataset.items)
    assert ticker_counts == {
        "FPT": 10,
        "HPG": 10,
        "MWG": 10,
        "VNM": 10,
        "PNJ": 10,
    }

    # Trap items require expected_refusal=True; answerable items require expected_refusal=False
    for item in dataset.items:
        if item.category == "unanswerable_trap":
            assert item.expected_refusal is True
            assert item.expected_numbers == []
        else:
            assert item.expected_refusal is False
            assert item.source_page >= 1
            assert item.source_chunk_id
            assert item.evidence_markdown.strip()
        if item.category in {"table_lookup", "vas_ratio"}:
            assert len(item.expected_numbers) >= 1
