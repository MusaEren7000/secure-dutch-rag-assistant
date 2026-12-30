"""Endpoint om één toegestane bronpassage op te halen voor klikbare bronverwijzingen."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_rls_db, require_authenticated_user
from app.db.models import Document, DocumentChunk
from app.ingestion.storage import get_pdf_page_count, load_document_pdf_bytes

router = APIRouter(prefix="/api/chunks", tags=["chunks"])


class ChunkDetailResponse(BaseModel):
    """Volledige inhoud en metadata van één toegankelijke bronpassage."""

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
    is_demo: bool
    content: str
    has_pdf_preview: bool = False
    pdf_page_count: int | None = None


@router.get("/{chunk_id}", response_model=ChunkDetailResponse)
def get_chunk_detail(
    chunk_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> ChunkDetailResponse:
    """Geef één bronpassage terug als de gebruiker voldoende rechten heeft (anders 404)."""
    row = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.id == chunk_id,
            DocumentChunk.access_level <= ctx.user.access_level,
            Document.access_level <= ctx.user.access_level,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bronpassage niet gevonden.",
        )

    chunk, doc = row
    has_pdf_preview = False
    pdf_page_count: int | None = None
    if doc.file_type == "pdf":
        pdf_bytes = load_document_pdf_bytes(doc)
        if pdf_bytes is not None:
            try:
                count = get_pdf_page_count(doc.content_sha256, pdf_bytes)
                if count > 0:
                    has_pdf_preview = True
                    pdf_page_count = count
            except Exception:
                has_pdf_preview = False
                pdf_page_count = None

    return ChunkDetailResponse(
        chunk_id=chunk.id,
        document_id=doc.id,
        title=chunk.title,
        filename=doc.filename,
        file_type=doc.file_type,
        category=doc.category,
        page_number=chunk.page_number,
        section_title=chunk.section_title,
        document_date=chunk.document_date,
        access_level=chunk.access_level,
        status_note=doc.status_note,
        is_demo=doc.is_demo,
        content=chunk.content,
        has_pdf_preview=has_pdf_preview,
        pdf_page_count=pdf_page_count,
    )
