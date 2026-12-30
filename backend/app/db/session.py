"""Database-engines, sessiebeheer en transactiegebonden PostgreSQL RLS-context."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_runtime_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_runtime_engine() -> Engine:
    """Retourneer de singleton SQLAlchemy-engine voor de beperkte rag_app-rol."""
    global _runtime_engine, _session_factory
    if _runtime_engine is None:
        settings = get_settings()
        _runtime_engine = create_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=10,
            future=True,
        )
        _session_factory = sessionmaker(
            bind=_runtime_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _runtime_engine


def get_session_factory() -> sessionmaker[Session]:
    """Retourneer de singleton sessionmaker gebonden aan de rag_app-engine."""
    if _session_factory is None:
        get_runtime_engine()
    assert _session_factory is not None
    return _session_factory


def reset_runtime_engine() -> None:
    """Sluit en reset de gecachte runtime-engine (voor tests)."""
    global _runtime_engine, _session_factory
    if _runtime_engine is not None:
        _runtime_engine.dispose()
    _runtime_engine = None
    _session_factory = None


def create_admin_engine() -> Engine:
    """Maak een engine voor beheertaken (migraties, seed, test-fixtures).

    Mag NOOIT worden gebruikt voor normale gebruikersverzoeken.
    """
    settings = get_settings()
    return create_engine(
        settings.database_admin_url,
        pool_pre_ping=True,
        future=True,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency voor een database-sessie met de rag_app-rol."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def set_rls_access_level(session: Session, access_level: int) -> None:
    """Stel app.user_max_level transactie-lokaal in voor PostgreSQL RLS.

    is_local=true zorgt dat PostgreSQL de waarde automatisch wist zodra de
    transactie eindigt (commit of rollback), zodat er nooit rechten lekken
    naar een volgende gebruiker via de connection pool.
    """
    if access_level not in (1, 2, 3):
        raise ValueError(f"Ongeldig toegangsniveau voor RLS: {access_level!r}")
    session.execute(
        text("SELECT set_config('app.user_max_level', :lvl, true)"),
        {"lvl": str(access_level)},
    )


def set_rls_user_id(session: Session, user_id: uuid.UUID) -> None:
    """Stel app.current_user_id transactie-lokaal in voor per-gebruiker PostgreSQL RLS.

    is_local=true zorgt dat PostgreSQL de waarde automatisch wist zodra de
    transactie eindigt (commit of rollback), zodat chatgeschiedenis nooit kan
    lekken naar een andere gebruiker via de connection pool.
    """
    session.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )


@contextmanager
def rls_session_scope(session: Session, access_level: int) -> Generator[Session, None, None]:
    """Context manager die RLS-niveau transactie-lokaal activeert."""
    set_rls_access_level(session, access_level)
    yield session
