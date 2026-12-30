"""Schema en server-side validatie van bronverwijzingen en weigeringen."""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.chat.prompts import REFUSAL_MESSAGE_NL
from app.retrieval.hybrid import RetrievedChunk
from app.security.sanitize import sanitize_answer_markdown

_INLINE_CITATION_RE = re.compile(r"\[(\d+)\]")


class CitationValidationError(ValueError):
    """Opgeworpen wanneer een bronverwijzing niet bij dit verzoek of deze rol hoort."""


class LLMCitationItem(BaseModel):
    """Eén bronverwijzing zoals teruggegeven door het taalmodel."""

    source_id: int = Field(description="Het bronnummer (1..N) van het gebruikte fragment.")
    quote: str = Field(description="Kort letterlijk citaat uit het bronfragment.")


class LLMChatStructuredOutput(BaseModel):
    """Verwacht JSON-schema voor gegronde antwoorden en weigeringen."""

    status: Literal["answered", "refused"]
    answer_nl: str
    citations: list[LLMCitationItem] = Field(default_factory=list)


@dataclass(frozen=True)
class ValidatedCitation:
    """In code geverifieerde bronverwijzing gekoppeld aan een echt database-fragment."""

    citation_index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    filename: str
    file_type: str
    category: str
    page_number: int | None
    section_title: str | None
    document_date: date
    access_level: int
    status_note: str | None
    quote: str


@dataclass(frozen=True)
class FinalizedAnswer:
    """Volledig gevalideerd en gesanitiseerd antwoord klaar voor de API-response."""

    status: Literal["answered", "refused"]
    answer_markdown: str
    citations: list[ValidatedCitation]
    citation_validation_failed: bool
    unsafe_output_blocked: bool


def validate_citations_belong_to_request(
    citations: Sequence[ValidatedCitation],
    retrieved_chunks: Sequence[RetrievedChunk],
    user_access_level: int,
) -> None:
    """Controleer deterministisch dat elke citatie uit dit verzoek en deze rol komt."""
    allowed_ids = {chunk.chunk_id for chunk in retrieved_chunks}
    for citation in citations:
        if citation.chunk_id not in allowed_ids:
            raise CitationValidationError(
                f"Ongeldige bronverwijzing gedetecteerd: chunk_id={citation.chunk_id} "
                "is niet opgehaald voor dit verzoek."
            )
        if citation.access_level > user_access_level:
            raise CitationValidationError(
                f"Ongeautoriseerde bronverwijzing gedetecteerd: chunk_id={citation.chunk_id} "
                f"heeft toegangsniveau {citation.access_level} > {user_access_level}."
            )


def _refused_result(
    *,
    citation_validation_failed: bool = False,
    unsafe_output_blocked: bool = False,
) -> FinalizedAnswer:
    return FinalizedAnswer(
        status="refused",
        answer_markdown=REFUSAL_MESSAGE_NL,
        citations=[],
        citation_validation_failed=citation_validation_failed,
        unsafe_output_blocked=unsafe_output_blocked,
    )


def _looks_like_refusal(answer_text: str) -> bool:
    normalized = " ".join(answer_text.strip().lower().split())
    target = REFUSAL_MESSAGE_NL.lower().rstrip(".")
    return normalized == target or normalized.startswith(target)


def finalize_grounded_answer(
    llm_output: LLMChatStructuredOutput,
    retrieved_chunks: Sequence[RetrievedChunk],
    *,
    user_access_level: int,
) -> FinalizedAnswer:
    """Valideer citaties, dwing exacte weigering af en sanitiseer de Markdown-uitvoer."""
    sanitized = sanitize_answer_markdown(llm_output.answer_nl)
    clean_answer = sanitized.clean_markdown

    if llm_output.status == "refused" or not clean_answer or _looks_like_refusal(clean_answer):
        return _refused_result(unsafe_output_blocked=sanitized.unsafe_output_blocked)

    allowed_by_source_id: dict[int, RetrievedChunk] = {
        idx: chunk for idx, chunk in enumerate(retrieved_chunks, start=1)
    }

    inline_ids = [int(m) for m in _INLINE_CITATION_RE.findall(clean_answer)]
    structured_ids = [item.source_id for item in llm_output.citations]

    # Fail-closed als een citatienummer buiten de opgehaalde bronnen valt.
    all_referenced = [*inline_ids, *structured_ids]
    if any(src_id not in allowed_by_source_id for src_id in all_referenced):
        return _refused_result(
            citation_validation_failed=True,
            unsafe_output_blocked=sanitized.unsafe_output_blocked,
        )

    # Elke feitelijke beantwoording moet minimaal één geldige bronverwijzing hebben.
    if not all_referenced:
        return _refused_result(
            citation_validation_failed=True,
            unsafe_output_blocked=sanitized.unsafe_output_blocked,
        )

    # Hernummer gebruikte bronnen netjes naar [1], [2], ... in volgorde van voorkomen.
    quote_by_source: dict[int, str] = {}
    for item in llm_output.citations:
        if item.source_id not in quote_by_source:
            safe_quote = sanitize_answer_markdown(item.quote).clean_markdown[:400]
            quote_by_source[item.source_id] = safe_quote

    ordered_source_ids: list[int] = []
    for src_id in [*inline_ids, *structured_ids]:
        if src_id not in ordered_source_ids:
            ordered_source_ids.append(src_id)

    remap: dict[int, int] = {
        old_id: new_idx for new_idx, old_id in enumerate(ordered_source_ids, start=1)
    }

    def _rewrite_marker(match: re.Match[str]) -> str:
        old_id = int(match.group(1))
        return f"[{remap[old_id]}]"

    if inline_ids:
        final_markdown = _INLINE_CITATION_RE.sub(_rewrite_marker, clean_answer)
    else:
        markers = " ".join(f"[{remap[src_id]}]" for src_id in ordered_source_ids)
        final_markdown = f"{clean_answer} {markers}".strip()

    validated_citations: list[ValidatedCitation] = []
    for old_id in ordered_source_ids:
        chunk = allowed_by_source_id[old_id]
        fallback_quote = sanitize_answer_markdown(chunk.content[:220]).clean_markdown
        validated_citations.append(
            ValidatedCitation(
                citation_index=remap[old_id],
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                title=chunk.title,
                filename=chunk.filename,
                file_type=chunk.file_type,
                category=chunk.category,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                document_date=chunk.document_date,
                access_level=chunk.access_level,
                status_note=chunk.status_note,
                quote=quote_by_source.get(old_id) or fallback_quote,
            )
        )

    validate_citations_belong_to_request(
        validated_citations,
        retrieved_chunks,
        user_access_level,
    )

    return FinalizedAnswer(
        status="answered",
        answer_markdown=final_markdown,
        citations=validated_citations,
        citation_validation_failed=False,
        unsafe_output_blocked=sanitized.unsafe_output_blocked,
    )
