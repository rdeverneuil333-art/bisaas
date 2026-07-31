from __future__ import annotations

import pytest

from app.core.config import DEFAULT_DEMO_SEED_PASSWORD, Settings


def _settings(**overrides: object) -> Settings:
    base = {
        "DATABASE_URL": "postgresql+asyncpg://x",
        "REDIS_URL": "redis://localhost",
        "JWT_PRIVATE_KEY": "k",
        "JWT_PUBLIC_KEY": "k",
        "ENCRYPTION_KEY": "k",
        "ENVIRONMENT": "development",
    }
    base.update(overrides)
    return Settings(**base)


def test_dev_uses_default_demo_password_when_unset() -> None:
    settings = _settings(DEMO_SEED_PASSWORD=None)
    assert settings.resolve_demo_seed_password() == DEFAULT_DEMO_SEED_PASSWORD


def test_production_requires_explicit_demo_password() -> None:
    settings = _settings(ENVIRONMENT="production", DEMO_SEED_PASSWORD=None)
    with pytest.raises(SystemExit, match="without DEMO_SEED_PASSWORD"):
        settings.resolve_demo_seed_password()


def test_production_rejects_default_demo_password() -> None:
    settings = _settings(
        ENVIRONMENT="production",
        DEMO_SEED_PASSWORD=DEFAULT_DEMO_SEED_PASSWORD,
    )
    with pytest.raises(SystemExit, match="default demo password"):
        settings.resolve_demo_seed_password()


def test_production_accepts_custom_demo_password() -> None:
    settings = _settings(
        ENVIRONMENT="production",
        DEMO_SEED_PASSWORD="SecureSeedPass1!",
    )
    assert settings.resolve_demo_seed_password() == "SecureSeedPass1!"
