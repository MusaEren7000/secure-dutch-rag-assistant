"""Chat-endpoints (JSON en SSE-voortgangsstroom) voor gegronde Nederlandse antwoorden."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit_event
from app.auth.dependencies import AuthenticatedContext, get_rls_db, require_csrf
from app.chat.followup import ChatHistoryTurn
from app.chat.pdf_export import DossierMemoInput, VerifiedPdfCitation, build_dossier_memo_pdf
from app.chat.service import ChatAnswerResult, answer_question, stream_answer_question
from app.config import ROLE_LABEL_NL, UserRole, get_settings
from app.db.models import Document, DocumentChunk
from app.providers.errors import ProviderError
from app.providers.factory import get_chat_provider, get_embedding_provider
from app.retrieval.hybrid import SearchMode
from app.security.limits import enforce_user_rate_limit

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    """Vraag aan de beveiligde RAG-assistent (inclusief optionele vervolgvraag/scope)."""

    question: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=6, ge=1, le=12)
    mode: SearchMode = "hybrid"
    history: list[ChatHistoryTurn] = Field(default_factory=list, max_length=4)
    category: str | None = Field(default=None, max_length=64)
    document_id: uuid.UUID | None = None
    exclude_outdated: bool = False


class CitationResponse(BaseModel):
    """Geverifieerde bronverwijzing voor het zijpaneel in de UI."""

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


class ChatResponse(BaseModel):
    """Antwoord inclusief gevalideerde bronverwijzingen, beveiligingsvlaggen en metingen."""

    status: Literal["answered", "refused"]
    answer_markdown: str
    citations: list[CitationResponse]
    security_profile: str
    provider: str
    chat_model: str
    embedding_model_id: str
    search_mode: SearchMode
    latency_ms: float
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    estimated_cost_usd: str
    paid_equivalent_cost_usd: str
    injection_alerts: list[str]
    citation_validation_failed: bool
    unsafe_output_blocked: bool
    rewritten_query: str | None = None
    has_outdated_citation: bool = False
    outdated_warning_nl: str | None = None


def _to_chat_response(result: ChatAnswerResult) -> ChatResponse:
    return ChatResponse(
        status=result.status,
        answer_markdown=result.answer_markdown,
        citations=[CitationResponse(**cit.__dict__) for cit in result.citations],
        security_profile=result.security_profile,
        provider=result.provider,
        chat_model=result.chat_model,
        embedding_model_id=result.embedding_model_id,
        search_mode=result.search_mode,
        latency_ms=result.latency_ms,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        thinking_tokens=result.thinking_tokens,
        estimated_cost_usd=str(result.estimated_cost_usd),
        paid_equivalent_cost_usd=str(result.paid_equivalent_cost_usd),
        injection_alerts=result.injection_alerts,
        citation_validation_failed=result.citation_validation_failed,
        unsafe_output_blocked=result.unsafe_output_blocked,
        rewritten_query=result.rewritten_query,
        has_outdated_citation=result.has_outdated_citation,
        outdated_warning_nl=result.outdated_warning_nl,
    )


def _format_sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("", response_model=ChatResponse)
def chat_endpoint(
    payload: ChatRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatResponse:
    """Beantwoord een Nederlandse vraag uitsluitend op basis van toegestane documenten."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "chat", settings.rate_limit_requests_per_minute)

    embedding_provider = get_embedding_provider(settings)
    chat_provider = get_chat_provider(settings)

    try:
        result = answer_question(
            db,
            question=payload.question,
            user_id=ctx.user.id,
            user_access_level=ctx.user.access_level,
            settings=settings,
            embedding_provider=embedding_provider,
            chat_provider=chat_provider,
            top_k=payload.top_k,
            mode=payload.mode,
            history=payload.history,
            category=payload.category,
            document_id=payload.document_id,
            exclude_outdated=payload.exclude_outdated,
            record_audit=True,
            username=ctx.user.username,
            role=ctx.user.role,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return _to_chat_response(result)


class ExportPdfRequest(BaseModel):
    """Gegevens voor het exporteren van een RLS-gecontroleerde PDF-dossiernotitie."""

    question: str = Field(min_length=1, max_length=2000)
    answer_markdown: str = Field(min_length=1, max_length=12000)
    citation_chunk_ids: list[uuid.UUID] = Field(default_factory=list, max_length=12)
    citation_quotes: dict[str, str] = Field(default_factory=dict)
    outdated_warning_nl: str | None = Field(default=None, max_length=500)
    rewritten_query: str | None = Field(default=None, max_length=500)


@router.post("/export-pdf")
def export_dossier_pdf_endpoint(
    payload: ExportPdfRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> Response:
    """Genereer een zakelijke PDF-dossiernotitie; elke bron wordt opnieuw via RLS geverifieerd."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "export_pdf", settings.rate_limit_requests_per_minute)

    verified_citations: list[VerifiedPdfCitation] = []
    ordered_unique_ids = list(dict.fromkeys(payload.citation_chunk_ids))
    if ordered_unique_ids:
        stmt = (
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.id.in_(ordered_unique_ids),
                DocumentChunk.access_level <= ctx.user.access_level,
                Document.access_level <= ctx.user.access_level,
            )
        )
        rows = db.execute(stmt).all()
        pair_by_id = {chunk.id: (chunk, doc) for chunk, doc in rows}

        cit_idx = 1
        for cid in ordered_unique_ids:
            pair = pair_by_id.get(cid)
            if pair is None:
                # Verboden of onbekende chunks worden stil geweerd (fail-closed RLS).
                continue
            chunk, doc = pair
            raw_quote = payload.citation_quotes.get(str(cid), "").strip()
            quote_text = raw_quote[:320] if raw_quote else chunk.content.strip()[:220]
            verified_citations.append(
                VerifiedPdfCitation(
                    citation_index=cit_idx,
                    title=chunk.title,
                    filename=doc.filename,
                    file_type=doc.file_type,
                    category=doc.category,
                    document_date=chunk.document_date,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    access_level=chunk.access_level,
                    status_note=doc.status_note,
                    quote=quote_text,
                )
            )
            cit_idx += 1

    now_utc = datetime.now(UTC)
    role_label = ROLE_LABEL_NL.get(UserRole(ctx.user.role), ctx.user.role)
    pdf_bytes = build_dossier_memo_pdf(
        DossierMemoInput(
            question=payload.question.strip(),
            answer_markdown=payload.answer_markdown.strip(),
            citations=verified_citations,
            user_display_name=ctx.user.display_name,
            user_role_label=role_label,
            user_access_level=ctx.user.access_level,
            security_profile=settings.security_profile.value,
            generated_at=now_utc,
            outdated_warning_nl=payload.outdated_warning_nl,
            rewritten_query=payload.rewritten_query,
        )
    )

    # Log uitsluitend veilige metagegevens (nooit vraag- of antwoordtekst).
    record_audit_event(
        db,
        user_id=ctx.user.id,
        username=ctx.user.username,
        role=ctx.user.role,
        action="export_pdf",
        status="exported",
        cited_titles=[c.title for c in verified_citations],
    )

    filename = f"dossiernotitie-{now_utc.strftime('%Y-%m-%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post("/stream")
def chat_stream_endpoint(
    payload: ChatRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> StreamingResponse:
    """Stream echte voortgangsstappen en het gevalideerde eindantwoord als SSE."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "chat", settings.rate_limit_requests_per_minute)

    embedding_provider = get_embedding_provider(settings)
    chat_provider = get_chat_provider(settings)

    def _event_generator() -> Iterator[str]:
        try:
            for event in stream_answer_question(
                db,
                question=payload.question,
                user_id=ctx.user.id,
                user_access_level=ctx.user.access_level,
                settings=settings,
                embedding_provider=embedding_provider,
                chat_provider=chat_provider,
                top_k=payload.top_k,
                mode=payload.mode,
                history=payload.history,
                category=payload.category,
                document_id=payload.document_id,
                exclude_outdated=payload.exclude_outdated,
                record_audit=True,
                username=ctx.user.username,
                role=ctx.user.role,
            ):
                if event[0] == "progress":
                    _, step, message_nl = event
                    yield _format_sse("progress", {"step": step, "message_nl": message_nl})
                else:
                    _, result = event
                    yield _format_sse("result", _to_chat_response(result).model_dump(mode="json"))
        except ProviderError as exc:
            yield _format_sse("error", {"status": exc.status_code, "detail": exc.detail})
        except HTTPException as exc:
            yield _format_sse("error", {"status": exc.status_code, "detail": str(exc.detail)})
        except Exception:
            yield _format_sse(
                "error",
                {
                    "status": 500,
                    "detail": "Er ging iets mis bij het beantwoorden. Probeer het opnieuw.",
                },
            )

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )
