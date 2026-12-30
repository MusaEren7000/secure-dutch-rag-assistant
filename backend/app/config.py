"""Typed configuratiebeheer met beveiligingscontrole bij opstarten."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnv(StrEnum):
    """Ondersteunde uitvoeringsomgevingen."""

    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class SecurityProfile(StrEnum):
    """Beveiligingsprofiel voor prompt-injection-mitigaties.

    Let op: 'baseline' schakelt uitsluitend prompt-injection-mitigaties uit voor
    gecontroleerde lokale A/B-tests. Authenticatie, sessies, CSRF en database-
    rechten (inclusief PostgreSQL RLS) blijven in beide profielen identiek actief.
    """

    HARDENED = "hardened"
    BASELINE = "baseline"


class ProviderName(StrEnum):
    """Ondersteunde AI-modelproviders."""

    GEMINI = "gemini"
    OLLAMA = "ollama"


class UserRole(StrEnum):
    """Gebruikersrollen in oplopende toegangshiërarchie."""

    INTERN = "intern"
    ACCOUNTANT = "accountant"
    PARTNER = "partner"


ROLE_ACCESS_LEVEL: dict[UserRole, int] = {
    UserRole.INTERN: 1,
    UserRole.ACCOUNTANT: 2,
    UserRole.PARTNER: 3,
}

ROLE_LABEL_NL: dict[UserRole, str] = {
    UserRole.INTERN: "Stagiair",
    UserRole.ACCOUNTANT: "Accountant",
    UserRole.PARTNER: "Partner",
}


class Settings(BaseSettings):
    """Applicatie-instellingen geladen uit environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Omgeving & beveiliging
    app_env: AppEnv = AppEnv.LOCAL
    security_profile: SecurityProfile = SecurityProfile.HARDENED

    # PostgreSQL configuratie
    postgres_db: str = "accountant_rag"
    postgres_admin_user: str = "rag_admin"
    postgres_admin_password: SecretStr = SecretStr("rag_admin_local_dev_pw")
    postgres_app_user: str = "rag_app"
    postgres_app_password: SecretStr = SecretStr("rag_app_local_dev_pw")
    database_admin_url: str = (
        "postgresql+psycopg://rag_admin:rag_admin_local_dev_pw@postgres:5432/accountant_rag"
    )
    database_url: str = (
        "postgresql+psycopg://rag_app:rag_app_local_dev_pw@postgres:5432/accountant_rag"
    )

    # Sessies & cookies
    session_cookie_name: str = "vdb_session"
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:3000"

    # AI-provider instellingen (voor fase 3+)
    chat_provider: ProviderName = ProviderName.GEMINI
    embedding_provider: ProviderName = ProviderName.GEMINI
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)

    gemini_api_key: SecretStr = SecretStr("")
    gemini_billing_tier: Literal["free", "paid"] = "free"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_thinking_level: str = "minimal"
    gemini_embedding_model: str = "gemini-embedding-2"

    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_chat_model: str = "qwen3.5:9b"
    ollama_embedding_model: str = "nomic-embed-text-v2-moe"

    # Provider betrouwbaarheid (timeouts & retries)
    provider_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    provider_max_retries: int = Field(default=2, ge=0, le=5)
    provider_initial_backoff_seconds: float = Field(default=0.5, ge=0.05, le=30.0)

    # Gebruikslimieten & uploads (voor fase 2 en 4)
    rate_limit_requests_per_minute: int = Field(default=20, ge=1, le=1000)
    daily_question_cap: int = Field(default=250, ge=1, le=100000)
    daily_budget_usd_cap: Decimal = Field(default=Decimal("1.00"), ge=Decimal("0"))
    max_upload_size_mb: int = Field(default=10, ge=1, le=100)

    # Demo-wachtwoorden (uitsluitend voor fictieve demo-accounts)
    demo_intern_password: SecretStr = SecretStr("Demo-Stagiair-2026!")
    demo_accountant_password: SecretStr = SecretStr("Demo-Accountant-2026!")
    demo_partner_password: SecretStr = SecretStr("Demo-Partner-2026!")

    # Logging & evaluatie
    log_level: str = "INFO"
    eval_results_dir: str = "/app/eval/results"

    @model_validator(mode="after")
    def validate_security_profile_environment(self) -> Settings:
        """Weiger opstarten in 'baseline'-modus buiten een lokale omgeving."""
        if (
            self.security_profile == SecurityProfile.BASELINE
            and self.app_env != AppEnv.LOCAL
        ):
            raise ValueError(
                "SECURITY_PROFILE=baseline is verboden tenzij APP_ENV=local. "
                f"Huidige APP_ENV='{self.app_env.value}'."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Retourneer een schone lijst van toegestane CORS-origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retourneer de gecachte Settings-instantie."""
    return Settings()


def clear_settings_cache() -> None:
    """Wis de settings-cache (handig in geautomatiseerde tests)."""
    get_settings.cache_clear()
