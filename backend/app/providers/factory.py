"""Provider-factory op basis van environment variables."""

from __future__ import annotations

from app.config import ProviderName, Settings, get_settings
from app.providers.base import ModelProvider
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider


def _build_provider(provider_name: ProviderName, settings: Settings) -> ModelProvider:
    if provider_name == ProviderName.GEMINI:
        return GeminiProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            chat_model_name=settings.gemini_chat_model,
            embedding_model_name=settings.gemini_embedding_model,
            embedding_dimensions=settings.embedding_dimensions,
            thinking_level=settings.gemini_thinking_level,
            timeout_seconds=settings.provider_timeout_seconds,
            max_retries=settings.provider_max_retries,
            initial_backoff_seconds=settings.provider_initial_backoff_seconds,
        )
    return OllamaProvider(
        base_url=settings.ollama_base_url,
        chat_model_name=settings.ollama_chat_model,
        embedding_model_name=settings.ollama_embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
        timeout_seconds=settings.provider_timeout_seconds,
        max_retries=settings.provider_max_retries,
        initial_backoff_seconds=settings.provider_initial_backoff_seconds,
    )


def get_embedding_provider(settings: Settings | None = None) -> ModelProvider:
    """Geef de ingestelde embedding-provider terug."""
    cfg = settings or get_settings()
    return _build_provider(cfg.embedding_provider, cfg)


def get_chat_provider(settings: Settings | None = None) -> ModelProvider:
    """Geef de ingestelde chat/antwoord-provider terug."""
    cfg = settings or get_settings()
    return _build_provider(cfg.chat_provider, cfg)
