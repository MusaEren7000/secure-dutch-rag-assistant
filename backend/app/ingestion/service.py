"""Service die gevalideerde documenten parst, chunkt en opslaat in PostgreSQL."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.ingestion.chunker import chunk_segments
from app.ingestion.exceptions import IngestionError
from app.ingestion.parsers import parse_document_bytes
from app.ingestion.storage import save_uploaded_pdf
from app.ingestion.validation import sanitize_filename, validate_file_bytes

logger = logging.getLogger(__name__)


def ingest_document_bytes(
    db: Session,
    *,
    data: bytes,
    raw_filename: str,
    title: str,
    category: str,
    document_date: date,
    access_level: int,
    max_bytes: int,
    is_demo: bool = False,
    status_note: str | None = None,
    slug: str | None = None,
    uploaded_by_user_id: uuid.UUID | None = None,
) -> tuple[Document, int]:
    """Valideer, parse, chunk en bewaar een document + alle chunks atomisch."""
    safe_filename, file_type = sanitize_filename(raw_filename)
    validate_file_bytes(data, file_type, max_bytes=max_bytes)

    segments = parse_document_bytes(data, file_type)
    content_sha256 = hashlib.sha256(data).hexdigest()

    if not is_demo:
        existing = (
            db.execute(select(Document).where(Document.content_sha256 == content_sha256))
            .scalars()
            .first()
        )
        if existing is not None:
            raise IngestionError(
                f"Dit bestand staat al in het systeem onder '{existing.title}'.",
                status_code=409,
            )

    clean_title = title.strip()[:255] or safe_filename
    clean_category = category.strip().lower()[:64] or "algemeen"
    clean_status = status_note.strip()[:255] if status_note else None

    chunk_drafts = chunk_segments(
        segments,
        title=clean_title,
        document_date=document_date,
        access_level=access_level,
    )

    document = Document(
        slug=slug,
        title=clean_title,
        filename=safe_filename,
        file_type=file_type,
        category=clean_category,
        document_date=document_date,
        access_level=access_level,
        is_demo=is_demo,
        status_note=clean_status,
        content_sha256=content_sha256,
        uploaded_by_user_id=uploaded_by_user_id,
    )
    db.add(document)
    db.flush()

    for draft in chunk_drafts:
        db.add(
            DocumentChunk(
                document_id=document.id,
                chunk_index=draft.chunk_index,
                title=draft.title,
                page_number=draft.page_number,
                section_title=draft.section_title,
                document_date=draft.document_date,
                access_level=draft.access_level,
                content=draft.content,
                token_estimate=draft.token_estimate,
            )
        )

    db.commit()

    if file_type == "pdf" and not is_demo:
        save_uploaded_pdf(document.id, data)

    # Log uitsluitend niet-gevoelige metadata, nooit de documentinhoud.
    logger.info(
        "Document verwerkt: doc_id=%s type=%s category=%s access_level=%d chunks=%d",
        document.id,
        file_type,
        clean_category,
        access_level,
        len(chunk_drafts),
    )
    return document, len(chunk_drafts)
