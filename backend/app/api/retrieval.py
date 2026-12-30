"""Endpoints voor vectorindex-status, herindexering en hybride bronzoekopdrachten."""

from __future__ import annotations

import time
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    AuthenticatedContext,
    get_rls_db,
    require_authenticated_user,
    require_csrf,
    require_min_role,
)
from app.config import UserRole, get_settings
from app.providers.errors import ProviderError
from app.providers.factory import get_embedding_provider
from app.retrieval.hybrid import SearchMode, hybrid_search
from app.retrieval.indexing import get_index_status, sync_embedding_index
from app.security.limits import enforce_user_rate_limit

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


class IndexStatusResponse(BaseModel):
    """Actuele indexstatus voor het ingestelde embedding-model."""

    embedding_model_id: str
    provider: str
    model_name: str
    dimensions: int
    provider_configured: bool
    total_chunks: int
    indexed_chunks: int
    missing_chunks: int
    is_ready: bool
    hnsw_index_name: str


class ReindexResponse(BaseModel):
    """Resultaat van een herindexatie-actie."""

    embedding_model_id: str
    newly_indexed_chunks: int
    detail: str


class SearchRequest(BaseModel):
    """Zoekverzoek voor de hybride, vector- of full-text-zoekmachine."""

    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=6, ge=1, le=20)
    mode: SearchMode = "hybrid"
    category: str | None = Field(default=None, max_length=64)
    document_id: uuid.UUID | None = None
    exclude_outdated: bool = False


class SearchHit(BaseModel):
    """Eén gevonden fragment met herkomst en rangordescores."""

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
    content: str
    rrf_score: float
    vector_rank: int | None
    cosine_similarity: float | None
    fts_rank: int | None
    fts_score: float | None


class SearchResponse(BaseModel):
    """Zoekresultaten inclusief gebruikte modus, model en latentie."""

    query: str
    mode: SearchMode
    embedding_model_id: str
    latency_ms: float
    results: list[SearchHit]


@router.get("/status", response_model=IndexStatusResponse)
def retrieval_status(
    _ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_rls_db),
) -> IndexStatusResponse:
    """Toon de status van de aparte vectorindex voor het actieve embedding-model."""
    provider = get_embedding_provider()
    status_info = get_index_status(db, provider)
    return IndexStatusResponse(**status_info.__dict__)


@router.post("/reindex", response_model=ReindexResponse)
def trigger_reindex(
    _csrf_ctx: AuthenticatedContext = Depends(require_csrf),
    _partner_ctx: AuthenticatedContext = Depends(require_min_role(UserRole.PARTNER)),
) -> ReindexResponse:
    """Herindexeer ontbrekende documentfragmenten (alleen voor partners)."""
    provider = get_embedding_provider()
    try:
        count = sync_embedding_index(provider)
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return ReindexResponse(
        embedding_model_id=provider.embedding_model_id,
        newly_indexed_chunks=count,
        detail=f"{count} fragmenten nieuw geïndexeerd voor {provider.embedding_model_id}.",
    )


@router.post("/search", response_model=SearchResponse)
def search_documents(
    payload: SearchRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> SearchResponse:
    """Voer een toegangsgefilterde zoekopdracht uit (hybrid, vector of fts)."""
    settings = get_settings()
    enforce_user_rate_limit(ctx.user.id, "search", settings.rate_limit_requests_per_minute)
    provider = get_embedding_provider(settings)
    started = time.perf_counter()
    try:
        hits = hybrid_search(
            db,
            query=payload.query,
            user_access_level=ctx.user.access_level,
            provider=provider,
            top_k=payload.top_k,
            mode=payload.mode,
            category=payload.category,
            document_id=payload.document_id,
            exclude_outdated=payload.exclude_outdated,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    return SearchResponse(
        query=payload.query,
        mode=payload.mode,
        embedding_model_id=provider.embedding_model_id,
        latency_ms=elapsed_ms,
        results=[SearchHit(**hit.__dict__) for hit in hits],
    )
