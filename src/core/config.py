"""Strongly typed application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["openai", "gemini", "anthropic"]
AppEnv = Literal["development", "staging", "production", "test"]
VnstockSource = Literal["VCI", "TCBS", "KBS"]


class Settings(BaseSettings):
    """Central Pydantic v2 settings contract for Vesto."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application metadata
    app_name: str = Field(default="Vesto")
    app_env: AppEnv = Field(default="development")
    app_version: str = Field(default="1.0.0")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    # Tiered LLM routing (OpenAI + Google Gemini)
    tier1_llm_provider: LLMProvider = Field(default="gemini")
    tier1_llm_model: str = Field(default="gemini-3.5-flash-lite")
    tier2_llm_provider: LLMProvider = Field(default="openai")
    tier2_llm_model: str = Field(default="gpt-4o")

    openai_api_key: SecretStr | None = Field(default=None)
    gemini_api_key: SecretStr | None = Field(default=None)

    # Embeddings, reranking & fallback PDF parsing
    embedding_provider: Literal["openai", "cohere"] = Field(default="openai")
    embedding_model: str = Field(default="text-embedding-3-small")
    cohere_api_key: SecretStr | None = Field(default=None)
    llama_cloud_api_key: SecretStr | None = Field(default=None)

    # Storage & cache URLs
    postgres_url: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5432/vesto")
    qdrant_url: str = Field(default="http://localhost:6333")
    qdrant_api_key: SecretStr | None = Field(default=None)
    redis_url: str = Field(default="redis://localhost:6379/0")

    # Observability (Langfuse)
    langfuse_public_key: str | None = Field(default=None)
    langfuse_secret_key: SecretStr | None = Field(default=None)
    langfuse_host: str = Field(default="https://cloud.langfuse.com")

    # Market data sync & API security
    enable_scheduler: bool = Field(default=False)
    vnstock_default_source: VnstockSource = Field(default="VCI")
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")
    api_access_key: SecretStr | None = Field(default=None)
    rate_limit_per_minute: int = Field(default=30, ge=1, le=600)

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS allowlist, rejecting unsafe wildcards and 'null'."""
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            origin = raw.strip()
            if not origin or origin in {"*", "null"}:
                continue
            if origin.startswith(("https://", "http://")):
                origins.append(origin)
        return origins

    def validate_production_security(self) -> None:
        """Fail closed if unsafe defaults are configured in production."""
        if self.app_env != "production":
            return
        if self.debug:
            raise ValueError("DEBUG must be false in production.")
        if "postgres:postgres@" in self.postgres_url:
            raise ValueError("Default local Postgres credentials are forbidden in production.")
        if self.qdrant_api_key is not None and self.qdrant_url.startswith("http://"):
            raise ValueError("QDRANT_URL must use https:// when QDRANT_API_KEY is configured.")
        if self.langfuse_secret_key is not None and not self.langfuse_host.startswith("https://"):
            raise ValueError("LANGFUSE_HOST must use https:// in production.")

    @property
    def is_sqlite(self) -> bool:
        """Return True when running in zero-Docker SQLite local mode."""
        return self.postgres_url.startswith("sqlite")

    @property
    def async_database_url(self) -> str:
        """Normalize Neon/Render postgres URLs to SQLAlchemy asyncpg dialect safely.

        asyncpg rejects libpq query parameters like `sslmode` and `channel_binding`;
        translate `sslmode` -> `ssl` and drop unsupported `channel_binding`.
        """
        url = self.postgres_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]

        if not url.startswith("postgresql+asyncpg://"):
            return url

        parts = urlsplit(url)
        if not parts.query:
            return url

        normalized_params: list[tuple[str, str]] = []
        has_ssl = False
        for key, value in parse_qsl(parts.query, keep_blank_values=True):
            lower_key = key.lower()
            if lower_key == "channel_binding":
                continue
            if lower_key == "sslmode":
                if not has_ssl:
                    ssl_val = "disable" if value.lower() == "disable" else "require"
                    normalized_params.append(("ssl", ssl_val))
                    has_ssl = True
                continue
            if lower_key == "ssl":
                has_ssl = True
            normalized_params.append((key, value))

        return urlunsplit(
            (
                parts.scheme,
                parts.netloc,
                parts.path,
                urlencode(normalized_params),
                parts.fragment,
            )
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
