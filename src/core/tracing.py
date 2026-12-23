"""Langfuse + OpenTelemetry observability wrapper with safe offline no-op degradation."""

from __future__ import annotations

import re
from typing import Any

import structlog

from src.core.config import Settings

logger = structlog.get_logger(__name__)

_SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_\-]{16,}|AIza[A-Za-z0-9_\-]{20,}|pk-lf-[A-Za-z0-9_\-]+|sk-lf-[A-Za-z0-9_\-]+)"
)


def mask_sensitive_telemetry(data: Any, **_: Any) -> Any:
    """Redact API keys/tokens recursively before payloads leave the server to Langfuse."""
    if isinstance(data, str):
        return _SECRET_PATTERN.sub("[REDACTED]", data)
    if isinstance(data, dict):
        return {k: mask_sensitive_telemetry(v) for k, v in data.items()}
    if isinstance(data, list):
        return [mask_sensitive_telemetry(item) for item in data]
    return data


class VestoTracer:
    """Manages Langfuse callbacks and 3 custom quality scores with zero-network local fallback."""

    def __init__(
        self,
        *,
        client: Any | None = None,
        public_key: str | None = None,
        enabled: bool = False,
    ) -> None:
        self._client = client
        self._public_key = public_key
        self._enabled = bool(enabled and client is not None)

    @property
    def enabled(self) -> bool:
        return self._enabled

    @classmethod
    def from_settings(cls, settings: Settings) -> VestoTracer:
        """Instantiate Langfuse tracer when keys are configured; degrade cleanly to no-op otherwise."""
        pub = (settings.langfuse_public_key or "").strip()
        sec = (
            settings.langfuse_secret_key.get_secret_value().strip()
            if settings.langfuse_secret_key is not None
            else ""
        )
        if not pub or not sec:
            return cls(client=None, public_key=None, enabled=False)

        try:
            from langfuse import Langfuse

            client = Langfuse(
                public_key=pub,
                secret_key=sec,
                base_url=settings.langfuse_host,
                environment=settings.app_env,
                release=settings.app_version,
                mask=mask_sensitive_telemetry,
            )
            return cls(client=client, public_key=pub, enabled=True)
        except Exception:
            logger.warning("langfuse_init_failed_degraded_noop", exc_info=True)
            return cls(client=None, public_key=None, enabled=False)

    def build_langchain_callback(
        self,
        *,
        job_id: str,
        ticker: str,
        mode: str,
        trace_id: str | None = None,
    ) -> Any | None:
        """Create a Langfuse CallbackHandler for a LangGraph invocation, or None when disabled."""
        if not self._enabled:
            return None
        try:
            from langfuse.langchain import CallbackHandler

            trace_ctx: Any = {"trace_id": trace_id} if trace_id else None
            handler = CallbackHandler(public_key=self._public_key, trace_context=trace_ctx)
            logger.debug(
                "langfuse_callback_created",
                job_id=job_id,
                ticker=ticker,
                mode=mode,
            )
            return handler
        except Exception:
            logger.warning("langfuse_callback_creation_failed", job_id=job_id, exc_info=True)
            return None

    def record_analysis_scores(
        self,
        *,
        trace_id: str,
        critic_first_pass: bool,
        stage1_caught_math_error: int,
        ragas_faithfulness: float | None = None,
    ) -> None:
        """Push Vesto's 3 Blueprint v3 custom evaluation scores onto a Langfuse trace."""
        if not self._enabled or self._client is None or not trace_id:
            return

        scores: list[tuple[str, float, str]] = [
            (
                "critic_first_pass",
                1.0 if critic_first_pass else 0.0,
                "1.0 when 2-Stage Critic passed with retry_count == 0",
            ),
            (
                "stage1_caught_math_error",
                float(max(0, stage1_caught_math_error)),
                "Count of FA/TA/Citation violations intercepted deterministically by Stage 1",
            ),
        ]
        if ragas_faithfulness is not None:
            scores.append(
                (
                    "ragas_faithfulness",
                    float(ragas_faithfulness),
                    "Ragas Faithfulness score from VN-FinBench-50 evaluation",
                )
            )

        for name, value, comment in scores:
            try:
                self._client.create_score(
                    trace_id=trace_id,
                    name=name,
                    value=value,
                    comment=comment,
                )
            except Exception:
                logger.warning(
                    "langfuse_score_write_failed",
                    score_name=name,
                    trace_id=trace_id,
                    exc_info=True,
                )

    def flush(self) -> None:
        """Flush buffered Langfuse telemetry safely before shutdown."""
        if not self._enabled or self._client is None:
            return
        try:
            self._client.flush()
        except Exception:
            logger.warning("langfuse_flush_failed", exc_info=True)
