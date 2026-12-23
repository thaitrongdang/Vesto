"""Deterministic Vietnam Accounting Standards (VAS) fundamental intelligence engine."""

from src.quant_fa.ratio_calculator import calculate_vas_ratios, safe_divide
from src.quant_fa.schemas import (
    ComputedVASRatios,
    FinancialAnalysisResult,
    NormalizedVASStatement,
    RedFlag,
)
from src.quant_fa.strategies import (
    BankVASStrategy,
    FinancialAnalysisStrategy,
    NonFinancialVASStrategy,
    select_financial_strategy,
)
from src.quant_fa.vas_mapper import map_raw_vas_statement

__all__ = [
    "BankVASStrategy",
    "ComputedVASRatios",
    "FinancialAnalysisResult",
    "FinancialAnalysisStrategy",
    "NonFinancialVASStrategy",
    "NormalizedVASStatement",
    "RedFlag",
    "calculate_vas_ratios",
    "map_raw_vas_statement",
    "safe_divide",
    "select_financial_strategy",
]
