"""Lokale Ollama-provider via HTTP (afgestemd op RTX 3060 met 12 GB VRAM, zonder tools)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from app.config import ProviderName
from app.providers.base import (
    EmbeddingBatchResult,
    EmbeddingQueryResult,
    EmbedDocumentInput,
    StructuredGenerationResult,
    TModel,
)
from app.providers.errors import (
    ProviderConfigError,
    ProviderError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.providers.retry import run_with_retries
from app.providers.vectors import ensure_normalized_vector

MAX_OLLAMA_EMBED_BATCH = 16


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _map_http_status(status_code: int) -> ProviderError:
    if status_code == 429:
        return ProviderRateLimitError(
            "De lokale Ollama-service heeft te veel gelijktijdige verzoeken (HTTP 429)."
        )
    if status_code in (401, 403):
        return ProviderConfigError("Geen toegang tot de ingestelde Ollama-server.")
    if status_code == 404:
        return ProviderConfigError(
            "Het ingestelde Ollama-model is niet gevonden. "
            "Download het model lokaal met 'ollama pull'."
        )
    if status_code >= 500:
        return ProviderUnavailableError(
            "De lokale Ollama-service gaf een serverfout. Probeer het zo opnieuw."
        )
    return ProviderResponseError(
        f"Onverwacht antwoord van de lokale Ollama-service (status {status_code})."
    )


class OllamaProvider:
    """ModelProvider-implementatie voor lokaal draaiende Ollama-modellen."""

    provider_name: ProviderName = ProviderName.OLLAMA

    def __init__(
        self,
        *,
        base_url: str = "http://host.docker.internal:11434",
        chat_model_name: str = "qwen3.5:9b",
        embedding_model_name: str = "nomic-embed-text-v2-moe",
        embedding_dimensions: int = 768,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        initial_backoff_seconds: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = base_url.strip().rstrip("/")
        self.chat_model_name = chat_model_name.strip()
        self.embedding_model_name = embedding_model_name.strip()
        self.embedding_dimensions = embedding_dimensions
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._initial_backoff_seconds = initial_backoff_seconds
        self._transport = transport
        self._sleep_fn = sleep_fn

    @property
    def embedding_model_id(self) -> str:
        return f"{self.provider_name.value}:{self.embedding_model_name}:{self.embedding_dimensions}"

    def is_configured(self) -> bool:
        return bool(self._base_url)

    def _uses_nomic_prefix(self) -> bool:
        return "nomic-embed" in self.embedding_model_name.lower()

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self._base_url:
            raise ProviderConfigError("OLLAMA_BASE_URL is niet ingesteld.")

        url = f"{self._base_url}{path}"

        def _call() -> dict[str, Any]:
            try:
                with httpx.Client(
                    timeout=self._timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = client.post(url, json=payload)
            except httpx.TimeoutException as exc:
                raise ProviderTimeoutError(
                    "De lokale Ollama-service reageerde te traag (time-out). "
                    "Controleer of het model in het GPU-geheugen geladen is."
                ) from exc
            except httpx.RequestError as exc:
                raise ProviderUnavailableError(
                    "Kan geen verbinding maken met Ollama. Controleer of Ollama lokaal draait."
                ) from exc

            if response.status_code >= 400:
                raise _map_http_status(response.status_code)

            try:
                data: Any = response.json()
            except ValueError as exc:
                raise ProviderResponseError(
                    "Ollama gaf geen geldig JSON-antwoord terug."
                ) from exc

            if not isinstance(data, dict):
                raise ProviderResponseError("Onverwachte JSON-structuur ontvangen van Ollama.")
            return data

        return run_with_retries(
            f"ollama{path}",
            _call,
            max_retries=self._max_retries,
            initial_backoff_seconds=self._initial_backoff_seconds,
            sleep_fn=self._sleep_fn,
        )

    def _normalize_ollama_vec(self, raw_vec: Sequence[float]) -> tuple[list[float], bool]:
        if len(raw_vec) > self.embedding_dimensions:
            # Matryoshka-prefix inkorten en altijd opnieuw L2-normaliseren.
            sliced = raw_vec[: self.embedding_dimensions]
            norm_vec, _ = ensure_normalized_vector(sliced, self.embedding_dimensions)
            return norm_vec, False
        return ensure_normalized_vector(raw_vec, self.embedding_dimensions)

    def embed_documents(self, items: Sequence[EmbedDocumentInput]) -> EmbeddingBatchResult:
        """Genereer documentembeddings via Ollama /api/embed."""
        if not items:
            return EmbeddingBatchResult(
                vectors=[],
                input_tokens=0,
                model_id=self.embedding_model_id,
                already_normalized=True,
            )

        prefix = "search_document: " if self._uses_nomic_prefix() else ""
        all_vectors: list[list[float]] = []
        total_tokens = 0
        all_already_norm = True

        for start in range(0, len(items), MAX_OLLAMA_EMBED_BATCH):
            batch = items[start : start + MAX_OLLAMA_EMBED_BATCH]
            texts = [
                f"{prefix}{item.title}: {item.text}" if item.title else f"{prefix}{item.text}"
                for item in batch
            ]
            payload: dict[str, Any] = {
                "model": self.embedding_model_name,
                "input": texts,
                "dimensions": self.embedding_dimensions,
            }
            data = self._post_json("/api/embed", payload)
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                raise ProviderResponseError(
                    "Ollama gaf een onjuist aantal embeddings terug."
                )

            for raw_vec in embeddings:
                if not isinstance(raw_vec, list):
                    raise ProviderResponseError("Ongeldige embedding-rij ontvangen van Ollama.")
                norm_vec, was_norm = self._normalize_ollama_vec(raw_vec)
                all_vectors.append(norm_vec)
                if not was_norm:
                    all_already_norm = False

            prompt_eval_count = data.get("prompt_eval_count")
            if isinstance(prompt_eval_count, int) and prompt_eval_count > 0:
                total_tokens += prompt_eval_count
            else:
                total_tokens += sum(_estimate_tokens(t) for t in texts)

        return EmbeddingBatchResult(
            vectors=all_vectors,
            input_tokens=total_tokens,
            model_id=self.embedding_model_id,
            already_normalized=all_already_norm,
        )

    def embed_query(self, query: str) -> EmbeddingQueryResult:
        """Genereer één zoekvraagembedding via Ollama /api/embed."""
        prefix = "search_query: " if self._uses_nomic_prefix() else ""
        text = f"{prefix}{query.strip()}"
        payload: dict[str, Any] = {
            "model": self.embedding_model_name,
            "input": text,
            "dimensions": self.embedding_dimensions,
        }
        data = self._post_json("/api/embed", payload)
        embeddings = data.get("embeddings")
        if (
            not isinstance(embeddings, list)
            or len(embeddings) != 1
            or not isinstance(embeddings[0], list)
        ):
            raise ProviderResponseError("Ollama gaf geen geldige zoekvector terug.")

        norm_vec, was_norm = self._normalize_ollama_vec(embeddings[0])
        prompt_eval_count = data.get("prompt_eval_count")
        tokens = (
            prompt_eval_count
            if isinstance(prompt_eval_count, int) and prompt_eval_count > 0
            else _estimate_tokens(text)
        )
        return EmbeddingQueryResult(
            vector=norm_vec,
            input_tokens=tokens,
            model_id=self.embedding_model_id,
            already_normalized=was_norm,
        )

    def generate_structured(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: type[TModel],
        *,
        temperature: float = 0.0,
    ) -> StructuredGenerationResult[TModel]:
        """Genereer gestructureerde JSON via Ollama /api/chat (zonder tools)."""
        payload: dict[str, Any] = {
            "model": self.chat_model_name,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": response_schema.model_json_schema(),
            "options": {"temperature": temperature},
        }
        data = self._post_json("/api/chat", payload)
        message = data.get("message")
        raw_text = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ProviderResponseError("Ollama gaf een leeg antwoord terug.")

        try:
            parsed = response_schema.model_validate_json(raw_text)
        except Exception as exc:
            raise ProviderResponseError(
                "Het antwoord van Ollama voldeed niet aan het verwachte JSON-schema."
            ) from exc

        input_tokens = int(data.get("prompt_eval_count") or 0)
        output_tokens = int(data.get("eval_count") or 0)

        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=raw_text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=0,
            model_name=self.chat_model_name,
        )
