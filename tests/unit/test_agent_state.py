"""Unit tests for LangGraph AgentState, Pydantic output contracts, and Tiered LLM Factory (T20)."""

from __future__ import annotations

import operator
from typing import Any, get_args, get_origin, get_type_hints

import pytest
from pydantic import SecretStr

from src.agents.llm_factory import (
    LLMConfigurationError,
    TieredLLMFactory,
    build_retry_policy,
)
from src.agents.state import (
    AgentState,
    ClaimedFAMetric,
    ClaimedTASetup,
    CriticEvaluation,
    CriticIssue,
    NewsBatchSentiment,
    NewsHeadlineItem,
    RouterDecision,
    SynthesisPayload,
)
from src.core.config import Settings


@pytest.mark.unit
def test_agent_state_exposes_operator_add_reducers_for_messages_and_logs() -> None:
    """AgentState must use Annotated[..., operator.add] for append-only messages & logs."""
    hints = get_type_hints(AgentState, include_extras=True)

    for field_name in ("messages", "execution_logs"):
        hint = hints[field_name]
        assert get_origin(hint) is not None
        args = get_args(hint)
        assert operator.add in args, f"{field_name} must use operator.add reducer"


@pytest.mark.unit
def test_structured_output_schemas_validate_and_normalize() -> None:
    """All LangGraph Pydantic structured output schemas validate cleanly."""
    decision = RouterDecision(
        ticker=" fpt ",
        peer_ticker=" cmg ",
        routed_workers=["quant_fa", "quant_ta"],
        sub_queries=["Cơ cấu vay ngắn hạn Thuyết minh 18 FPT FY2025"],
        focus_areas=["Biên LNG", "Điểm mua Ichimoku"],
        reasoning="Truy vấn liên quan đến tài chính và kỹ thuật FPT.",
    )
    assert decision.ticker == "FPT"
    assert decision.peer_ticker == "CMG"

    news = NewsBatchSentiment(
        overall_sentiment="POSITIVE",
        sentiment_score=0.65,
        key_catalysts=["Ký hợp đồng AI Factory mới tại Nhật Bản"],
        key_risks=["Biến động tỷ giá JPY"],
        items=[
            NewsHeadlineItem(
                title="FPT ký hợp đồng chuyển đổi số 200 triệu USD",
                sentiment="POSITIVE",
                impact_summary="Hỗ trợ tăng trưởng doanh thu CNTT nước ngoài.",
            )
        ],
    )
    assert news.overall_sentiment == "POSITIVE"

    payload = SynthesisPayload(
        draft_markdown="Biên lợi nhuận gộp FPT đạt 38.6% [CITE:FA_VAS].",
        claimed_fa_metrics=[
            ClaimedFAMetric(
                metric="gross_margin",
                claimed_value=38.6,
                unit="percent",
                claim_text="Biên lợi nhuận gộp đạt 38.6%",
            )
        ],
        claimed_ta_setup=ClaimedTASetup(
            entry_low=128.0,
            entry_high=130.0,
            stop_loss=122.0,
            target_1=143.0,
            target_2=152.0,
            risk_reward_ratio=2.0,
            confluence_rating="HIGH_CONVICTION_SETUP",
            action_stance="BUY_SETUP",
        ),
        used_citation_ids=["FA_VAS"],
    )
    assert payload.claimed_ta_setup is not None
    assert payload.claimed_ta_setup.risk_reward_ratio == pytest.approx(2.0)

    critic_eval = CriticEvaluation(
        passed=False,
        issues=[
            CriticIssue(
                domain="SEMANTIC",
                claim_text="Khuyến nghị mua đuổi ngay",
                expected_truth="WAIT_FOR_PULLBACK",
                correction_instruction="Cảnh báo giá đang cách xa Kijun, chờ nhịp chỉnh.",
            )
        ],
        audit_summary="Phát hiện mâu thuẫn định tính FA x TA.",
    )
    assert critic_eval.passed is False
    assert critic_eval.issues[0].domain == "SEMANTIC"


@pytest.mark.unit
def test_tiered_llm_factory_switches_providers_from_settings_and_guards_missing_keys() -> None:
    """TieredLLMFactory builds OpenAI/Gemini models from Settings without node code changes."""
    settings = Settings(
        tier1_llm_provider="gemini",
        tier1_llm_model="gemini-2.5-flash",
        tier2_llm_provider="openai",
        tier2_llm_model="gpt-4o",
        openai_api_key=SecretStr("test-openai-key"),
        gemini_api_key=SecretStr("test-gemini-key"),
    )
    factory = TieredLLMFactory(settings)

    tier1 = factory.get_chat_model("tier1", temperature=0.0)
    tier2 = factory.get_chat_model("tier2", temperature=0.0)
    assert tier1.__class__.__name__ == "ChatGoogleGenerativeAI"
    assert tier2.__class__.__name__ == "ChatOpenAI"

    # Swapping providers purely via Settings
    swapped = TieredLLMFactory(
        Settings(
            tier1_llm_provider="openai",
            tier1_llm_model="gpt-4o-mini",
            tier2_llm_provider="gemini",
            tier2_llm_model="gemini-2.5-pro",
            openai_api_key=SecretStr("test-openai-key"),
            gemini_api_key=SecretStr("test-gemini-key"),
        )
    )
    assert swapped.get_chat_model("tier1").__class__.__name__ == "ChatOpenAI"
    assert swapped.get_chat_model("tier2").__class__.__name__ == "ChatGoogleGenerativeAI"

    # Missing key must raise explicit LLMConfigurationError
    broken_factory = TieredLLMFactory(
        Settings(
            tier1_llm_provider="gemini",
            gemini_api_key=None,
            openai_api_key=None,
        )
    )
    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        broken_factory.get_chat_model("tier1")

    retry = build_retry_policy()
    assert retry.max_attempts == 3


@pytest.mark.unit
async def test_structured_invoker_calls_with_structured_output() -> None:
    """LangChainStructuredInvoker delegates cleanly to model.with_structured_output(schema)."""

    class _FakeRunnable:
        async def ainvoke(self, messages: list[Any]) -> CriticEvaluation:
            assert len(messages) == 2
            return CriticEvaluation(passed=True, issues=[], audit_summary="Clean audit.")

    class _FakeChatModel:
        def __init__(self) -> None:
            self.received_schema: Any = None

        def with_structured_output(self, schema: Any) -> _FakeRunnable:
            self.received_schema = schema
            return _FakeRunnable()

    from src.agents.llm_factory import LangChainStructuredInvoker

    fake_model = _FakeChatModel()
    invoker = LangChainStructuredInvoker(fake_model)  # type: ignore[arg-type]
    result = await invoker.ainvoke_structured(
        CriticEvaluation,
        system_prompt="You are an auditor.",
        user_prompt="Audit this draft.",
    )
    assert fake_model.received_schema is CriticEvaluation
    assert result.passed is True
