from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import AnyUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEMO_SEED_PASSWORD = "CCPulse123!"


class Settings(BaseSettings):
    # Allow local dev via a `.env` file (docker-compose will still inject env vars).
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    DATABASE_URL: str = Field(..., description="SQLAlchemy database URL")
    REDIS_URL: str = Field(..., description="Redis connection URL")
    RATE_LIMIT_STORAGE_URL: Optional[str] = Field(
        None,
        description="Rate-limit counter storage (limits URI). Defaults to REDIS_URL so all workers share "
        "one counter; memory:// keeps per-process counters.",
    )

    # JWT keys used for RS256
    JWT_PRIVATE_KEY: str = Field(..., description="PEM encoded private key for signing")
    JWT_PUBLIC_KEY: str = Field(..., description="PEM encoded public key for verifying")

    # AI provider selection
    AI_PROVIDER: str = Field("anthropic", description="anthropic|openai")
    ANTHROPIC_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None

    # OAuth clients (Authlib)
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    MICROSOFT_CLIENT_ID: Optional[str] = None
    MICROSOFT_CLIENT_SECRET: Optional[str] = None

    # CORS
    CORS_ORIGINS: str = Field("", description="Comma-separated list of allowed origins")

    ENVIRONMENT: str = Field("development", description="development|production")

    SIMULATION_ENABLED: bool = Field(
        False,
        description="Allow the simulation engine. Off by default in production; set true to override.",
    )

    DEMO_SEED_PASSWORD: Optional[str] = Field(
        None,
        description="Password for demo seed users (required in production when running seed.py).",
    )

    FRONTEND_URL: str = Field(
        "http://localhost:3000",
        description="Public frontend base URL for links in emails",
    )

    # Fernet key (32 url-safe base64-encoded bytes)
    ENCRYPTION_KEY: str = Field(..., description="Fernet key for encrypting connector credentials")

    # SMTP / FastMail (optional — emails skipped when not configured)
    MAIL_SERVER: Optional[str] = None
    MAIL_PORT: int = 587
    MAIL_USERNAME: Optional[str] = None
    MAIL_PASSWORD: Optional[str] = None
    MAIL_FROM: Optional[str] = None
    MAIL_FROM_NAME: Optional[str] = "CCaaS Analytics"
    MAIL_STARTTLS: bool = True
    MAIL_SSL_TLS: bool = False

    @property
    def smtp_configured(self) -> bool:
        return bool(self.MAIL_SERVER and self.MAIL_FROM)

    @property
    def cors_origins_list(self) -> List[str]:
        raw = (self.CORS_ORIGINS or "").strip()
        if not raw:
            return []
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return (self.ENVIRONMENT or "").lower() == "production"

    @property
    def simulation_allowed(self) -> bool:
        if self.SIMULATION_ENABLED:
            return True
        return not self.is_production

    def resolve_demo_seed_password(self) -> str:
        password = (self.DEMO_SEED_PASSWORD or DEFAULT_DEMO_SEED_PASSWORD).strip()

        if self.is_production:
            if not self.DEMO_SEED_PASSWORD:
                raise SystemExit(
                    "Refusing to seed in production without DEMO_SEED_PASSWORD set."
                )
            if password == DEFAULT_DEMO_SEED_PASSWORD:
                raise SystemExit(
                    "Refusing to seed in production with the default demo password."
                )

        # The length rule applies to an explicitly configured password; the
        # built-in development default is shorter and is rejected in production above.
        if self.DEMO_SEED_PASSWORD and len(password) < 12:
            raise SystemExit("DEMO_SEED_PASSWORD must be at least 12 characters.")

        return password


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

