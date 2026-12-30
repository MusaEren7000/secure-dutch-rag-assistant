"""Bootstrap-script dat bij containerstart migraties en demo-seed draait."""

from __future__ import annotations

import logging
from pathlib import Path

from alembic.config import Config

from alembic import command
from app.auth.seed import seed_demo_users
from app.config import get_settings
from app.ingestion.demo_corpus import seed_demo_documents
from app.providers.errors import ProviderError
from app.providers.factory import get_embedding_provider
from app.retrieval.indexing import sync_embedding_index
from app.security.logging import configure_logging

logger = logging.getLogger(__name__)


def run_migrations() -> None:
    """Voer alle openstaande Alembic-migraties uit."""
    alembic_ini = Path(__file__).resolve().parents[2] / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    command.upgrade(alembic_cfg, "head")
    logger.info("Database-migraties bijgewerkt naar head.")


def main() -> None:
    """Valideer configuratie, voer migraties uit en seed de drie demo-accounts."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Bootstrap gestart (APP_ENV=%s, SECURITY_PROFILE=%s)",
        settings.app_env.value,
        settings.security_profile.value,
    )
    run_migrations()
    seed_demo_users(settings)
    seed_demo_documents(settings=settings)
    provider = get_embedding_provider(settings)
    if provider.is_configured():
        try:
            sync_embedding_index(provider, rate_limit_wait_seconds=0.0)
        except ProviderError as exc:
            logger.warning(
                "Automatische vectorindexering bij opstarten overgeslagen (%s): %s",
                provider.embedding_model_id,
                exc.detail,
            )
    else:
        logger.info(
            "Geen API-sleutel ingesteld voor %s; vectorindexering wordt uitgevoerd "
            "zodra GEMINI_API_KEY is ingevuld of Ollama is gekozen.",
            provider.embedding_model_id,
        )
    logger.info("Bootstrap afgerond.")


if __name__ == "__main__":
    main()
