"""Strongly typed application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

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
    app_version: str = Field(default="0.1.0-alpha")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    # Tiered LLM routing (OpenAI + Google Gemini)
    tier1_llm_provider: LLMProvider = Field(default="gemini")
    tier1_llm_model: str = Field(default="gemini-2.5-flash")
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

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS allowlist, rejecting unsafe wildcards."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]

    @property
    def is_sqlite(self) -> bool:
        """Return True when running in zero-Docker SQLite local mode."""
        return self.postgres_url.startswith("sqlite")

    @property
    def async_database_url(self) -> str:
        """Normalize Neon/Render postgres URLs to SQLAlchemy asyncpg dialect."""
        url = self.postgres_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
