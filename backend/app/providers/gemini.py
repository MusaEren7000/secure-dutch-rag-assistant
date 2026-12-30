"""Officiële Google Gemini-provider via de google-genai SDK (zonder tools)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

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

MAX_EMBED_BATCH_ITEMS = 16
MAX_EMBED_BATCH_TOKENS = 6000


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _format_doc_for_embedding_2(item: EmbedDocumentInput) -> str:
    clean_title = item.title.strip() if item.title.strip() else "none"
    return f"title: {clean_title} | text: {item.text}"


def _format_query_for_embedding_2(query: str) -> str:
    return f"task: search result | query: {query.strip()}"


def _map_gemini_exception(exc: Exception) -> ProviderError:
    """Vertaal SDK- en netwerkfouten naar duidelijke Nederlandse providerfouten."""
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return ProviderTimeoutError(
            "De Gemini AI-service reageerde te traag (time-out). Probeer het opnieuw."
        )
    if isinstance(exc, genai_errors.APIError):
        code = int(getattr(exc, "code", 0) or 0)
        if code == 429:
            return ProviderRateLimitError(
                "Het huidige verzoek- of daglimiet van Google AI Studio is bereikt (HTTP 429). "
                "Wacht even en probeer het opnieuw."
            )
        if code in (401, 403):
            return ProviderConfigError(
                "De Gemini API-sleutel is ongeldig of mist rechten. Controleer GEMINI_API_KEY."
            )
        if code == 408 or code == 504:
            return ProviderTimeoutError(
                "De Gemini AI-service gaf een time-out terug. Probeer het opnieuw."
            )
        if code >= 500:
            return ProviderUnavailableError(
                "De Gemini AI-service is tijdelijk niet beschikbaar. Probeer het zo opnieuw."
            )
        return ProviderResponseError(
            f"De Gemini AI-service kon het verzoek niet verwerken (status {code})."
        )
    if isinstance(exc, (httpx.RequestError, OSError)):
        return ProviderUnavailableError(
            "Kan geen verbinding maken met de Gemini AI-service. Controleer het netwerk."
        )
    return ProviderResponseError("Onverwachte fout tijdens communicatie met de Gemini AI-service.")


class GeminiProvider:
    """ModelProvider-implementatie bovenop de officiële google-genai SDK."""

    provider_name: ProviderName = ProviderName.GEMINI

    def __init__(
        self,
        *,
        api_key: str,
        chat_model_name: str = "gemini-3.5-flash-lite",
        embedding_model_name: str = "gemini-embedding-2",
        embedding_dimensions: int = 768,
        thinking_level: str = "minimal",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        initial_backoff_seconds: float = 0.5,
        client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key = api_key.strip()
        self.chat_model_name = chat_model_name.strip()
        self.embedding_model_name = embedding_model_name.strip()
        self.embedding_dimensions = embedding_dimensions
        self._thinking_level = thinking_level.strip().lower()
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._initial_backoff_seconds = initial_backoff_seconds
        self._sleep_fn = sleep_fn
        self._client = client

    @property
    def embedding_model_id(self) -> str:
        return f"{self.provider_name.value}:{self.embedding_model_name}:{self.embedding_dimensions}"

    def is_configured(self) -> bool:
        return self._client is not None or bool(self._api_key)

    def _get_client(self) -> Any:
        if self._client is None:
            if not self._api_key:
                raise ProviderConfigError(
                    "GEMINI_API_KEY is nog niet ingesteld in .env. Vul uw gratis Google AI Studio-"
                    "sleutel in of schakel over naar EMBEDDING_PROVIDER=ollama."
                )
            # Let op: google-genai HttpOptions.timeout verwacht milliseconden.
            timeout_ms = int(self._timeout_seconds * 1000)
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )
        return self._client

    def _is_embedding_2(self) -> bool:
        return "embedding-2" in self.embedding_model_name.lower()

    def _effective_thinking_level(self) -> str:
        # gemini-3.8-flash ondersteunt 'minimal' niet; gebruik minimaal 'low'.
        if (
            "gemini-3.8-flash" in self.chat_model_name.lower()
            and self._thinking_level == "minimal"
        ):
            return "low"
        return self._thinking_level

    def _embed_single_batch(
        self,
        batch: Sequence[EmbedDocumentInput],
    ) -> tuple[list[list[float]], int, bool]:
        client = self._get_client()

        if self._is_embedding_2():
            # Cruciaal: wikkel elk fragment in een apart Content-object, anders
            # voegt gemini-embedding-2 alles samen tot één enkele vector.
            contents: Any = [
                types.Content(
                    parts=[types.Part.from_text(text=_format_doc_for_embedding_2(item))]
                )
                for item in batch
            ]
            config = types.EmbedContentConfig(output_dimensionality=self.embedding_dimensions)
        else:
            contents = [item.text for item in batch]
            config = types.EmbedContentConfig(
                output_dimensionality=self.embedding_dimensions,
                task_type="RETRIEVAL_DOCUMENT",
            )

        def _call() -> Any:
            try:
                return client.models.embed_content(
                    model=self.embedding_model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                raise _map_gemini_exception(exc) from exc

        response = run_with_retries(
            "gemini.embed_documents",
            _call,
            max_retries=self._max_retries,
            initial_backoff_seconds=self._initial_backoff_seconds,
            sleep_fn=self._sleep_fn,
        )

        embeddings = getattr(response, "embeddings", None) or []
        if len(embeddings) != len(batch):
            raise ProviderResponseError(
                f"Gemini gaf {len(embeddings)} embeddings terug voor {len(batch)} fragmenten."
            )

        vectors: list[list[float]] = []
        all_already_norm = True
        for emb in embeddings:
            raw_vals = getattr(emb, "values", None)
            if raw_vals is None:
                raise ProviderResponseError("Gemini gaf een lege embedding terug.")
            norm_vec, was_norm = ensure_normalized_vector(raw_vals, self.embedding_dimensions)
            vectors.append(norm_vec)
            if not was_norm:
                all_already_norm = False

        token_count = sum(_estimate_tokens(item.title + " " + item.text) for item in batch)
        return vectors, token_count, all_already_norm

    def embed_documents(self, items: Sequence[EmbedDocumentInput]) -> EmbeddingBatchResult:
        """Embed documentfragmenten in veilige batches binnen de 8.192-token limiet."""
        if not items:
            return EmbeddingBatchResult(
                vectors=[],
                input_tokens=0,
                model_id=self.embedding_model_id,
                already_normalized=True,
            )
        if not self.is_configured():
            raise ProviderConfigError(
                "GEMINI_API_KEY is nog niet ingesteld in .env. Vul uw gratis Google AI Studio-"
                "sleutel in of schakel over naar EMBEDDING_PROVIDER=ollama."
            )

        all_vectors: list[list[float]] = []
        total_tokens = 0
        all_already_norm = True

        current_batch: list[EmbedDocumentInput] = []
        current_tokens = 0

        for item in items:
            est = _estimate_tokens(item.title + " " + item.text) + 16
            if current_batch and (
                len(current_batch) >= MAX_EMBED_BATCH_ITEMS
                or current_tokens + est > MAX_EMBED_BATCH_TOKENS
            ):
                vecs, toks, was_norm = self._embed_single_batch(current_batch)
                all_vectors.extend(vecs)
                total_tokens += toks
                all_already_norm = all_already_norm and was_norm
                current_batch = []
                current_tokens = 0

            current_batch.append(item)
            current_tokens += est

        if current_batch:
            vecs, toks, was_norm = self._embed_single_batch(current_batch)
            all_vectors.extend(vecs)
            total_tokens += toks
            all_already_norm = all_already_norm and was_norm

        return EmbeddingBatchResult(
            vectors=all_vectors,
            input_tokens=total_tokens,
            model_id=self.embedding_model_id,
            already_normalized=all_already_norm,
        )

    def embed_query(self, query: str) -> EmbeddingQueryResult:
        """Embed één zoekvraag met het juiste retrieval-taskformaat."""
        client = self._get_client()

        if self._is_embedding_2():
            contents: Any = _format_query_for_embedding_2(query)
            config = types.EmbedContentConfig(output_dimensionality=self.embedding_dimensions)
        else:
            contents = query.strip()
            config = types.EmbedContentConfig(
                output_dimensionality=self.embedding_dimensions,
                task_type="RETRIEVAL_QUERY",
            )

        def _call() -> Any:
            try:
                return client.models.embed_content(
                    model=self.embedding_model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                raise _map_gemini_exception(exc) from exc

        response = run_with_retries(
            "gemini.embed_query",
            _call,
            max_retries=self._max_retries,
            initial_backoff_seconds=self._initial_backoff_seconds,
            sleep_fn=self._sleep_fn,
        )

        embeddings = getattr(response, "embeddings", None) or []
        if len(embeddings) != 1 or getattr(embeddings[0], "values", None) is None:
            raise ProviderResponseError("Gemini gaf geen geldige zoekvector terug.")

        vector, was_norm = ensure_normalized_vector(
            embeddings[0].values, self.embedding_dimensions
        )
        return EmbeddingQueryResult(
            vector=vector,
            input_tokens=_estimate_tokens(query),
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
        """Genereer gestructureerde JSON zonder tools (geen web, shell of e-mail)."""
        client = self._get_client()
        thinking_level = self._effective_thinking_level()

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
        )

        def _call() -> Any:
            try:
                return client.models.generate_content(
                    model=self.chat_model_name,
                    contents=user_prompt,
                    config=config,
                )
            except Exception as exc:
                raise _map_gemini_exception(exc) from exc

        response = run_with_retries(
            "gemini.generate_structured",
            _call,
            max_retries=self._max_retries,
            initial_backoff_seconds=self._initial_backoff_seconds,
            sleep_fn=self._sleep_fn,
        )

        raw_text = getattr(response, "text", None) or ""
        parsed_obj = getattr(response, "parsed", None)

        if isinstance(parsed_obj, response_schema):
            parsed = parsed_obj
        else:
            if not raw_text.strip():
                raise ProviderResponseError("Gemini gaf een leeg antwoord terug.")
            try:
                parsed = response_schema.model_validate_json(raw_text)
            except Exception as exc:
                raise ProviderResponseError(
                    "Het antwoord van Gemini voldeed niet aan het verwachte JSON-schema."
                ) from exc

        usage = getattr(response, "usage_metadata", None)
        input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        thinking_tokens = int(getattr(usage, "thoughts_token_count", 0) or 0)

        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=raw_text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=thinking_tokens,
            model_name=self.chat_model_name,
        )
