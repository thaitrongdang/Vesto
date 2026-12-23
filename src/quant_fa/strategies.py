"""Strategy Pattern separating Non-Financial VAS analysis from Banks/Financial Institutions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from src.data_sync.market_adapter import is_financial_sector_name
from src.quant_fa.schemas import (
    ComputedVASRatios,
    FinancialAnalysisResult,
    NormalizedVASStatement,
    RedFlag,
)

RatioCalculatorFn = Callable[
    [NormalizedVASStatement, NormalizedVASStatement | None],
    tuple[ComputedVASRatios, list[RedFlag]],
]


class FinancialAnalysisStrategy(ABC):
    """Abstract strategy contract for sector-appropriate VAS financial evaluation."""

    name: str

    @abstractmethod
    def evaluate(
        self,
        current: NormalizedVASStatement,
        previous: NormalizedVASStatement | None = None,
    ) -> FinancialAnalysisResult:
        """Compute deterministic ratios and red flags for the given period."""


class NonFinancialVASStrategy(FinancialAnalysisStrategy):
    """Standard VAS strategy for VN30 Non-Financial corporations (IT, Steel, Retail, Chemicals)."""

    name = "NonFinancialVASStrategy"

    def __init__(self, calculator: RatioCalculatorFn | None = None) -> None:
        self._calculator = calculator

    def evaluate(
        self,
        current: NormalizedVASStatement,
        previous: NormalizedVASStatement | None = None,
    ) -> FinancialAnalysisResult:
        ratios: ComputedVASRatios | None = None
        red_flags: list[RedFlag] = []
        if self._calculator is not None:
            ratios, red_flags = self._calculator(current, previous)
        return FinancialAnalysisResult(
            ticker=current.ticker,
            fiscal_year=current.fiscal_year,
            fiscal_period=current.fiscal_period,
            strategy_name=self.name,
            is_supported=True,
            statement=current,
            ratios=ratios,
            red_flags=red_flags,
        )


class BankVASStrategy(FinancialAnalysisStrategy):
    """V1 compliance guard preventing non-financial formulas from running on Banks/Insurance.

    V2 will implement dedicated bank ratios (NIM, CASA, CIR, NPL, LLR, LDR) under this strategy.
    """

    name = "BankVASStrategy"

    def evaluate(
        self,
        current: NormalizedVASStatement,
        previous: NormalizedVASStatement | None = None,
    ) -> FinancialAnalysisResult:
        del previous
        return FinancialAnalysisResult(
            ticker=current.ticker,
            fiscal_year=current.fiscal_year,
            fiscal_period=current.fiscal_period,
            strategy_name=self.name,
            is_supported=False,
            unsupported_reason=(
                "Mã thuộc nhóm Ngân hàng / Tài chính — không áp dụng công thức Current Ratio "
                "hay Gross Margin của doanh nghiệp phi tài chính. Chuẩn đánh giá Ngân hàng "
                "(NIM, CASA, CIR, NPL, LLR, LDR) được quy hoạch cho V2 BankVASStrategy."
            ),
            statement=current,
            ratios=None,
            red_flags=[],
        )


def select_financial_strategy(
    *,
    is_financial_sector: bool = False,
    icb_sector: str | None = None,
    calculator: RatioCalculatorFn | None = None,
) -> FinancialAnalysisStrategy:
    """Route a ticker to the domain-correct VAS analysis strategy."""
    if is_financial_sector or is_financial_sector_name(icb_sector):
        return BankVASStrategy()
    return NonFinancialVASStrategy(calculator=calculator)
