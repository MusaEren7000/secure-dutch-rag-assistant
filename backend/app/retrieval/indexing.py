"""Beheer van gescheiden vectorindexen per embedding-model en automatische herindexering."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from psycopg import sql
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import ProviderName, get_settings
from app.db.models import ChunkEmbedding, DocumentChunk, EmbeddingModel, UsageLedger
from app.db.session import create_admin_engine
from app.providers.base import EmbedDocumentInput, ModelProvider
from app.providers.errors import ProviderRateLimitError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexStatus:
    """Status van de vectorindex voor het actieve embedding-model."""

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


def partial_hnsw_index_name(model_id: str) -> str:
    """Bepaal een stabiele, veilige PostgreSQL-indexnaam voor één embedding-model."""
    digest = hashlib.sha256(model_id.encode("utf-8")).hexdigest()[:12]
    return f"ix_chunk_emb_hnsw_{digest}"


def ensure_embedding_model_registered(provider: ModelProvider) -> str:
    """Registreer het embedding-model en maak een eigen partiële HNSW-index aan."""
    model_id = provider.embedding_model_id
    index_name = partial_hnsw_index_name(model_id)

    engine = create_admin_engine()
    try:
        with Session(engine) as db:
            stmt = (
                pg_insert(EmbeddingModel)
                .values(
                    id=model_id,
                    provider=provider.provider_name.value,
                    model_name=provider.embedding_model_name,
                    dimensions=provider.embedding_dimensions,
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            db.execute(stmt)
            db.commit()

            raw_conn = db.connection().connection.driver_connection
            if raw_conn is None:
                raise RuntimeError("Geen geldige PostgreSQL-verbinding voor indexcreatie.")

            with raw_conn.cursor() as cur:
                ddl = sql.SQL(
                    "CREATE INDEX IF NOT EXISTS {idx_name} "
                    "ON chunk_embeddings USING hnsw (embedding vector_cosine_ops) "
                    "WHERE embedding_model_id = {model_id}"
                ).format(
                    idx_name=sql.Identifier(index_name),
                    model_id=sql.Literal(model_id),
                )
                cur.execute(ddl)
            db.commit()
    finally:
        engine.dispose()

    return index_name


def get_index_status(db: Session, provider: ModelProvider) -> IndexStatus:
    """Lees hoeveel (voor deze sessie zichtbare) chunks al geïndexeerd zijn voor dit model."""
    model_id = provider.embedding_model_id
    total_chunks = int(db.execute(select(func.count(DocumentChunk.id))).scalar_one())
    indexed_chunks = int(
        db.execute(
            select(func.count(ChunkEmbedding.chunk_id)).where(
                ChunkEmbedding.embedding_model_id == model_id
            )
        ).scalar_one()
    )
    missing = max(total_chunks - indexed_chunks, 0)
    return IndexStatus(
        embedding_model_id=model_id,
        provider=provider.provider_name.value,
        model_name=provider.embedding_model_name,
        dimensions=provider.embedding_dimensions,
        provider_configured=provider.is_configured(),
        total_chunks=total_chunks,
        indexed_chunks=indexed_chunks,
        missing_chunks=missing,
        is_ready=(missing == 0 and total_chunks > 0),
        hnsw_index_name=partial_hnsw_index_name(model_id),
    )


def sync_embedding_index(
    provider: ModelProvider,
    *,
    document_id: uuid.UUID | None = None,
    commit_batch_size: int = 16,
    rate_limit_wait_seconds: float | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """Indexeer alle ontbrekende documentfragmenten voor het actieve embedding-model.

    Vectoren van andere embedding-modellen worden niet aangeraakt of gemengd.
    Verwerkt per batch en commit tussentijds, zodat bij een Free Tier HTTP 429
    reeds geïndexeerde fragmenten behouden blijven.
    """
    model_id = provider.embedding_model_id
    ensure_embedding_model_registered(provider)

    batch_size = max(1, commit_batch_size)
    if rate_limit_wait_seconds is not None:
        wait_seconds = max(0.0, rate_limit_wait_seconds)
    elif (
        provider.provider_name == ProviderName.GEMINI
        and get_settings().gemini_billing_tier == "free"
    ):
        wait_seconds = 65.0
    else:
        wait_seconds = 0.0

    max_rate_limit_waits = 2
    total_newly_indexed = 0
    total_tokens = 0
    all_already_norm = True

    engine = create_admin_engine()
    try:
        with Session(engine) as db:
            already_subq = select(ChunkEmbedding.chunk_id).where(
                ChunkEmbedding.embedding_model_id == model_id
            )
            stmt = (
                select(DocumentChunk)
                .where(DocumentChunk.id.notin_(already_subq))
                .order_by(DocumentChunk.document_id.asc(), DocumentChunk.chunk_index.asc())
            )
            if document_id is not None:
                stmt = stmt.where(DocumentChunk.document_id == document_id)

            missing_chunks = list(db.execute(stmt).scalars().all())
            if not missing_chunks:
                return 0

            for start in range(0, len(missing_chunks), batch_size):
                chunk_slice = missing_chunks[start : start + batch_size]
                batch_inputs = [
                    EmbedDocumentInput(
                        title=chunk.title,
                        text=(
                            f"{chunk.section_title}\n{chunk.content}"
                            if chunk.section_title
                            else chunk.content
                        ),
                    )
                    for chunk in chunk_slice
                ]

                waits_done = 0
                while True:
                    try:
                        batch_result = provider.embed_documents(batch_inputs)
                        break
                    except ProviderRateLimitError:
                        if wait_seconds <= 0.0 or waits_done >= max_rate_limit_waits:
                            raise
                        waits_done += 1
                        logger.warning(
                            "Rate-limit (HTTP 429) tijdens indexeren van batch %d-%d/%d "
                            "(%s); wacht %.0fs (wachtpoging %d/%d)...",
                            start + 1,
                            start + len(chunk_slice),
                            len(missing_chunks),
                            model_id,
                            wait_seconds,
                            waits_done,
                            max_rate_limit_waits,
                        )
                        sleep_fn(wait_seconds)

                if len(batch_result.vectors) != len(chunk_slice):
                    raise RuntimeError(
                        "Aantal embeddings komt niet overeen met aantal ontbrekende fragmenten."
                    )

                for chunk, vector in zip(chunk_slice, batch_result.vectors, strict=True):
                    db.add(
                        ChunkEmbedding(
                            chunk_id=chunk.id,
                            embedding_model_id=model_id,
                            embedding=vector,
                            is_normalized=True,
                        )
                    )

                # Gratis AI Studio Free Tier & lokale Ollama hebben kosten 0 USD.
                db.add(
                    UsageLedger(
                        usage_date=date.today(),
                        user_id=None,
                        provider=provider.provider_name.value,
                        model_name=provider.embedding_model_name,
                        operation="embed",
                        input_tokens=batch_result.input_tokens,
                        output_tokens=0,
                        estimated_cost_usd=Decimal("0"),
                    )
                )
                db.commit()

                total_newly_indexed += len(chunk_slice)
                total_tokens += batch_result.input_tokens
                all_already_norm = all_already_norm and batch_result.already_normalized

            logger.info(
                "Embeddings bijgewerkt: model_id=%s nieuw=%d tokens=%d already_norm=%s",
                model_id,
                total_newly_indexed,
                total_tokens,
                all_already_norm,
            )
            return total_newly_indexed
    finally:
        engine.dispose()
