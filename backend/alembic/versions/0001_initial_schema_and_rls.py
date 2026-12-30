"""Initieel schema, pgvector-extensie, beperkte rag_app-rol en PostgreSQL RLS.

Revision ID: 0001_initial_schema_and_rls
Revises:
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from psycopg import sql
from sqlalchemy.dialects import postgresql

from alembic import op
from app.config import get_settings

revision: str = "0001_initial_schema_and_rls"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ensure_runtime_role() -> tuple[str, object]:
    """Maak of werk de beperkte runtime-rol (rag_app) veilig bij."""
    settings = get_settings()
    app_user = settings.postgres_app_user
    app_password = settings.postgres_app_password.get_secret_value()

    bind = op.get_bind()
    exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :rolname"),
        {"rolname": app_user},
    ).scalar()

    raw_conn = bind.connection.driver_connection
    assert raw_conn is not None

    with raw_conn.cursor() as cur:
        if exists:
            stmt = sql.SQL(
                "ALTER ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOBYPASSRLS PASSWORD {pw}"
            ).format(role=sql.Identifier(app_user), pw=sql.Literal(app_password))
        else:
            stmt = sql.SQL(
                "CREATE ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOBYPASSRLS PASSWORD {pw}"
            ).format(role=sql.Identifier(app_user), pw=sql.Literal(app_password))
        cur.execute(stmt)

    return app_user, sql.Identifier(app_user)


def upgrade() -> None:
    # 1. Extensies
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # 2. Beperkte runtime-rol zonder superuser of BYPASSRLS
    _, role_ident = _ensure_runtime_role()
    bind = op.get_bind()
    raw_conn = bind.connection.driver_connection
    assert raw_conn is not None

    # 3. Tabellen
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("display_name", sa.String(128), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("access_level", sa.SmallInteger(), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("role IN ('intern', 'accountant', 'partner')", name="ck_users_role"),
        sa.CheckConstraint("access_level BETWEEN 1 AND 3", name="ck_users_access_level"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("session_token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("session_token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index(
        "ix_user_sessions_session_token_hash", "user_sessions", ["session_token_hash"], unique=True
    )
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(128), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(16), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=False),
        sa.Column("access_level", sa.SmallInteger(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status_note", sa.String(255), nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("file_type IN ('pdf', 'docx', 'md')", name="ck_documents_file_type"),
        sa.CheckConstraint("access_level BETWEEN 1 AND 3", name="ck_documents_access_level"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("slug", name="uq_documents_slug"),
    )
    op.create_index("ix_documents_access_level", "documents", ["access_level"])
    op.create_index("ix_documents_document_date", "documents", ["document_date"])

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_title", sa.String(255), nullable=True),
        sa.Column("document_date", sa.Date(), nullable=False),
        sa.Column("access_level", sa.SmallInteger(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "tsv_dutch",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('dutch', coalesce(title, '') || ' ' || "
                "coalesce(section_title, '') || ' ' || coalesce(content, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "tsv_simple",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('simple', coalesce(title, '') || ' ' || "
                "coalesce(section_title, '') || ' ' || coalesce(content, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("access_level BETWEEN 1 AND 3", name="ck_document_chunks_access_level"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_doc_idx"),
    )
    op.create_index("ix_document_chunks_access_level", "document_chunks", ["access_level"])
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.create_index(
        "ix_document_chunks_tsv_dutch",
        "document_chunks",
        ["tsv_dutch"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_document_chunks_tsv_simple",
        "document_chunks",
        ["tsv_simple"],
        postgresql_using="gin",
    )

    op.create_table(
        "embedding_models",
        sa.Column("id", sa.String(128), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("provider IN ('gemini', 'ollama')", name="ck_embedding_models_provider"),
        sa.CheckConstraint("dimensions BETWEEN 128 AND 3072", name="ck_embedding_models_dims"),
    )

    op.create_table(
        "chunk_embeddings",
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("embedding_model_id", sa.String(128), primary_key=True, nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("is_normalized", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["chunk_id"], ["document_chunks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["embedding_model_id"], ["embedding_models.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_chunk_embeddings_model_id", "chunk_embeddings", ["embedding_model_id"]
    )
    op.create_index(
        "ix_chunk_embeddings_embedding_hnsw",
        "chunk_embeddings",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "usage_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "estimated_cost_usd",
            sa.Numeric(10, 6),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_usage_ledger_usage_date", "usage_ledger", ["usage_date"])
    op.create_index("ix_usage_ledger_user_id", "usage_ledger", ["user_id"])

    # 4. Row-Level Security (fail-closed: zonder app.user_max_level = 0 rijen)
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE documents FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_chunks FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chunk_embeddings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chunk_embeddings FORCE ROW LEVEL SECURITY")

    with raw_conn.cursor() as cur:
        # Minimale privileges voor rag_app
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {role}").format(role=role_ident))
        cur.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
                "users, user_sessions, documents, document_chunks, "
                "embedding_models, chunk_embeddings, usage_ledger TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL("GRANT SELECT ON TABLE alembic_version TO {role}").format(role=role_ident)
        )

        # RLS-policies voor rag_app
        cur.execute(
            sql.SQL(
                "CREATE POLICY documents_access_policy ON documents "
                "FOR ALL TO {role} "
                "USING (access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0)) "
                "WITH CHECK (access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0))"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "CREATE POLICY document_chunks_access_policy ON document_chunks "
                "FOR ALL TO {role} "
                "USING (access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0)) "
                "WITH CHECK (access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0))"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "CREATE POLICY chunk_embeddings_access_policy ON chunk_embeddings "
                "FOR ALL TO {role} "
                "USING (EXISTS ("
                "  SELECT 1 FROM document_chunks c "
                "  WHERE c.id = chunk_embeddings.chunk_id "
                "    AND c.access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0)"
                ")) "
                "WITH CHECK (EXISTS ("
                "  SELECT 1 FROM document_chunks c "
                "  WHERE c.id = chunk_embeddings.chunk_id "
                "    AND c.access_level <= COALESCE(NULLIF(current_setting('app.user_max_level', true), '')::smallint, 0)"
                "))"
            ).format(role=role_ident)
        )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS chunk_embeddings_access_policy ON chunk_embeddings")
    op.execute("DROP POLICY IF EXISTS document_chunks_access_policy ON document_chunks")
    op.execute("DROP POLICY IF EXISTS documents_access_policy ON documents")
    op.drop_table("usage_ledger")
    op.drop_table("chunk_embeddings")
    op.drop_table("embedding_models")
    op.drop_table("document_chunks")
    op.drop_table("documents")
    op.drop_table("user_sessions")
    op.drop_table("users")
