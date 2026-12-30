"""Hybride zoekmachine: pgvector cosine + PostgreSQL FTS (dutch/simple) via RRF.

Alle toegangsrechten worden VÓÓR retrieval afgedwongen in zowel de SQL WHERE-clausule
als via PostgreSQL Row-Level Security (app.user_max_level).
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.db.session import set_rls_access_level
from app.providers.base import ModelProvider
from app.providers.errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.providers.vectors import format_pgvector_literal
from app.retrieval.indexing import get_index_status, sync_embedding_index
from app.retrieval.rerank import rerank_candidates

logger = logging.getLogger(__name__)

SearchMode = Literal["hybrid", "vector", "fts"]

OUTDATED_STATUS_PATTERN = r"(verouderd|vervangen|ingetrokken|historisch|niet meer geldig)"
_OUTDATED_STATUS_RE = re.compile(OUTDATED_STATUS_PATTERN, re.IGNORECASE)


def is_outdated_status_note(status_note: str | None) -> bool:
    """Geeft True terug als een statusnotitie op een verouderd/vervangen document wijst."""
    if not status_note:
        return False
    return bool(_OUTDATED_STATUS_RE.search(status_note))

_TOKEN_RE = re.compile(r"[A-Za-z0-9À-ÿ]+(?:[-.,][A-Za-z0-9À-ÿ]+)*")

_DUTCH_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "het",
        "een",
        "van",
        "en",
        "in",
        "op",
        "te",
        "is",
        "wat",
        "hoe",
        "wie",
        "waar",
        "wanneer",
        "welke",
        "voor",
        "met",
        "aan",
        "bij",
        "om",
        "tot",
        "uit",
        "over",
        "onder",
        "naar",
        "als",
        "dan",
        "ook",
        "niet",
        "geen",
        "wel",
        "zijn",
        "was",
        "worden",
        "wordt",
        "kan",
        "mag",
        "moet",
        "dat",
        "die",
        "dit",
        "deze",
        "er",
        "zo",
        "per",
        "mijn",
        "ons",
        "onze",
        "hun",
        "ik",
        "wij",
        "we",
        "je",
        "u",
        "ze",
    }
)


@dataclass(frozen=True)
class RetrievedChunk:
    """Eén gevonden tekstfragment inclusief volledige bronmetadata en zoekscores."""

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


def build_fts_or_query(raw_query: str, *, strip_dutch_stopwords: bool = False) -> str:
    """Zet een Nederlandse vraag om naar een veilige OR-query voor websearch_to_tsquery."""
    tokens: list[str] = []
    seen: set[str] = set()
    for match in _TOKEN_RE.findall(raw_query):
        tok = match.strip(".,-").lower()
        if len(tok) < 2:
            continue
        if strip_dutch_stopwords and tok in _DUTCH_STOPWORDS:
            continue
        if tok in seen:
            continue
        seen.add(tok)
        tokens.append(tok)
        if len(tokens) >= 16:
            break
    return " OR ".join(tokens)


def _run_vector_search(
    db: Session,
    *,
    query: str,
    user_access_level: int,
    provider: ModelProvider,
    candidate_limit: int,
    auto_index_if_configured: bool,
    category: str | None = None,
    document_id: uuid.UUID | None = None,
    exclude_outdated: bool = False,
) -> list[tuple[uuid.UUID, float]]:
    if not provider.is_configured():
        raise ProviderConfigError(
            "Vectorzoeken vereist een geconfigureerde AI-provider. Stel GEMINI_API_KEY in "
            "(.env) of kies EMBEDDING_PROVIDER=ollama, of gebruik tijdelijk modus 'fts'."
        )

    status = get_index_status(db, provider)
    if status.missing_chunks > 0 and auto_index_if_configured:
        sync_embedding_index(provider, rate_limit_wait_seconds=0.0)

    # Gebruik pgvector iterative_scan zodat gefilterde HNSW-scans voor lagere
    # rollen (bijv. stagiair) nooit te weinig resultaten teruggeven.
    db.execute(text("SET LOCAL hnsw.iterative_scan = 'relaxed_order'"))

    query_embedding = provider.embed_query(query)
    vec_literal = format_pgvector_literal(query_embedding.vector)
    clean_cat = (
        category.strip().lower()
        if category and category.strip() and category.strip().lower() != "alle"
        else None
    )

    sql_stmt = text(
        "SELECT c.id, "
        "(1 - (ce.embedding <=> CAST(:query_vec AS vector))) AS score "
        "FROM chunk_embeddings ce "
        "JOIN document_chunks c ON c.id = ce.chunk_id "
        "JOIN documents d ON d.id = c.document_id "
        "WHERE ce.embedding_model_id = :model_id "
        "  AND c.access_level <= :lvl "
        "  AND d.access_level <= :lvl "
        "  AND (CAST(:scope_category AS text) IS NULL OR d.category = :scope_category) "
        "  AND (CAST(:scope_doc_id AS uuid) IS NULL OR d.id = :scope_doc_id) "
        "  AND (NOT :exclude_outdated OR NOT (coalesce(d.status_note, '') ~* :outdated_regex)) "
        "ORDER BY ce.embedding <=> CAST(:query_vec AS vector) ASC "
        "LIMIT :cand_limit"
    )
    rows = db.execute(
        sql_stmt,
        {
            "query_vec": vec_literal,
            "model_id": provider.embedding_model_id,
            "lvl": user_access_level,
            "scope_category": clean_cat,
            "scope_doc_id": document_id,
            "exclude_outdated": exclude_outdated,
            "outdated_regex": OUTDATED_STATUS_PATTERN,
            "cand_limit": candidate_limit,
        },
    ).all()
    return [(row[0], float(row[1])) for row in rows]


def _run_fts_search(
    db: Session,
    *,
    query: str,
    user_access_level: int,
    candidate_limit: int,
    category: str | None = None,
    document_id: uuid.UUID | None = None,
    exclude_outdated: bool = False,
) -> list[tuple[uuid.UUID, float]]:
    or_query = build_fts_or_query(query, strip_dutch_stopwords=False)
    simple_or_query = build_fts_or_query(query, strip_dutch_stopwords=True)
    if not or_query and not simple_or_query:
        return []
    effective_simple = simple_or_query or or_query
    clean_cat = (
        category.strip().lower()
        if category and category.strip() and category.strip().lower() != "alle"
        else None
    )

    sql_stmt = text(
        "WITH q AS ("
        "  SELECT "
        "    websearch_to_tsquery('dutch', :strict_query) AS q_strict, "
        "    websearch_to_tsquery('dutch', :or_query) AS q_or, "
        "    websearch_to_tsquery('simple', :simple_or_query) AS q_simple"
        ") "
        "SELECT c.id, "
        "  ("
        "    1.2 * ts_rank_cd(c.tsv_dutch, q.q_strict) + "
        "    0.8 * ts_rank_cd(c.tsv_dutch, q.q_or) + "
        "    0.5 * ts_rank_cd(c.tsv_simple, q.q_simple)"
        "  ) AS score "
        "FROM document_chunks c "
        "JOIN documents d ON d.id = c.document_id "
        "CROSS JOIN q "
        "WHERE c.access_level <= :lvl "
        "  AND d.access_level <= :lvl "
        "  AND (CAST(:scope_category AS text) IS NULL OR d.category = :scope_category) "
        "  AND (CAST(:scope_doc_id AS uuid) IS NULL OR d.id = :scope_doc_id) "
        "  AND (NOT :exclude_outdated OR NOT (coalesce(d.status_note, '') ~* :outdated_regex)) "
        "  AND ("
        "    c.tsv_dutch @@ q.q_strict "
        "    OR c.tsv_dutch @@ q.q_or "
        "    OR c.tsv_simple @@ q.q_simple"
        "  ) "
        "ORDER BY score DESC, c.document_date DESC "
        "LIMIT :cand_limit"
    )
    rows = db.execute(
        sql_stmt,
        {
            "strict_query": query.strip(),
            "or_query": or_query,
            "simple_or_query": effective_simple,
            "lvl": user_access_level,
            "scope_category": clean_cat,
            "scope_doc_id": document_id,
            "exclude_outdated": exclude_outdated,
            "outdated_regex": OUTDATED_STATUS_PATTERN,
            "cand_limit": candidate_limit,
        },
    ).all()
    return [(row[0], float(row[1])) for row in rows]


def hybrid_search(
    db: Session,
    *,
    query: str,
    user_access_level: int,
    provider: ModelProvider,
    top_k: int = 6,
    mode: SearchMode = "hybrid",
    rrf_k: int = 60,
    auto_index_if_configured: bool = True,
    category: str | None = None,
    document_id: uuid.UUID | None = None,
    exclude_outdated: bool = False,
) -> list[RetrievedChunk]:
    """Voer toegangsgefilterde vector-, full-text- of hybride zoekopdracht uit."""
    clean_query = query.strip()
    if not clean_query:
        return []

    # Garandeer fail-closed RLS in deze transactie.
    set_rls_access_level(db, user_access_level)
    candidate_limit = max(top_k * 4, 24)
    clean_category = (
        category.strip().lower()
        if category and category.strip() and category.strip().lower() != "alle"
        else None
    )

    vector_hits: list[tuple[uuid.UUID, float]] = []
    fts_hits: list[tuple[uuid.UUID, float]] = []

    if mode in ("hybrid", "vector"):
        try:
            vector_hits = _run_vector_search(
                db,
                query=clean_query,
                user_access_level=user_access_level,
                provider=provider,
                candidate_limit=candidate_limit,
                auto_index_if_configured=auto_index_if_configured,
                category=clean_category,
                document_id=document_id,
                exclude_outdated=exclude_outdated,
            )
        except (ProviderUnavailableError, ProviderTimeoutError, ProviderRateLimitError) as exc:
            if mode == "vector":
                raise
            logger.warning(
                "Vectorzoekopdracht tijdelijk niet beschikbaar (%s); "
                "val terug op full-text zoeken.",
                exc.status_code,
            )
            vector_hits = []

    if mode in ("hybrid", "fts"):
        fts_hits = _run_fts_search(
            db,
            query=clean_query,
            user_access_level=user_access_level,
            candidate_limit=candidate_limit,
            category=clean_category,
            document_id=document_id,
            exclude_outdated=exclude_outdated,
        )

    if not vector_hits and not fts_hits:
        return []

    rrf_scores: dict[uuid.UUID, float] = {}
    vec_rank_map: dict[uuid.UUID, tuple[int, float]] = {}
    fts_rank_map: dict[uuid.UUID, tuple[int, float]] = {}

    for rank, (chunk_id, sim_score) in enumerate(vector_hits, start=1):
        rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        vec_rank_map[chunk_id] = (rank, sim_score)

    for rank, (chunk_id, fts_score) in enumerate(fts_hits, start=1):
        rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        fts_rank_map[chunk_id] = (rank, fts_score)

    rerank_pool = max(top_k * 3, 20)
    ordered_ids = sorted(
        rrf_scores.keys(),
        key=lambda cid: rrf_scores[cid],
        reverse=True,
    )[:rerank_pool]

    hydration_stmt = (
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.id.in_(ordered_ids),
            DocumentChunk.access_level <= user_access_level,
            Document.access_level <= user_access_level,
        )
    )
    if clean_category is not None:
        hydration_stmt = hydration_stmt.where(Document.category == clean_category)
    if document_id is not None:
        hydration_stmt = hydration_stmt.where(Document.id == document_id)
    rows = db.execute(hydration_stmt).all()
    row_by_id = {
        chunk.id: (chunk, doc)
        for chunk, doc in rows
        if not (exclude_outdated and is_outdated_status_note(doc.status_note))
    }

    candidates: list[RetrievedChunk] = []
    for cid in ordered_ids:
        pair = row_by_id.get(cid)
        if pair is None:
            continue
        chunk, doc = pair
        vec_info = vec_rank_map.get(cid)
        fts_info = fts_rank_map.get(cid)
        candidates.append(
            RetrievedChunk(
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
                content=chunk.content,
                rrf_score=round(rrf_scores[cid], 6),
                vector_rank=vec_info[0] if vec_info else None,
                cosine_similarity=round(vec_info[1], 6) if vec_info else None,
                fts_rank=fts_info[0] if fts_info else None,
                fts_score=round(fts_info[1], 6) if fts_info else None,
            )
        )
    return rerank_candidates(clean_query, candidates, top_k=top_k)
