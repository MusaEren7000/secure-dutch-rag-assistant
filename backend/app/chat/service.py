"""End-to-end gegronde RAG-chatdienst zonder tools, met voortgangsstappen en auditlog."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.audit.service import record_audit_event
from app.chat.citations import (
    LLMChatStructuredOutput,
    ValidatedCitation,
    finalize_grounded_answer,
)
from app.chat.followup import ChatHistoryTurn, rewrite_followup_query
from app.chat.pricing import calculate_call_cost_usd
from app.chat.prompts import REFUSAL_MESSAGE_NL, build_chat_prompts
from app.config import Settings
from app.providers.base import ModelProvider
from app.retrieval.hybrid import (
    RetrievedChunk,
    SearchMode,
    hybrid_search,
    is_outdated_status_note,
)
from app.security.limits import enforce_daily_usage_cap, record_chat_usage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatAnswerResult:
    """Volledig resultaat van één vraag aan de RAG-assistent."""

    status: Literal["answered", "refused"]
    answer_markdown: str
    citations: list[ValidatedCitation]
    retrieved_chunks: list[RetrievedChunk]
    security_profile: str
    provider: str
    chat_model: str
    embedding_model_id: str
    search_mode: SearchMode
    latency_ms: float
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    estimated_cost_usd: Decimal
    paid_equivalent_cost_usd: Decimal
    injection_alerts: list[str]
    citation_validation_failed: bool
    unsafe_output_blocked: bool
    rewritten_query: str | None = None
    has_outdated_citation: bool = False
    outdated_warning_nl: str | None = None


ProgressEvent = tuple[Literal["progress"], str, str]
ResultEvent = tuple[Literal["result"], ChatAnswerResult]
ChatStreamEvent = ProgressEvent | ResultEvent


def _build_outdated_warning(citations: Sequence[ValidatedCitation]) -> tuple[bool, str | None]:
    if not citations:
        return False, None
    outdated_titles = [
        cit.title for cit in citations if is_outdated_status_note(cit.status_note)
    ]
    if not outdated_titles:
        return False, None
    if len(outdated_titles) < len(citations):
        joined = ", ".join(dict.fromkeys(outdated_titles))
        return (
            True,
            f"Let op: één van de geciteerde bronnen is verouderd of vervangen ({joined}). "
            "Het hoofdantwoord is gebaseerd op het actuele document.",
        )
    joined = ", ".join(dict.fromkeys(outdated_titles))
    return (
        True,
        f"Let op: dit antwoord verwijst uitsluitend naar een verouderd of vervangen document "
        f"({joined}). Controleer of er een nieuwere versie beschikbaar is.",
    )


def stream_answer_question(
    db: Session,
    *,
    question: str,
    user_id: uuid.UUID,
    user_access_level: int,
    settings: Settings,
    embedding_provider: ModelProvider,
    chat_provider: ModelProvider,
    top_k: int = 6,
    mode: SearchMode = "hybrid",
    history: Sequence[ChatHistoryTurn] = (),
    category: str | None = None,
    document_id: uuid.UUID | None = None,
    exclude_outdated: bool = False,
    enforce_cap: bool = True,
    record_usage: bool = True,
    record_audit: bool = False,
    username: str = "",
    role: str = "",
    auto_index_if_configured: bool = True,
) -> Iterator[ChatStreamEvent]:
    """Voer de RAG-pijplijn uit en geef echte voortgangsstappen + gevalideerd eindresultaat."""
    started = time.perf_counter()

    yield ("progress", "permissions", "Toegangsrechten controleren…")
    if enforce_cap:
        enforce_daily_usage_cap(db, settings)

    effective_query = question.strip()
    rewritten_query: str | None = None
    if history:
        yield ("progress", "rewrite", "Vervolgvraag verduidelijken…")
        candidate, used_history = rewrite_followup_query(question, history, chat_provider)
        if used_history:
            effective_query = candidate
            rewritten_query = candidate

    yield ("progress", "retrieval", "Toegestane bronnen doorzoeken…")
    retrieved = hybrid_search(
        db,
        query=effective_query,
        user_access_level=user_access_level,
        provider=embedding_provider,
        top_k=top_k,
        mode=mode,
        auto_index_if_configured=auto_index_if_configured,
        category=category,
        document_id=document_id,
        exclude_outdated=exclude_outdated,
    )

    if not retrieved:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if record_audit:
            record_audit_event(
                db,
                user_id=user_id,
                username=username,
                role=role,
                action="chat",
                status="refused",
                search_mode=mode,
                cited_titles=(),
                injection_alerts_count=0,
                latency_ms=elapsed_ms,
                estimated_cost_usd=Decimal("0"),
                paid_equivalent_cost_usd=Decimal("0"),
            )
        yield (
            "result",
            ChatAnswerResult(
                status="refused",
                answer_markdown=REFUSAL_MESSAGE_NL,
                citations=[],
                retrieved_chunks=[],
                security_profile=settings.security_profile.value,
                provider=chat_provider.provider_name.value,
                chat_model=chat_provider.chat_model_name,
                embedding_model_id=embedding_provider.embedding_model_id,
                search_mode=mode,
                latency_ms=elapsed_ms,
                input_tokens=0,
                output_tokens=0,
                thinking_tokens=0,
                estimated_cost_usd=Decimal("0.000000"),
                paid_equivalent_cost_usd=Decimal("0.000000"),
                injection_alerts=[],
                citation_validation_failed=False,
                unsafe_output_blocked=False,
                rewritten_query=rewritten_query,
                has_outdated_citation=False,
                outdated_warning_nl=None,
            ),
        )
        return

    yield (
        "progress",
        "generation",
        f"Antwoord opstellen uit {len(retrieved)} bronpassage"
        f"{'' if len(retrieved) == 1 else 's'}…",
    )
    built_prompt = build_chat_prompts(
        question=effective_query,
        chunks=retrieved,
        security_profile=settings.security_profile,
    )

    gen_result = chat_provider.generate_structured(
        built_prompt.system_instruction,
        built_prompt.user_prompt,
        LLMChatStructuredOutput,
        temperature=0.0,
    )

    yield ("progress", "validation", "Citaten en veiligheid verifiëren…")
    finalized = finalize_grounded_answer(
        gen_result.parsed,
        retrieved,
        user_access_level=user_access_level,
    )
    has_outdated, outdated_warning = _build_outdated_warning(finalized.citations)

    billed_cost, paid_equiv = calculate_call_cost_usd(
        chat_provider.provider_name.value,
        gen_result.model_name,
        gen_result.input_tokens,
        gen_result.output_tokens,
        gen_result.thinking_tokens,
        gemini_billing_tier=settings.gemini_billing_tier,
    )

    if record_usage:
        record_chat_usage(
            db,
            user_id=user_id,
            provider=chat_provider.provider_name.value,
            model_name=gen_result.model_name,
            input_tokens=gen_result.input_tokens,
            output_tokens_total=gen_result.output_tokens + gen_result.thinking_tokens,
            billed_cost_usd=billed_cost,
        )

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    if record_audit:
        record_audit_event(
            db,
            user_id=user_id,
            username=username,
            role=role,
            action="chat",
            status=finalized.status,
            search_mode=mode,
            cited_titles=[c.title for c in finalized.citations],
            injection_alerts_count=len(built_prompt.injection_alerts),
            latency_ms=elapsed_ms,
            estimated_cost_usd=billed_cost,
            paid_equivalent_cost_usd=paid_equiv,
        )

    # Log uitsluitend veilige metagegevens (nooit vragen of documenttekst).
    logger.info(
        "Chat-antwoord afgerond: status=%s profile=%s model=%s citaties=%d "
        "in_tokens=%d out_tokens=%d alerts=%d latency_ms=%.1f",
        finalized.status,
        settings.security_profile.value,
        gen_result.model_name,
        len(finalized.citations),
        gen_result.input_tokens,
        gen_result.output_tokens,
        len(built_prompt.injection_alerts),
        elapsed_ms,
    )

    yield (
        "result",
        ChatAnswerResult(
            status=finalized.status,
            answer_markdown=finalized.answer_markdown,
            citations=finalized.citations,
            retrieved_chunks=retrieved,
            security_profile=settings.security_profile.value,
            provider=chat_provider.provider_name.value,
            chat_model=gen_result.model_name,
            embedding_model_id=embedding_provider.embedding_model_id,
            search_mode=mode,
            latency_ms=elapsed_ms,
            input_tokens=gen_result.input_tokens,
            output_tokens=gen_result.output_tokens,
            thinking_tokens=gen_result.thinking_tokens,
            estimated_cost_usd=billed_cost,
            paid_equivalent_cost_usd=paid_equiv,
            injection_alerts=built_prompt.injection_alerts,
            citation_validation_failed=finalized.citation_validation_failed,
            unsafe_output_blocked=finalized.unsafe_output_blocked,
            rewritten_query=rewritten_query,
            has_outdated_citation=has_outdated,
            outdated_warning_nl=outdated_warning,
        ),
    )


def answer_question(
    db: Session,
    *,
    question: str,
    user_id: uuid.UUID,
    user_access_level: int,
    settings: Settings,
    embedding_provider: ModelProvider,
    chat_provider: ModelProvider,
    top_k: int = 6,
    mode: SearchMode = "hybrid",
    history: Sequence[ChatHistoryTurn] = (),
    category: str | None = None,
    document_id: uuid.UUID | None = None,
    exclude_outdated: bool = False,
    enforce_cap: bool = True,
    record_usage: bool = True,
    record_audit: bool = False,
    username: str = "",
    role: str = "",
    auto_index_if_configured: bool = True,
) -> ChatAnswerResult:
    """Synchrone wrapper rond stream_answer_question voor API en evaluatie."""
    final_result: ChatAnswerResult | None = None
    for event in stream_answer_question(
        db,
        question=question,
        user_id=user_id,
        user_access_level=user_access_level,
        settings=settings,
        embedding_provider=embedding_provider,
        chat_provider=chat_provider,
        top_k=top_k,
        mode=mode,
        history=history,
        category=category,
        document_id=document_id,
        exclude_outdated=exclude_outdated,
        enforce_cap=enforce_cap,
        record_usage=record_usage,
        record_audit=record_audit,
        username=username,
        role=role,
        auto_index_if_configured=auto_index_if_configured,
    ):
        if event[0] == "result":
            final_result = event[1]
    if final_result is None:
        raise RuntimeError("RAG-pijplijn leverde geen eindresultaat op.")
    return final_result
