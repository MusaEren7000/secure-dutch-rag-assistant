"""API-endpoints voor server-side chatgeschiedenis met per-user PostgreSQL FORCE RLS."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.audit.service import record_audit_event
from app.auth.dependencies import (
    AuthenticatedContext,
    get_rls_db,
    require_authenticated_user,
    require_csrf,
)
from app.chat.pdf_export import (
    ThreadMemoInput,
    ThreadPdfTurn,
    VerifiedPdfCitation,
    build_thread_memo_pdf,
)
from app.chat.title_generator import generate_thread_title
from app.config import ROLE_LABEL_NL, UserRole, get_settings
from app.db.models import ChatMessage, ChatThread, Document, DocumentChunk
from app.providers.factory import get_chat_provider
from app.security.limits import enforce_user_rate_limit

router = APIRouter(prefix="/api/threads", tags=["threads"])

MAX_THREADS_PER_USER = 30
MAX_TITLE_LENGTH = 80
MAX_PAYLOAD_BYTES = 131_072
ALLOWED_PAYLOAD_KEYS = frozenset(
    {
        "chatResponse",
        "searchResponse",
        "fallbackSearch",
        "feedbackRating",
        "feedbackReason",
        "error",
        "errorStatus",
    }
)
_WHITESPACE_RE = re.compile(r"\s+")


class ChatMessageIn(BaseModel):
    id: uuid.UUID | None = None
    kind: Literal["rag", "retrieval"]
    question: str = Field(min_length=1, max_length=2000)
    payload_json: dict[str, Any] = Field(default_factory=dict)


class ChatMessageUpdate(BaseModel):
    payload_json: dict[str, Any] = Field(default_factory=dict)


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    kind: Literal["rag", "retrieval"]
    question: str
    payload_json: dict[str, Any]
    created_at: datetime


class ChatThreadCreate(BaseModel):
    id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    pinned: bool = False
    initial_message: ChatMessageIn | None = None


class ChatThreadUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    pinned: bool | None = None


class ChatThreadOut(BaseModel):
    id: uuid.UUID
    title: str
    pinned: bool
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageOut]


class ThreadDeleteResponse(BaseModel):
    detail: str


def _normalize_title(raw: str) -> str:
    cleaned = _WHITESPACE_RE.sub(" ", raw).strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Titel mag niet leeg zijn.",
        )
    return cleaned[:MAX_TITLE_LENGTH]


def _sanitize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    filtered = {k: v for k, v in payload.items() if k in ALLOWED_PAYLOAD_KEYS}
    encoded = json.dumps(filtered, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Gespreksdata overschrijdt de maximale grootte.",
        )
    return filtered


def _message_to_out(msg: ChatMessage) -> ChatMessageOut:
    kind: Literal["rag", "retrieval"] = "retrieval" if msg.kind == "retrieval" else "rag"
    return ChatMessageOut(
        id=msg.id,
        thread_id=msg.thread_id,
        kind=kind,
        question=msg.question,
        payload_json=dict(msg.payload_json) if msg.payload_json else {},
        created_at=msg.created_at,
    )


def _thread_to_out(thread: ChatThread, messages: list[ChatMessage] | None = None) -> ChatThreadOut:
    items = messages if messages is not None else list(thread.messages)
    return ChatThreadOut(
        id=thread.id,
        title=thread.title,
        pinned=thread.pinned,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[_message_to_out(m) for m in items],
    )


def _prune_excess_threads(db: Session, user_id: uuid.UUID) -> None:
    """Beperk het aantal threads per gebruiker door oudste niet-vastgezette te verwijderen."""
    stmt = (
        select(ChatThread)
        .where(ChatThread.user_id == user_id)
        .order_by(
            ChatThread.pinned.desc(),
            ChatThread.updated_at.desc(),
            ChatThread.created_at.desc(),
        )
    )
    all_threads = list(db.scalars(stmt).all())
    if len(all_threads) <= MAX_THREADS_PER_USER:
        return
    overflow = len(all_threads) - MAX_THREADS_PER_USER
    unpinned_oldest = [t for t in reversed(all_threads) if not t.pinned]
    for old_thread in unpinned_oldest[:overflow]:
        db.delete(old_thread)


@router.get("", response_model=list[ChatThreadOut])
def list_threads(
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> list[ChatThreadOut]:
    """Lijst alle eigen gespreksthreads van de ingelogde gebruiker (RLS-afgeschermd)."""
    stmt = (
        select(ChatThread)
        .options(selectinload(ChatThread.messages))
        .where(ChatThread.user_id == ctx.user.id)
        .order_by(
            ChatThread.pinned.desc(),
            ChatThread.updated_at.desc(),
            ChatThread.created_at.desc(),
        )
        .limit(MAX_THREADS_PER_USER)
    )
    threads = list(db.scalars(stmt).all())
    return [_thread_to_out(t) for t in threads]


@router.post("", response_model=ChatThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ChatThreadCreate,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatThreadOut:
    """Maak een nieuwe privé gespreksthread aan met optioneel een eerste bericht."""
    now = datetime.now(UTC)
    title = _normalize_title(body.title)
    thread = ChatThread(
        id=body.id or uuid.uuid4(),
        user_id=ctx.user.id,
        title=title,
        pinned=body.pinned,
        created_at=now,
        updated_at=now,
    )
    db.add(thread)

    created_messages: list[ChatMessage] = []
    if body.initial_message is not None:
        msg_payload = _sanitize_payload(body.initial_message.payload_json)
        msg = ChatMessage(
            id=body.initial_message.id or uuid.uuid4(),
            thread_id=thread.id,
            user_id=ctx.user.id,
            kind=body.initial_message.kind,
            question=body.initial_message.question.strip(),
            payload_json=msg_payload,
            created_at=now,
        )
        if not msg.question:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Vraag mag niet leeg zijn.",
            )
        db.add(msg)
        created_messages.append(msg)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dit gesprek of bericht bestaat al.",
        ) from exc

    _prune_excess_threads(db, ctx.user.id)
    # Snapshot DTO vóór commit: SET LOCAL RLS-context vervalt na commit.
    result = _thread_to_out(thread, messages=created_messages)
    db.commit()
    return result


@router.patch("/{thread_id}", response_model=ChatThreadOut)
def update_thread(
    thread_id: uuid.UUID,
    body: ChatThreadUpdate,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatThreadOut:
    """Hernoem of pin/unpin een eigen gespreksthread (404 bij onvoldoende rechten)."""
    stmt = (
        select(ChatThread)
        .options(selectinload(ChatThread.messages))
        .where(ChatThread.id == thread_id, ChatThread.user_id == ctx.user.id)
    )
    thread = db.scalars(stmt).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gesprek niet gevonden.",
        )

    if body.title is not None:
        thread.title = _normalize_title(body.title)
    if body.pinned is not None:
        thread.pinned = body.pinned

    db.flush()
    result = _thread_to_out(thread)
    db.commit()
    return result


@router.delete("/{thread_id}", response_model=ThreadDeleteResponse)
def delete_thread(
    thread_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ThreadDeleteResponse:
    """Verwijder een eigen gespreksthread inclusief alle bijbehorende berichten."""
    stmt = select(ChatThread).where(ChatThread.id == thread_id, ChatThread.user_id == ctx.user.id)
    thread = db.scalars(stmt).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gesprek niet gevonden.",
        )

    db.delete(thread)
    db.commit()
    return ThreadDeleteResponse(detail="Gesprek verwijderd.")


@router.post(
    "/{thread_id}/messages",
    response_model=ChatMessageOut,
    status_code=status.HTTP_201_CREATED,
)
def append_message(
    thread_id: uuid.UUID,
    body: ChatMessageIn,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatMessageOut:
    """Voeg een bericht toe aan een eigen gespreksthread."""
    stmt = select(ChatThread).where(ChatThread.id == thread_id, ChatThread.user_id == ctx.user.id)
    thread = db.scalars(stmt).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gesprek niet gevonden.",
        )

    question = body.question.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Vraag mag niet leeg zijn.",
        )

    now = datetime.now(UTC)
    msg = ChatMessage(
        id=body.id or uuid.uuid4(),
        thread_id=thread.id,
        user_id=ctx.user.id,
        kind=body.kind,
        question=question,
        payload_json=_sanitize_payload(body.payload_json),
        created_at=now,
    )
    thread.updated_at = now
    db.add(msg)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dit bericht bestaat al.",
        ) from exc

    result = _message_to_out(msg)
    db.commit()
    return result


@router.patch("/{thread_id}/messages/{message_id}", response_model=ChatMessageOut)
def update_message(
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    body: ChatMessageUpdate,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatMessageOut:
    """Werk de opgeslagen metadata/resultaat-payload van een eigen bericht bij."""
    stmt = select(ChatMessage).where(
        ChatMessage.id == message_id,
        ChatMessage.thread_id == thread_id,
        ChatMessage.user_id == ctx.user.id,
    )
    msg = db.scalars(stmt).first()
    if msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bericht niet gevonden.",
        )

    msg.payload_json = _sanitize_payload(body.payload_json)
    db.flush()
    result = _message_to_out(msg)
    db.commit()
    return result


_INLINE_CIT_RE = re.compile(r"\[(\d{1,2})\]")
_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _safe_uuid(value: object) -> uuid.UUID | None:
    if isinstance(value, str):
        try:
            return uuid.UUID(value)
        except ValueError:
            return None
    return None


def _remap_inline_citations(text: str, index_map: dict[int, int]) -> str:
    def _replace(match: re.Match[str]) -> str:
        old_idx = int(match.group(1))
        new_idx = index_map.get(old_idx)
        return f"[{new_idx}]" if new_idx is not None else ""

    cleaned = _INLINE_CIT_RE.sub(_replace, text)
    return re.sub(r" {2,}", " ", cleaned).strip()


@router.post("/{thread_id}/export-pdf")
def export_thread_pdf(
    thread_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> Response:
    """Exporteer een volledige chatthread als PDF met ontdubbelde, RLS-gecontroleerde bronnen."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "export_pdf", settings.rate_limit_requests_per_minute)

    stmt = (
        select(ChatThread)
        .options(selectinload(ChatThread.messages))
        .where(ChatThread.id == thread_id, ChatThread.user_id == ctx.user.id)
    )
    thread = db.scalars(stmt).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gesprek niet gevonden.",
        )

    thread_title = thread.title
    raw_turns: list[
        tuple[
            str,
            str,
            dict[int, uuid.UUID],
            list[tuple[uuid.UUID, str]],
            str | None,
            str | None,
            datetime,
            bool,
        ]
    ] = []
    ordered_unique_cids: list[uuid.UUID] = []
    seen_cids: set[uuid.UUID] = set()
    quote_by_cid: dict[uuid.UUID, str] = {}

    for msg in thread.messages:
        payload = msg.payload_json if isinstance(msg.payload_json, dict) else {}
        chat_resp = payload.get("chatResponse")
        search_resp = payload.get("searchResponse")

        if isinstance(chat_resp, dict) and isinstance(chat_resp.get("answer_markdown"), str):
            answer_md = str(chat_resp["answer_markdown"])
            old_to_cid: dict[int, uuid.UUID] = {}
            cits_raw = chat_resp.get("citations")
            if isinstance(cits_raw, list):
                for item in cits_raw:
                    if not isinstance(item, dict):
                        continue
                    cid = _safe_uuid(item.get("chunk_id"))
                    old_idx = item.get("citation_index")
                    if cid is None:
                        continue
                    if isinstance(old_idx, int):
                        old_to_cid[old_idx] = cid
                    if cid not in seen_cids:
                        seen_cids.add(cid)
                        ordered_unique_cids.append(cid)
                    raw_quote = item.get("quote")
                    if isinstance(raw_quote, str) and raw_quote.strip() and cid not in quote_by_cid:
                        quote_by_cid[cid] = raw_quote.strip()[:320]

            outdated_warn = (
                str(chat_resp["outdated_warning_nl"])
                if isinstance(chat_resp.get("outdated_warning_nl"), str)
                else None
            )
            rewritten = (
                str(chat_resp["rewritten_query"])
                if isinstance(chat_resp.get("rewritten_query"), str)
                else None
            )
            raw_turns.append(
                (
                    msg.question,
                    answer_md,
                    old_to_cid,
                    [],
                    outdated_warn,
                    rewritten,
                    msg.created_at,
                    False,
                )
            )
        elif isinstance(search_resp, dict) and isinstance(search_resp.get("results"), list):
            hit_refs: list[tuple[uuid.UUID, str]] = []
            for hit in search_resp["results"]:
                if not isinstance(hit, dict):
                    continue
                cid = _safe_uuid(hit.get("chunk_id"))
                if cid is None:
                    continue
                title_hint = str(hit.get("title") or "Bronfragment").strip()
                hit_refs.append((cid, title_hint))
                if cid not in seen_cids:
                    seen_cids.add(cid)
                    ordered_unique_cids.append(cid)
            raw_turns.append((msg.question, "", {}, hit_refs, None, None, msg.created_at, True))

    if not raw_turns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dit gesprek bevat nog geen voltooide antwoorden om te exporteren.",
        )

    # Her-verifieer ELKE geciteerde chunk via PostgreSQL RLS + SQL toegangsniveau.
    pair_by_id: dict[uuid.UUID, tuple[DocumentChunk, Document]] = {}
    if ordered_unique_cids:
        chunk_stmt = (
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.id.in_(ordered_unique_cids),
                DocumentChunk.access_level <= ctx.user.access_level,
                Document.access_level <= ctx.user.access_level,
            )
        )
        rows = db.execute(chunk_stmt).all()
        pair_by_id = {chunk.id: (chunk, doc) for chunk, doc in rows}

    verified_citations: list[VerifiedPdfCitation] = []
    cid_to_global_idx: dict[uuid.UUID, int] = {}
    for cid in ordered_unique_cids:
        pair = pair_by_id.get(cid)
        if pair is None:
            continue
        chunk, doc = pair
        global_idx = len(verified_citations) + 1
        cid_to_global_idx[cid] = global_idx
        quote_text = quote_by_cid.get(cid) or chunk.content.strip()[:220]
        verified_citations.append(
            VerifiedPdfCitation(
                citation_index=global_idx,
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

    pdf_turns: list[ThreadPdfTurn] = []
    for (
        question,
        answer_md,
        old_to_cid,
        hit_refs,
        outdated_warn,
        rewritten,
        created_at,
        is_retrieval,
    ) in raw_turns:
        if is_retrieval:
            bullets: list[str] = []
            for cid, _hint in hit_refs:
                gidx = cid_to_global_idx.get(cid)
                pair = pair_by_id.get(cid)
                if gidx is None or pair is None:
                    continue
                chunk, _doc = pair
                bullets.append(f"- {chunk.title} [{gidx}]")
            final_md = (
                "Gevonden toegestane bronpassages:\n" + "\n".join(bullets)
                if bullets
                else "Geen toegankelijke bronpassages beschikbaar voor uw rol."
            )
        else:
            idx_map = {
                old_idx: cid_to_global_idx[cid]
                for old_idx, cid in old_to_cid.items()
                if cid in cid_to_global_idx
            }
            final_md = _remap_inline_citations(answer_md, idx_map)
        pdf_turns.append(
            ThreadPdfTurn(
                question=question,
                answer_markdown=final_md,
                outdated_warning_nl=outdated_warn,
                rewritten_query=rewritten,
                created_at=created_at,
            )
        )

    now_utc = datetime.now(UTC)
    role_label = ROLE_LABEL_NL.get(UserRole(ctx.user.role), ctx.user.role)
    pdf_bytes = build_thread_memo_pdf(
        ThreadMemoInput(
            thread_title=thread_title,
            turns=pdf_turns,
            citations=verified_citations,
            user_display_name=ctx.user.display_name,
            user_role_label=role_label,
            user_access_level=ctx.user.access_level,
            security_profile=settings.security_profile.value,
            generated_at=now_utc,
        )
    )

    # Auditlog ná alle RLS-queries; geen vraag- of antwoordtekst gelogd.
    record_audit_event(
        db,
        user_id=ctx.user.id,
        username=ctx.user.username,
        role=ctx.user.role,
        action="export_thread_pdf",
        status="exported",
        cited_titles=[c.title for c in verified_citations],
    )

    safe_slug = _SLUG_CLEAN_RE.sub("-", thread_title.lower()).strip("-")[:40] or "dossier"
    filename = f"gesprek-{safe_slug}-{now_utc.strftime('%Y-%m-%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post("/{thread_id}/generate-title", response_model=ChatThreadOut)
def generate_thread_title_endpoint(
    thread_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> ChatThreadOut:
    """Genereer en bewaar een korte Nederlandse onderwerptitel (max 7 woorden) voor de thread."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "thread_title", settings.rate_limit_requests_per_minute)

    stmt = (
        select(ChatThread)
        .options(selectinload(ChatThread.messages))
        .where(ChatThread.id == thread_id, ChatThread.user_id == ctx.user.id)
    )
    thread = db.scalars(stmt).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gesprek niet gevonden.",
        )

    turns: list[tuple[str, str]] = []
    source_titles: list[str] = []
    seen_titles: set[str] = set()

    for msg in thread.messages[-4:]:
        payload = msg.payload_json if isinstance(msg.payload_json, dict) else {}
        summary = ""
        chat_resp = payload.get("chatResponse")
        search_resp = payload.get("searchResponse")
        if isinstance(chat_resp, dict):
            raw_ans = chat_resp.get("answer_markdown")
            if isinstance(raw_ans, str):
                summary = raw_ans[:220]
            cits = chat_resp.get("citations")
            if isinstance(cits, list):
                for c in cits:
                    if isinstance(c, dict) and isinstance(c.get("title"), str):
                        t = c["title"].strip()
                        if t and t not in seen_titles:
                            seen_titles.add(t)
                            source_titles.append(t)
        elif isinstance(search_resp, dict):
            results = search_resp.get("results")
            if isinstance(results, list):
                hit_titles: list[str] = []
                for h in results[:3]:
                    if isinstance(h, dict) and isinstance(h.get("title"), str):
                        t = h["title"].strip()
                        if t:
                            hit_titles.append(t)
                            if t not in seen_titles:
                                seen_titles.add(t)
                                source_titles.append(t)
                summary = ", ".join(hit_titles)
        turns.append((msg.question, summary))

    new_title = generate_thread_title(
        turns,
        provider=get_chat_provider(settings),
        source_titles=source_titles,
    )
    thread.title = new_title
    db.flush()
    # Snapshot DTO vóór commit: SET LOCAL RLS-context vervalt na commit.
    result = _thread_to_out(thread)
    db.commit()
    return result
