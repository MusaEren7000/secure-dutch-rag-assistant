"""Documenten-API met dubbele toegangsbeveiliging (WHERE + RLS) en veilige uploads."""

from __future__ import annotations

import difflib
import logging
import re
import uuid
from datetime import date
from pathlib import PurePosixPath
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.audit.service import record_audit_event
from app.auth.dependencies import (
    AuthenticatedContext,
    get_rls_db,
    require_authenticated_user,
    require_csrf,
    require_min_role,
)
from app.config import UserRole, get_settings
from app.db.models import Document, DocumentCategory, DocumentChunk
from app.db.session import create_admin_engine
from app.ingestion.exceptions import IngestionError
from app.ingestion.service import ingest_document_bytes
from app.ingestion.storage import (
    delete_stored_document_file,
    load_document_pdf_bytes,
    render_pdf_page_png,
    safe_pdf_header_filename,
)
from app.ingestion.validation import read_upload_limited
from app.providers.errors import ProviderError
from app.providers.factory import get_embedding_provider
from app.retrieval.hybrid import is_outdated_status_note
from app.retrieval.indexing import sync_embedding_index
from app.security.limits import enforce_user_rate_limit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])


class DocumentSummary(BaseModel):
    """Samenvatting van een voor de gebruiker zichtbaar document."""

    id: uuid.UUID
    title: str
    filename: str
    file_type: str
    category: str
    document_date: date
    access_level: int
    is_demo: bool
    status_note: str | None
    chunk_count: int


class ChunkSummary(BaseModel):
    """Overzicht van één geïndexeerd tekstfragment zonder de volledige inhoud te dumpen."""

    id: uuid.UUID
    chunk_index: int
    page_number: int | None
    section_title: str | None
    document_date: date
    access_level: int
    token_estimate: int
    preview: str


class DocumentDetail(DocumentSummary):
    """Documentmetadata inclusief geordende lijst met chunk-metadata."""

    chunks: list[ChunkSummary]


class DocumentUploadResponse(DocumentSummary):
    """Antwoord na succesvolle upload en verwerking van een document."""

    detail: str
    embeddings_indexed: bool = False


class DocumentDeleteResponse(BaseModel):
    """Bevestiging na definitief verwijderen van een document (inclusief chunks/vectoren)."""

    deleted: bool
    document_id: uuid.UUID
    title: str
    detail: str


class DocumentUpdateRequest(BaseModel):
    """Partner-update om een document te verplaatsen of als verouderd/actueel te markeren."""

    category: str | None = Field(default=None, max_length=64)
    is_outdated: bool | None = None


class CategoryItem(BaseModel):
    """Documentcategorie inclusief het aantal zichtbare documenten voor de huidige rol."""

    slug: str
    label: str
    is_default: bool
    document_count: int
    can_delete: bool = False


class CategoryCreateRequest(BaseModel):
    """Verzoek om een eigen documentcategorie aan te maken."""

    label: str = Field(min_length=2, max_length=48)


class CategoryDeleteResponse(BaseModel):
    """Bevestiging na verwijderen van een categorie (met verplaatste documenten)."""

    deleted: bool
    slug: str
    moved_documents: int = 0


class DiffLineItem(BaseModel):
    """Eén regel in een side-by-side documentvergelijking."""

    kind: Literal["equal", "removed", "added"]
    left_text: str | None = None
    right_text: str | None = None


class DocumentCompareResponse(BaseModel):
    """Deterministische versievergelijking tussen twee RLS-toegestane documenten."""

    left: DocumentSummary
    right: DocumentSummary
    added_count: int
    removed_count: int
    unchanged_count: int
    rows: list[DiffLineItem]


_DEFAULT_CATEGORY_ORDER: dict[str, int] = {
    "hr": 0,
    "btw": 1,
    "klantdossier": 2,
    "salarissen": 3,
    "contracten": 4,
    "notulen": 5,
    "algemeen": 6,
}
_CATEGORY_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _normalize_category_slug(label: str) -> str:
    return _CATEGORY_SLUG_RE.sub("-", label.strip().lower()).strip("-")[:64]


@router.get("/categories", response_model=list[CategoryItem])
def list_categories(
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> list[CategoryItem]:
    """Toon alle standaard- en eigen categorieën met zichtbaar documentaantal voor de rol."""
    stored_rows = list(db.execute(select(DocumentCategory)).scalars().all())
    count_rows = db.execute(
        select(Document.category, func.count(Document.id))
        .where(Document.access_level <= ctx.user.access_level)
        .group_by(Document.category)
    ).all()
    counts = {str(cat).strip().lower(): int(cnt) for cat, cnt in count_rows if cat}
    is_partner = ctx.user.role == UserRole.PARTNER

    items_by_slug: dict[str, CategoryItem] = {}
    for row in stored_rows:
        visible_count = counts.get(row.slug, 0)
        can_delete = (
            row.slug != "algemeen"
            if is_partner
            else (
                not row.is_default
                and row.created_by_user_id == ctx.user.id
                and visible_count == 0
            )
        )
        items_by_slug[row.slug] = CategoryItem(
            slug=row.slug,
            label=row.label,
            is_default=row.is_default,
            document_count=visible_count,
            can_delete=can_delete,
        )

    # Neem eventuele categorieën uit zichtbare documenten ook op als ze nog niet in de tabel staan.
    for slug, cnt in counts.items():
        if slug not in items_by_slug:
            items_by_slug[slug] = CategoryItem(
                slug=slug,
                label=slug.replace("-", " ").title(),
                is_default=slug in _DEFAULT_CATEGORY_ORDER,
                document_count=cnt,
                can_delete=False,
            )

    def _sort_key(item: CategoryItem) -> tuple[int, int, str]:
        if item.is_default and item.slug in _DEFAULT_CATEGORY_ORDER:
            return (0, _DEFAULT_CATEGORY_ORDER[item.slug], item.label.lower())
        if item.is_default:
            return (1, 0, item.label.lower())
        return (2, 0, item.label.lower())

    return sorted(items_by_slug.values(), key=_sort_key)


@router.post(
    "/categories",
    response_model=CategoryItem,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreateRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> CategoryItem:
    """Maak een nieuwe eigen documentcategorie aan (beschikbaar in Documenten & Chat)."""
    clean_label = re.sub(r"\s+", " ", payload.label).strip()
    slug = _normalize_category_slug(clean_label)
    if not slug or slug == "alle" or len(clean_label) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ongeldige categorienaam. Gebruik minimaal 2 letters of cijfers.",
        )

    existing = db.execute(
        select(DocumentCategory).where(DocumentCategory.slug == slug)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deze categorie bestaat al.",
        )

    category = DocumentCategory(
        slug=slug,
        label=clean_label[:64],
        is_default=False,
        created_by_user_id=ctx.user.id,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return CategoryItem(
        slug=category.slug,
        label=category.label,
        is_default=False,
        document_count=0,
        can_delete=True,
    )


@router.delete("/categories/{slug}", response_model=CategoryDeleteResponse)
def delete_category(
    slug: str,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> CategoryDeleteResponse:
    """Verwijder een categorie.

    Partners mogen elke categorie (behalve 'algemeen') verwijderen; documenten
    worden dan veilig verplaatst naar 'Algemeen'. Lagere rollen mogen alleen hun
    eigen lege categorieën verwijderen.
    """
    clean_slug = slug.strip().lower()
    if clean_slug == "algemeen":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="De basiscategorie 'Algemeen' kan niet worden verwijderd.",
        )

    category = db.execute(
        select(DocumentCategory).where(DocumentCategory.slug == clean_slug)
    ).scalar_one_or_none()
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categorie niet gevonden.",
        )

    # Tel over alle toegangsniveaus heen zodat lagere rollen geen categorie
    # met verborgen partner-/accountantdocumenten kunnen verwijderen.
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as admin_db:
            total_docs = int(
                admin_db.execute(
                    select(func.count(Document.id)).where(Document.category == clean_slug)
                ).scalar_one()
            )
    finally:
        admin_engine.dispose()

    is_partner = ctx.user.role == UserRole.PARTNER
    if not is_partner:
        if category.is_default or category.created_by_user_id != ctx.user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Alleen een partner kan deze categorie verwijderen.",
            )
        if total_docs > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Deze categorie bevat nog documenten en kan alleen door "
                    "een partner worden verwijderd."
                ),
            )

    if total_docs > 0:
        db.execute(
            pg_insert(DocumentCategory)
            .values(slug="algemeen", label="Algemeen", is_default=True)
            .on_conflict_do_nothing(index_elements=["slug"])
        )
        db.execute(
            update(Document)
            .where(Document.category == clean_slug)
            .values(category="algemeen")
        )

    cat_label = category.label
    db.delete(category)
    db.commit()

    record_audit_event(
        db,
        user_id=ctx.user.id,
        username=ctx.user.username,
        role=ctx.user.role,
        action="delete_category",
        status="ok",
        cited_titles=[cat_label],
    )
    return CategoryDeleteResponse(
        deleted=True,
        slug=clean_slug,
        moved_documents=total_docs,
    )


@router.get("", response_model=list[DocumentSummary])
def list_visible_documents(
    category: str | None = Query(default=None, max_length=64),
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> list[DocumentSummary]:
    """Toon uitsluitend documenten waartoe de ingelogde gebruiker toegang heeft.

    Toegang wordt dubbel afgedwongen: expliciet in de SQL WHERE-clausule én door
    PostgreSQL Row-Level Security (via get_rls_db).
    """
    chunk_count_col = func.count(DocumentChunk.id).label("chunk_count")
    stmt = (
        select(Document, chunk_count_col)
        .outerjoin(
            DocumentChunk,
            (DocumentChunk.document_id == Document.id)
            & (DocumentChunk.access_level <= ctx.user.access_level),
        )
        .where(Document.access_level <= ctx.user.access_level)
        .group_by(Document.id)
        .order_by(Document.document_date.desc(), Document.title.asc())
    )
    if category:
        stmt = stmt.where(Document.category == category.strip().lower())

    rows = db.execute(stmt).all()
    return [
        DocumentSummary(
            id=doc.id,
            title=doc.title,
            filename=doc.filename,
            file_type=doc.file_type,
            category=doc.category,
            document_date=doc.document_date,
            access_level=doc.access_level,
            is_demo=doc.is_demo,
            status_note=doc.status_note,
            chunk_count=int(chunk_count),
        )
        for doc, chunk_count in rows
    ]


def _doc_lines_for_diff(db: Session, doc_id: uuid.UUID, max_level: int) -> tuple[list[str], int]:
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == doc_id,
                DocumentChunk.access_level <= max_level,
            )
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
    )
    lines: list[str] = []
    for chunk in chunks:
        for raw_line in chunk.content.splitlines():
            clean = " ".join(raw_line.split())
            if clean:
                lines.append(clean)
    return lines, len(chunks)


@router.get("/compare", response_model=DocumentCompareResponse)
def compare_documents(
    left_id: uuid.UUID = Query(...),
    right_id: uuid.UUID = Query(...),
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> DocumentCompareResponse:
    """Vergelijk twee toegestane documenten regel voor regel onder strikte PostgreSQL RLS."""
    left_doc = db.scalars(
        select(Document).where(
            Document.id == left_id,
            Document.access_level <= ctx.user.access_level,
        )
    ).first()
    right_doc = db.scalars(
        select(Document).where(
            Document.id == right_id,
            Document.access_level <= ctx.user.access_level,
        )
    ).first()
    if left_doc is None or right_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Eén of beide documenten is niet gevonden of niet toegankelijk voor uw rol.",
        )

    left_lines, left_count = _doc_lines_for_diff(db, left_doc.id, ctx.user.access_level)
    right_lines, right_count = _doc_lines_for_diff(db, right_doc.id, ctx.user.access_level)

    matcher = difflib.SequenceMatcher(None, left_lines, right_lines)
    rows: list[DiffLineItem] = []
    added = 0
    removed = 0
    unchanged = 0
    max_rows = 400

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                unchanged += 1
                if len(rows) < max_rows:
                    rows.append(
                        DiffLineItem(
                            kind="equal",
                            left_text=left_lines[i1 + offset],
                            right_text=right_lines[j1 + offset],
                        )
                    )
        elif tag == "delete":
            for line in left_lines[i1:i2]:
                removed += 1
                if len(rows) < max_rows:
                    rows.append(DiffLineItem(kind="removed", left_text=line))
        elif tag == "insert":
            for line in right_lines[j1:j2]:
                added += 1
                if len(rows) < max_rows:
                    rows.append(DiffLineItem(kind="added", right_text=line))
        elif tag == "replace":
            l_slice = left_lines[i1:i2]
            r_slice = right_lines[j1:j2]
            removed += len(l_slice)
            added += len(r_slice)
            pair_max = max(len(l_slice), len(r_slice))
            for k in range(pair_max):
                if len(rows) >= max_rows:
                    break
                l_txt = l_slice[k] if k < len(l_slice) else None
                r_txt = r_slice[k] if k < len(r_slice) else None
                if l_txt is not None and r_txt is not None:
                    rows.append(DiffLineItem(kind="removed", left_text=l_txt, right_text=r_txt))
                elif l_txt is not None:
                    rows.append(DiffLineItem(kind="removed", left_text=l_txt))
                elif r_txt is not None:
                    rows.append(DiffLineItem(kind="added", right_text=r_txt))

    return DocumentCompareResponse(
        left=DocumentSummary(
            id=left_doc.id,
            title=left_doc.title,
            filename=left_doc.filename,
            file_type=left_doc.file_type,
            category=left_doc.category,
            document_date=left_doc.document_date,
            access_level=left_doc.access_level,
            is_demo=left_doc.is_demo,
            status_note=left_doc.status_note,
            chunk_count=left_count,
        ),
        right=DocumentSummary(
            id=right_doc.id,
            title=right_doc.title,
            filename=right_doc.filename,
            file_type=right_doc.file_type,
            category=right_doc.category,
            document_date=right_doc.document_date,
            access_level=right_doc.access_level,
            is_demo=right_doc.is_demo,
            status_note=right_doc.status_note,
            chunk_count=right_count,
        ),
        added_count=added,
        removed_count=removed,
        unchanged_count=unchanged,
        rows=rows,
    )


@router.get("/{document_id}/file")
def get_document_pdf_file(
    document_id: uuid.UUID,
    download: bool = Query(default=False),
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> Response:
    """Geef de originele PDF terug als de gebruiker voldoende rechten heeft (anders 404)."""
    doc = db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.access_level <= ctx.user.access_level,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document niet gevonden.",
        )
    if doc.file_type != "pdf":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Origineel PDF-bestand is niet beschikbaar.",
        )
    pdf_bytes = load_document_pdf_bytes(doc)
    if pdf_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Origineel PDF-bestand is niet beschikbaar.",
        )

    disposition = "attachment" if download else "inline"
    safe_name = safe_pdf_header_filename(doc.filename)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{document_id}/pages/{page_number}.png")
def get_document_pdf_page_png(
    document_id: uuid.UUID,
    page_number: int,
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> Response:
    """Render één PDF-pagina veilig naar PNG zodat de strikte CSP intact blijft."""
    if page_number < 1 or page_number > 500:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pagina niet gevonden.",
        )
    settings = get_settings()
    enforce_user_rate_limit(
        ctx.user.id,
        "pdf_page",
        max(60, settings.rate_limit_requests_per_minute * 3),
    )
    doc = db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.access_level <= ctx.user.access_level,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document niet gevonden.",
        )
    if doc.file_type != "pdf":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Origineel PDF-bestand is niet beschikbaar.",
        )
    pdf_bytes = load_document_pdf_bytes(doc)
    if pdf_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Origineel PDF-bestand is niet beschikbaar.",
        )

    try:
        png_bytes, page_count = render_pdf_page_png(
            doc.content_sha256,
            pdf_bytes,
            page_number,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pagina niet gevonden.",
        ) from exc

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, max-age=300",
            "X-PDF-Page-Count": str(page_count),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document_detail(
    document_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> DocumentDetail:
    """Haal metadata en chunk-overzicht op voor één toegankelijk document.

    Retourneert bewust 404 (en niet 403) bij ontbrekende rechten, zodat het
    bestaan van vertrouwelijke partnerdocumenten niet wordt gelekt.
    """
    doc = db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.access_level <= ctx.user.access_level,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document niet gevonden.",
        )

    chunks = db.execute(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.access_level <= ctx.user.access_level,
        )
        .order_by(DocumentChunk.chunk_index.asc())
    ).scalars().all()

    return DocumentDetail(
        id=doc.id,
        title=doc.title,
        filename=doc.filename,
        file_type=doc.file_type,
        category=doc.category,
        document_date=doc.document_date,
        access_level=doc.access_level,
        is_demo=doc.is_demo,
        status_note=doc.status_note,
        chunk_count=len(chunks),
        chunks=[
            ChunkSummary(
                id=chunk.id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                document_date=chunk.document_date,
                access_level=chunk.access_level,
                token_estimate=chunk.token_estimate,
                preview=chunk.content[:160],
            )
            for chunk in chunks
        ],
    )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(default="", max_length=255),
    category: str = Form(default="algemeen", max_length=64),
    document_date: date = Form(...),
    access_level: int = Form(..., ge=1, le=3),
    status_note: str = Form(default="", max_length=255),
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> DocumentUploadResponse:
    """Upload, valideer, parse, chunk en sla een nieuw document veilig op."""
    if access_level > ctx.user.access_level:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="U mag geen document uploaden met een hoger toegangsniveau dan uw eigen rol.",
        )

    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "upload", settings.rate_limit_requests_per_minute)
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    try:
        data = await read_upload_limited(file, max_bytes=max_bytes)
        raw_filename = file.filename or ""
        effective_title = title.strip() or PurePosixPath(raw_filename.replace("\\", "/")).stem
        document, chunk_count = ingest_document_bytes(
            db,
            data=data,
            raw_filename=raw_filename,
            title=effective_title,
            category=category,
            document_date=document_date,
            access_level=access_level,
            max_bytes=max_bytes,
            is_demo=False,
            status_note=status_note or None,
            uploaded_by_user_id=ctx.user.id,
        )
    except IngestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    finally:
        await file.close()

    embeddings_indexed = False
    provider = get_embedding_provider(settings)
    if provider.is_configured():
        try:
            sync_embedding_index(
                provider,
                document_id=document.id,
                rate_limit_wait_seconds=0.0,
            )
            embeddings_indexed = True
        except ProviderError as exc:
            logger.warning(
                "Upload opgeslagen zonder embeddings (provider=%s, status=%d): %s",
                provider.provider_name.value,
                exc.status_code,
                exc.detail,
            )

    return DocumentUploadResponse(
        id=document.id,
        title=document.title,
        filename=document.filename,
        file_type=document.file_type,
        category=document.category,
        document_date=document.document_date,
        access_level=document.access_level,
        is_demo=document.is_demo,
        status_note=document.status_note,
        chunk_count=chunk_count,
        embeddings_indexed=embeddings_indexed,
        detail=f"Document succesvol verwerkt in {chunk_count} tekstfragmenten.",
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: uuid.UUID,
    _csrf_ctx: AuthenticatedContext = Depends(require_csrf),
    partner_ctx: AuthenticatedContext = Depends(require_min_role(UserRole.PARTNER)),
    db: Session = Depends(get_rls_db),
) -> DocumentDeleteResponse:
    """Verwijder een document permanent inclusief alle chunks en vectoren (alleen partners)."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document niet gevonden.",
        )

    doc_title = doc.title
    db.delete(doc)
    db.commit()
    delete_stored_document_file(document_id)

    record_audit_event(
        db,
        user_id=partner_ctx.user.id,
        username=partner_ctx.user.username,
        role=partner_ctx.user.role,
        action="delete",
        status="ok",
        cited_titles=[doc_title],
    )
    logger.info("Document verwijderd door %s: id=%s", partner_ctx.user.username, document_id)
    return DocumentDeleteResponse(
        deleted=True,
        document_id=document_id,
        title=doc_title,
        detail=(
            f"Document '{doc_title}' en alle bijbehorende passages en vectoren zijn verwijderd."
        ),
    )


@router.patch("/{document_id}", response_model=DocumentSummary)
def update_document_metadata(
    document_id: uuid.UUID,
    payload: DocumentUpdateRequest,
    _csrf_ctx: AuthenticatedContext = Depends(require_csrf),
    partner_ctx: AuthenticatedContext = Depends(require_min_role(UserRole.PARTNER)),
    db: Session = Depends(get_rls_db),
) -> DocumentSummary:
    """Werk categorie of status (actueel/verouderd) van een document bij (alleen partners)."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document niet gevonden.",
        )

    if payload.category is not None:
        clean_label = re.sub(r"\s+", " ", payload.category).strip()
        slug = _normalize_category_slug(clean_label)
        if not slug or slug == "alle":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ongeldige categorie.",
            )
        db.execute(
            pg_insert(DocumentCategory)
            .values(
                slug=slug,
                label=clean_label[:64],
                is_default=slug in _DEFAULT_CATEGORY_ORDER,
            )
            .on_conflict_do_nothing(index_elements=["slug"])
        )
        doc.category = slug

    if payload.is_outdated is True:
        if not is_outdated_status_note(doc.status_note):
            doc.status_note = "Verouderd (gemarkeerd door partner)"
    elif payload.is_outdated is False:
        doc.status_note = None

    chunk_count = int(
        db.execute(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc.id)
        ).scalar_one()
    )
    summary = DocumentSummary(
        id=doc.id,
        title=doc.title,
        filename=doc.filename,
        file_type=doc.file_type,
        category=doc.category,
        document_date=doc.document_date,
        access_level=doc.access_level,
        is_demo=doc.is_demo,
        status_note=doc.status_note,
        chunk_count=chunk_count,
    )
    db.commit()

    record_audit_event(
        db,
        user_id=partner_ctx.user.id,
        username=partner_ctx.user.username,
        role=partner_ctx.user.role,
        action="update_document",
        status="ok",
        cited_titles=[summary.title],
    )
    return summary
