"""LangGraph AgentState and Pydantic v2 structured output contracts for Vesto."""

from __future__ import annotations

import operator
import re
from typing import Annotated, Any, Literal, Protocol, TypedDict

from pydantic import BaseModel, Field, field_validator, model_validator

DEFAULT_TARGET_YEAR = 2025
_VALID_TICKER_RE = re.compile(r"^[A-Z0-9]{2,10}$")

WorkerName = Literal["quant_fa", "hybrid_rag", "news", "quant_ta"]
AnalysisMode = Literal["FULL_REPORT", "COPILOT_CHAT"]
CriticDomain = Literal["FA_MATH", "TA_MATH", "CITATION", "SEMANTIC"]
ClaimUnit = Literal["ratio", "percent", "bps", "billion_vnd", "million_vnd", "times"]
SentimentLabel = Literal["POSITIVE", "NEUTRAL", "NEGATIVE", "MIXED"]
ActionStance = Literal["BUY_SETUP", "WATCHLIST", "WAIT_PULLBACK", "AVOID", "NEUTRAL"]


class RouterDecision(BaseModel):
    """Structured routing plan emitted by the Hybrid Router/Planner node."""

    ticker: str = Field(..., min_length=2, max_length=10)
    peer_ticker: str | None = Field(default=None, max_length=10)
    routed_workers: list[WorkerName] = Field(..., min_length=1)
    sub_queries: list[str] = Field(default_factory=list)
    focus_areas: list[str] = Field(default_factory=list)
    reasoning: str = Field(default="")

    @field_validator("ticker")
    @classmethod
    def _normalize_ticker(cls, value: str) -> str:
        clean = value.strip().upper()
        if not _VALID_TICKER_RE.match(clean):
            raise ValueError(f"ticker '{value}' must match ^[A-Z0-9]{{2,10}}$")
        return clean

    @field_validator("peer_ticker")
    @classmethod
    def _normalize_peer(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip().upper()
        if not clean:
            return None
        if not _VALID_TICKER_RE.match(clean):
            raise ValueError(f"peer_ticker '{value}' must match ^[A-Z0-9]{{2,10}}$")
        return clean


class NewsHeadlineItem(BaseModel):
    """Sentiment classification for one Vietnamese financial news headline."""

    title: str
    sentiment: Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]
    impact_summary: str


class NewsBatchSentiment(BaseModel):
    """Single-call batched sentiment extraction across up to 15 Vietnamese headlines."""

    overall_sentiment: SentimentLabel = "NEUTRAL"
    sentiment_score: float = Field(default=0.0, ge=-1.0, le=1.0)
    key_catalysts: list[str] = Field(default_factory=list)
    key_risks: list[str] = Field(default_factory=list)
    items: list[NewsHeadlineItem] = Field(default_factory=list)


class ClaimedFAMetric(BaseModel):
    """Single numeric VAS ratio claim emitted by the Synthesizer for Stage 1 verification."""

    metric: str = Field(..., min_length=1)
    claimed_value: float
    unit: ClaimUnit = "ratio"
    claim_text: str = Field(default="")


class ClaimedTASetup(BaseModel):
    """Numeric TA price levels and R:R emitted by the Synthesizer for Stage 1 verification."""

    entry_low: float | None = None
    entry_high: float | None = None
    stop_loss: float | None = None
    target_1: float | None = None
    target_2: float | None = None
    risk_reward_ratio: float | None = None
    confluence_rating: str | None = None
    action_stance: ActionStance = "NEUTRAL"


class SynthesisPayload(BaseModel):
    """Structured output returned by the FA x TA Confluence Synthesizer node."""

    draft_markdown: str = Field(..., min_length=1)
    claimed_fa_metrics: list[ClaimedFAMetric] = Field(default_factory=list)
    claimed_ta_setup: ClaimedTASetup | None = None
    used_citation_ids: list[str] = Field(default_factory=list)


class CriticIssue(BaseModel):
    """Single actionable violation identified by Stage 1 Verifier or Stage 2 LLM Auditor."""

    domain: CriticDomain
    claim_text: str
    expected_truth: str
    correction_instruction: str


class CriticEvaluation(BaseModel):
    """Structured verdict emitted by Stage 2 Semantic LLM Auditor (temperature=0.0)."""

    passed: bool
    issues: list[CriticIssue] = Field(default_factory=list)
    audit_summary: str = Field(default="")

    @model_validator(mode="after")
    def _reconcile_passed_and_issues(self) -> CriticEvaluation:
        """Guarantee `passed` and `issues` can never contradict each other."""
        if self.issues and self.passed:
            self.passed = False
        elif not self.passed and not self.issues:
            self.issues = [
                CriticIssue(
                    domain="SEMANTIC",
                    claim_text="Bản nháp bị đánh giá chưa đạt kiểm toán ngữ nghĩa.",
                    expected_truth="Báo cáo phải nhất quán 100% giữa FA, TA và Thuyết minh BCTC.",
                    correction_instruction=(
                        "Rà soát lại nhận định hợp lưu FA x TA, công bố đầy đủ mọi Cờ Đỏ VAS "
                        "và bám sát bằng chứng thuyết minh đã trích dẫn."
                    ),
                )
            ]
        return self


class AgentState(TypedDict, total=False):
    """Shared stateful graph payload persisted across turns by AsyncPostgresSaver."""

    # Context & routing
    job_id: str
    thread_id: str
    mode: AnalysisMode
    ticker: str
    peer_ticker: str | None
    target_year: int
    user_query: str

    # Step 1: Hybrid Router & Planner
    routed_workers: list[WorkerName]
    sub_queries: list[str]
    focus_areas: list[str]

    # Step 2: Parallel Worker Outputs (disjoint keys -> conflict-free parallel fan-out)
    fa_metrics: dict[str, Any]
    ta_analysis: dict[str, Any]
    retrieved_chunks: list[dict[str, Any]]
    news_sentiment: dict[str, Any]

    # Step 3: Synthesis & 2-Stage Critic Self-Correction Loop
    draft_markdown: str
    claimed_fa_metrics: list[dict[str, Any]]
    claimed_ta_setup: dict[str, Any] | None
    used_citation_ids: list[str]
    stage1_passed: bool
    stage1_errors_caught: int
    critic_passed: bool
    critic_issues: list[dict[str, Any]]
    retry_count: int

    # Append-only multi-turn conversation memory & telemetry logs
    messages: Annotated[list[dict[str, str]], operator.add]
    execution_logs: Annotated[list[str], operator.add]


class GraphNode(Protocol):
    """Typed LangGraph async node protocol matching langgraph's `_Node[AgentState]`."""

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        """Execute node logic on AgentState and return partial state updates."""
