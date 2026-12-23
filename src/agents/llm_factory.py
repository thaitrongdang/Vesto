"""Tiered LLM provider factory (OpenAI + Google Gemini) and LangGraph RetryPolicy."""

from __future__ import annotations

from typing import Any, Literal, Protocol, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from langgraph.types import RetryPolicy
from pydantic import BaseModel

from src.core.config import LLMProvider, Settings

LLMTier = Literal["tier1", "tier2"]
SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMConfigurationError(RuntimeError):
    """Raised when a configured LLM provider lacks credentials or is unsupported."""


class StructuredInvoker(Protocol):
    """Minimal async interface for calling any LLM with a Pydantic v2 output schema."""

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        """Invoke the LLM and return a validated instance of `schema`."""


class LangChainStructuredInvoker:
    """Production StructuredInvoker backed by cached `model.with_structured_output()`."""

    def __init__(self, model: BaseChatModel) -> None:
        self._model = model
        self._runnable_cache: dict[type[BaseModel], Any] = {}

    async def ainvoke_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> SchemaT:
        runnable = self._runnable_cache.get(schema)
        if runnable is None:
            runnable = self._model.with_structured_output(schema)
            self._runnable_cache[schema] = runnable
        result = await runnable.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        if isinstance(result, schema):
            return result
        return schema.model_validate(result)


class TieredLLMFactory:
    """Creates Tier 1 (fast/cheap) and Tier 2 (flagship reasoning) models from Settings."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _resolve_tier(self, tier: LLMTier) -> tuple[LLMProvider, str]:
        if tier == "tier1":
            return self._settings.tier1_llm_provider, self._settings.tier1_llm_model
        return self._settings.tier2_llm_provider, self._settings.tier2_llm_model

    def get_chat_model(
        self,
        tier: LLMTier = "tier1",
        *,
        temperature: float = 0.0,
        timeout: float = 45.0,
    ) -> BaseChatModel:
        """Instantiate an OpenAI or Google Gemini chat model with single-layer retry control."""
        provider, model_name = self._resolve_tier(tier)

        if provider == "openai":
            if self._settings.openai_api_key is None:
                raise LLMConfigurationError(
                    f"OPENAI_API_KEY must be set in .env to initialize {tier} ({model_name})."
                )
            # SDK max_retries=0 so LangGraph RetryPolicy is the single retry orchestrator
            return ChatOpenAI(
                model=model_name,
                temperature=temperature,
                api_key=self._settings.openai_api_key,
                timeout=timeout,
                max_retries=0,
            )

        if provider == "gemini":
            if self._settings.gemini_api_key is None:
                raise LLMConfigurationError(
                    f"GEMINI_API_KEY must be set in .env to initialize {tier} ({model_name})."
                )
            return ChatGoogleGenerativeAI(
                model=model_name,
                temperature=temperature,
                google_api_key=self._settings.gemini_api_key,
                timeout=timeout,
                max_retries=0,
            )

        raise LLMConfigurationError(
            f"Unsupported LLM provider '{provider}' for Vesto (configured providers: openai, gemini)."
        )

    def get_structured_invoker(
        self,
        tier: LLMTier = "tier1",
        *,
        temperature: float = 0.0,
        timeout: float = 45.0,
    ) -> LangChainStructuredInvoker:
        """Return a StructuredInvoker bound to the requested tier, temperature, and timeout."""
        return LangChainStructuredInvoker(
            self.get_chat_model(tier=tier, temperature=temperature, timeout=timeout)
        )


def build_retry_policy(
    *,
    max_attempts: int = 3,
    initial_interval: float = 0.5,
    backoff_factor: float = 2.0,
) -> RetryPolicy:
    """Build a standard LangGraph RetryPolicy for transient LLM/network errors."""
    return RetryPolicy(
        max_attempts=max_attempts,
        initial_interval=initial_interval,
        backoff_factor=backoff_factor,
        jitter=True,
    )
