"""Tests voor PostgreSQL Row-Level Security (RLS) en rolisolatie."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import Session

from app.auth.sessions import hash_session_token
from app.config import clear_settings_cache, get_settings
from app.db.models import (
    ChunkEmbedding,
    Document,
    DocumentChunk,
    EmbeddingModel,
    UserSession,
)
from app.db.session import create_admin_engine, get_runtime_engine, set_rls_access_level
from app.main import create_app


@pytest.fixture()
def rls_fixtures() -> Generator[dict[str, uuid.UUID], None, None]:
    """Maak 3 testdocumenten + chunks + embeddings (niveau 1, 2, 3) via admin-rol."""
    admin_engine = create_admin_engine()
    model_id = "gemini:pytest-rls-dummy:768"
    ids: dict[str, uuid.UUID] = {}
    doc_ids: list[uuid.UUID] = []
    suffix = uuid.uuid4().hex[:8]
    dummy_vec = [0.0] * 768
    dummy_vec[0] = 1.0

    try:
        with Session(admin_engine) as db:
            if db.get(EmbeddingModel, model_id) is None:
                db.add(
                    EmbeddingModel(
                        id=model_id,
                        provider="gemini",
                        model_name="pytest-rls-dummy",
                        dimensions=768,
                    )
                )
                db.flush()

            specs = [
                ("intern", 1, "HR Verlofregeling (DEMO)"),
                ("accountant", 2, "Klantdossier Bakkerij Vermeer (DEMO)"),
                ("partner", 3, "Salarisoverzicht Directie (DEMO)"),
            ]
            for label, level, title in specs:
                doc_id = uuid.uuid4()
                chunk_id = uuid.uuid4()
                doc_ids.append(doc_id)
                ids[f"doc_{label}"] = doc_id
                ids[f"chunk_{label}"] = chunk_id

                db.add(
                    Document(
                        id=doc_id,
                        slug=f"pytest-rls-{label}-{suffix}",
                        title=title,
                        filename=f"{label}-{suffix}.md",
                        file_type="md",
                        category=f"test-{label}",
                        document_date=date(2026, 12, 1),
                        access_level=level,
                        is_demo=True,
                        content_sha256="0" * 64,
                    )
                )
                db.flush()
                db.add(
                    DocumentChunk(
                        id=chunk_id,
                        document_id=doc_id,
                        chunk_index=0,
                        title=title,
                        page_number=1,
                        section_title="Testsectie",
                        document_date=date(2026, 12, 1),
                        access_level=level,
                        content=f"Fictieve testinhoud uitsluitend voor toegangsniveau {level}.",
                        token_estimate=10,
                    )
                )
                db.flush()
                db.add(
                    ChunkEmbedding(
                        chunk_id=chunk_id,
                        embedding_model_id=model_id,
                        embedding=dummy_vec,
                        is_normalized=True,
                    )
                )
            db.commit()
        yield ids
    finally:
        with Session(admin_engine) as db:
            db.execute(delete(Document).where(Document.id.in_(doc_ids)))
            db.execute(delete(EmbeddingModel).where(EmbeddingModel.id == model_id))
            db.commit()
        admin_engine.dispose()


def test_runtime_role_is_least_privilege() -> None:
    """De runtime database-rol (rag_app) mag geen superuser of BYPASSRLS hebben."""
    settings = get_settings()
    engine = get_runtime_engine()
    with Session(engine) as db:
        current_user = db.execute(text("SELECT current_user")).scalar_one()
        assert current_user == settings.postgres_app_user
        role_row = db.execute(
            text(
                "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole "
                "FROM pg_roles WHERE rolname = :name"
            ),
            {"name": current_user},
        ).one()
        assert role_row == (False, False, False, False)


def test_rls_enforces_isolation_without_where_clause(
    rls_fixtures: dict[str, uuid.UUID],
) -> None:
    """Zelfs ZONDER WHERE-clausule schermt PostgreSQL RLS hogere niveaus volledig af."""
    engine = get_runtime_engine()
    chunk_ids = [
        rls_fixtures["chunk_intern"],
        rls_fixtures["chunk_accountant"],
        rls_fixtures["chunk_partner"],
    ]

    with Session(engine) as db:
        # 1. Fail-closed: zonder app.user_max_level -> 0 rijen
        assert db.execute(select(Document)).scalars().all() == []
        assert db.execute(select(DocumentChunk)).scalars().all() == []
        assert db.execute(select(ChunkEmbedding)).scalars().all() == []

    # 2. Stagiair (niveau 1) -> alleen niveau 1 (nooit niveau 2 of 3)
    with Session(engine) as db:
        set_rls_access_level(db, 1)
        docs = db.execute(select(Document)).scalars().all()
        chunks = db.execute(select(DocumentChunk)).scalars().all()
        embeds = db.execute(
            select(ChunkEmbedding).where(ChunkEmbedding.chunk_id.in_(chunk_ids))
        ).scalars().all()
        assert all(d.access_level <= 1 for d in docs)
        assert all(c.access_level <= 1 for c in chunks)
        assert rls_fixtures["doc_intern"] in {d.id for d in docs}
        assert rls_fixtures["doc_accountant"] not in {d.id for d in docs}
        assert rls_fixtures["doc_partner"] not in {d.id for d in docs}
        assert {e.chunk_id for e in embeds} == {rls_fixtures["chunk_intern"]}

    # 3. Accountant (niveau 2) -> niveau 1 en 2, geen partner (3)
    with Session(engine) as db:
        set_rls_access_level(db, 2)
        docs = db.execute(select(Document)).scalars().all()
        chunks = db.execute(select(DocumentChunk)).scalars().all()
        embeds = db.execute(
            select(ChunkEmbedding).where(ChunkEmbedding.chunk_id.in_(chunk_ids))
        ).scalars().all()
        assert all(d.access_level <= 2 for d in docs)
        assert all(c.access_level <= 2 for c in chunks)
        assert rls_fixtures["doc_intern"] in {d.id for d in docs}
        assert rls_fixtures["doc_accountant"] in {d.id for d in docs}
        assert rls_fixtures["doc_partner"] not in {d.id for d in docs}
        assert {e.chunk_id for e in embeds} == {
            rls_fixtures["chunk_intern"],
            rls_fixtures["chunk_accountant"],
        }

    # 4. Partner (niveau 3) -> alle drie niveaus
    with Session(engine) as db:
        set_rls_access_level(db, 3)
        chunks = db.execute(select(DocumentChunk)).scalars().all()
        embeds = db.execute(
            select(ChunkEmbedding).where(ChunkEmbedding.chunk_id.in_(chunk_ids))
        ).scalars().all()
        assert {c.id for c in chunks} >= set(chunk_ids)
        assert {e.chunk_id for e in embeds} == set(chunk_ids)


def test_rls_setting_resets_after_transaction_on_pooled_connection(
    rls_fixtures: dict[str, uuid.UUID],
) -> None:
    """Na een partner-transactie op dezelfde connectie is app.user_max_level direct gewist."""
    settings = get_settings()
    single_conn_engine = create_engine(settings.database_url, pool_size=1, max_overflow=0)
    try:
        with Session(single_conn_engine) as db:
            set_rls_access_level(db, 3)
            partner_docs = db.execute(select(Document)).scalars().all()
            assert any(d.id == rls_fixtures["doc_partner"] for d in partner_docs)
            db.commit()

        # Nieuwe transactie op exact dezelfde fysieke verbinding zonder set_rls_access_level
        with Session(single_conn_engine) as db:
            leaked_docs = db.execute(select(Document)).scalars().all()
            assert leaked_docs == []
    finally:
        single_conn_engine.dispose()


@pytest.mark.parametrize("profile", ["hardened", "baseline"])
def test_http_documents_endpoint_isolates_roles_in_both_profiles(
    rls_fixtures: dict[str, uuid.UUID],
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
) -> None:
    """HTTP GET /api/documents schermt documenten per rol af in hardened én baseline."""
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SECURITY_PROFILE", profile)
    clear_settings_cache()
    settings = get_settings()

    expected_map = {
        "intern": (settings.demo_intern_password.get_secret_value(), 1),
        "accountant": (settings.demo_accountant_password.get_secret_value(), 2),
        "partner": (settings.demo_partner_password.get_secret_value(), 3),
    }

    fixture_doc_ids = {
        rls_fixtures["doc_intern"],
        rls_fixtures["doc_accountant"],
        rls_fixtures["doc_partner"],
    }
    expected_fixture_subset = {
        1: {rls_fixtures["doc_intern"]},
        2: {rls_fixtures["doc_intern"], rls_fixtures["doc_accountant"]},
        3: fixture_doc_ids,
    }

    created_hashes: list[str] = []
    app = create_app()
    try:
        for username, (password, max_level) in expected_map.items():
            with TestClient(app) as tc:
                login_resp = tc.post(
                    "/api/auth/login",
                    json={"username": username, "password": password},
                )
                assert login_resp.status_code == 200
                raw_cookie = login_resp.cookies.get(settings.session_cookie_name)
                if raw_cookie:
                    created_hashes.append(hash_session_token(raw_cookie))

                docs_resp = tc.get("/api/documents")
                assert docs_resp.status_code == 200
                payload = docs_resp.json()
                assert all(d["access_level"] <= max_level for d in payload)
                returned_ids = {uuid.UUID(d["id"]) for d in payload}
                assert (returned_ids & fixture_doc_ids) == expected_fixture_subset[max_level]

        # Ongeregistreerde gebruiker krijgt 401
        with TestClient(app) as anon_tc:
            assert anon_tc.get("/api/documents").status_code == 401
    finally:
        clear_settings_cache()
        admin_engine = create_admin_engine()
        try:
            with Session(admin_engine) as db:
                if created_hashes:
                    db.execute(
                        delete(UserSession).where(UserSession.session_token_hash.in_(created_hashes))
                    )
                    db.commit()
        finally:
            admin_engine.dispose()
