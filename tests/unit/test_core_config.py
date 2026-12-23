"""Unit tests for Vesto core settings, async database manager, and Docker manifest."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from src.core.config import Settings, get_settings
from src.core.database import DatabaseManager, create_redis_client


@pytest.mark.unit
def test_settings_defaults_and_tiered_llm_providers() -> None:
    """Defaults must configure Gemini Tier 1 and OpenAI Tier 2 safely."""
    settings = Settings(_env_file=None)

    assert settings.app_name == "Vesto"
    assert settings.tier1_llm_provider == "gemini"
    assert settings.tier2_llm_provider == "openai"
    assert settings.vnstock_default_source == "VCI"


@pytest.mark.unit
def test_settings_normalizes_neon_postgres_url_to_asyncpg() -> None:
    """Plain postgresql:// or postgres:// URLs from Neon/Render must upgrade cleanly for asyncpg."""
    neon_settings = Settings(
        _env_file=None,
        postgres_url=(
            "postgresql://user:pass@ep-cool-host-pooler.ap-southeast-1.aws.neon.tech/"
            "neondb?sslmode=require&channel_binding=require"
        ),
    )
    assert neon_settings.async_database_url.startswith("postgresql+asyncpg://")
    assert "ssl=require" in neon_settings.async_database_url
    assert "sslmode=" not in neon_settings.async_database_url
    assert "channel_binding=" not in neon_settings.async_database_url
    assert neon_settings.is_sqlite is False

    short_pg = Settings(
        _env_file=None,
        postgres_url="postgres://user:pass@localhost:5432/vesto",
    )
    assert short_pg.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/vesto"


@pytest.mark.unit
def test_settings_supports_sqlite_local_dev_mode() -> None:
    """Zero-Docker local mode should recognize SQLite async URLs."""
    settings = Settings(_env_file=None, postgres_url="sqlite+aiosqlite:///:memory:")
    assert settings.is_sqlite is True
    assert settings.async_database_url == "sqlite+aiosqlite:///:memory:"


@pytest.mark.unit
def test_settings_ignores_unknown_legacy_env_keys() -> None:
    """Legacy keys from earlier environments must not break startup."""
    settings = Settings(
        _env_file=None,
        **{"GROQ_API_KEY": "legacy-unused", "OLLAMA_BASE_URL": "http://localhost:11434"},
    )
    assert settings.app_name == "Vesto"


@pytest.mark.unit
def test_settings_rejects_invalid_provider_or_env() -> None:
    """Invalid environment or LLM provider literals must fail validation."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="invalid-env")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        Settings(_env_file=None, tier1_llm_provider="unknown")  # type: ignore[arg-type]


@pytest.mark.unit
def test_get_settings_returns_cached_instance() -> None:
    """Cached settings accessor returns consistent instance."""
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second


@pytest.mark.unit
async def test_database_manager_executes_query_and_rolls_back_on_error() -> None:
    """Async session context executes SQL cleanly and rolls back uncommitted changes on error."""
    db = DatabaseManager("sqlite+aiosqlite:///:memory:")
    try:
        async with db.session() as session:
            result = await session.execute(text("SELECT 1"))
            assert result.scalar_one() == 1
            await session.execute(text("CREATE TABLE probe (id INTEGER PRIMARY KEY)"))

        with pytest.raises(RuntimeError, match="boom"):
            async with db.session() as session:
                await session.execute(text("INSERT INTO probe (id) VALUES (42)"))
                raise RuntimeError("boom")

        async with db.session() as session:
            count = (await session.execute(text("SELECT COUNT(*) FROM probe"))).scalar_one()
            assert count == 0
    finally:
        await db.dispose()


@pytest.mark.unit
def test_create_redis_client_builds_async_client() -> None:
    """Redis factory builds an async client from redis URL without eager network I/O."""
    client = create_redis_client("redis://localhost:6379/0")
    assert client is not None


@pytest.mark.unit
def test_docker_compose_defines_three_core_services_with_healthchecks() -> None:
    """Local docker-compose manifest must define postgres, qdrant, and redis with healthchecks."""
    compose_path = Path("docker/docker-compose.yml")
    assert compose_path.exists()
    content = compose_path.read_text(encoding="utf-8")
    for required in ("postgres:", "qdrant:", "redis:", "healthcheck:", "pg_isready"):
        assert required in content
