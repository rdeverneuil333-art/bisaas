from __future__ import annotations

from app.core.config import Settings


def test_simulation_allowed_in_development_by_default() -> None:
    settings = Settings(
        DATABASE_URL="postgresql+asyncpg://x",
        REDIS_URL="redis://localhost",
        JWT_PRIVATE_KEY="k",
        JWT_PUBLIC_KEY="k",
        ENCRYPTION_KEY="k",
        ENVIRONMENT="development",
        SIMULATION_ENABLED=False,
    )
    assert settings.simulation_allowed is True


def test_simulation_blocked_in_production_by_default() -> None:
    settings = Settings(
        DATABASE_URL="postgresql+asyncpg://x",
        REDIS_URL="redis://localhost",
        JWT_PRIVATE_KEY="k",
        JWT_PUBLIC_KEY="k",
        ENCRYPTION_KEY="k",
        ENVIRONMENT="production",
        SIMULATION_ENABLED=False,
    )
    assert settings.simulation_allowed is False


def test_simulation_allowed_in_production_when_explicitly_enabled() -> None:
    settings = Settings(
        DATABASE_URL="postgresql+asyncpg://x",
        REDIS_URL="redis://localhost",
        JWT_PRIVATE_KEY="k",
        JWT_PUBLIC_KEY="k",
        ENCRYPTION_KEY="k",
        ENVIRONMENT="production",
        SIMULATION_ENABLED=True,
    )
    assert settings.simulation_allowed is True
