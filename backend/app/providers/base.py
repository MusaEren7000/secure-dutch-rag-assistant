"""Uniforme ModelProvider-interface voor embeddings en gestructureerde antwoorden."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.config import ProviderName

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass(frozen=True)
class EmbedDocumentInput:
    """Invoer voor het embedden van één documentfragment."""

    title: str
    text: str


@dataclass(frozen=True)
class EmbeddingBatchResult:
    """Resultaat van een batch embedding-aanroep."""

    vectors: list[list[float]]
    input_tokens: int
    model_id: str
    already_normalized: bool


@dataclass(frozen=True)
class EmbeddingQueryResult:
    """Resultaat van het embedden van één zoekvraag."""

    vector: list[float]
    input_tokens: int
    model_id: str
    already_normalized: bool


@dataclass(frozen=True)
class StructuredGenerationResult[TModel: BaseModel]:
    """Resultaat van een gestructureerde LLM-aanroep (zonder tools)."""

    parsed: TModel
    raw_text: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    model_name: str


class ModelProvider(Protocol):
    """Gemeenschappelijke interface voor Gemini en Ollama."""

    provider_name: ProviderName
    embedding_model_name: str
    embedding_dimensions: int
    chat_model_name: str

    @property
    def embedding_model_id(self) -> str:
        """Unieke sleutel om vectoren van verschillende modellen strikt gescheiden te houden."""
        ...

    def is_configured(self) -> bool:
        """Geef aan of de provider de benodigde configuratie heeft om te draaien."""
        ...

    def embed_documents(self, items: Sequence[EmbedDocumentInput]) -> EmbeddingBatchResult:
        """Genereer genormaliseerde embeddings voor één of meerdere documentfragmenten."""
        ...

    def embed_query(self, query: str) -> EmbeddingQueryResult:
        """Genereer één genormaliseerde embedding voor een zoekvraag."""
        ...

    def generate_structured(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: type[TModel],
        *,
        temperature: float = 0.0,
    ) -> StructuredGenerationResult[TModel]:
        """Genereer een gestructureerd JSON-antwoord volgens response_schema (zonder tools)."""
        ...
