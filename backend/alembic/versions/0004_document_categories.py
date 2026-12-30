"""Voeg document_categories tabel toe met standaardcategorieën en ondersteuning voor eigen categorieën.

Revision ID: 0004_document_categories
Revises: 0003_audit_and_feedback
Create Date: 2026-12-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql
from sqlalchemy.dialects import postgresql

from app.config import get_settings

revision: str = "0004_document_categories"
down_revision: str | None = "0003_audit_and_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("hr", "HR"),
    ("btw", "BTW"),
    ("klantdossier", "Klantdossiers"),
    ("salarissen", "Salarissen"),
    ("contracten", "Contracten"),
    ("notulen", "Notulen"),
)


def upgrade() -> None:
    op.create_table(
        "document_categories",
        sa.Column("slug", sa.String(64), primary_key=True, nullable=False),
        sa.Column("label", sa.String(64), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )

    bind = op.get_bind()
    raw_conn = bind.connection.driver_connection
    settings = get_settings()
    role_ident = sql.Identifier(settings.postgres_app_user)
    with raw_conn.cursor() as cur:
        for slug, label in DEFAULT_CATEGORIES:
            cur.execute(
                "INSERT INTO document_categories (slug, label, is_default) "
                "VALUES (%s, %s, true) ON CONFLICT (slug) DO NOTHING",
                (slug, label),
            )
        cur.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, DELETE ON TABLE document_categories TO {role}"
            ).format(role=role_ident)
        )


def downgrade() -> None:
    op.drop_table("document_categories")
