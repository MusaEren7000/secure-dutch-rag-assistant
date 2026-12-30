"""Voeg audit_logs en answer_feedback tabellen toe voor compliance en continue verbetering.

Revision ID: 0003_audit_and_feedback
Revises: 0002_per_model_vector_index
Create Date: 2026-12-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql
from sqlalchemy.dialects import postgresql

from app.config import get_settings

revision: str = "0003_audit_and_feedback"
down_revision: str | None = "0002_per_model_vector_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("search_mode", sa.String(16), nullable=True),
        sa.Column("citation_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "cited_titles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "injection_alerts_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "latency_ms", sa.Numeric(10, 2), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "estimated_cost_usd",
            sa.Numeric(10, 6),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "paid_equivalent_cost_usd",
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
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "answer_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("rating", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(32), nullable=True),
        sa.Column("question_preview", sa.String(200), nullable=False),
        sa.Column(
            "cited_titles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("rating IN ('helpful', 'incorrect')", name="ck_answer_feedback_rating"),
        sa.CheckConstraint(
            "reason IS NULL OR reason IN ('verouderd', 'verkeerde_bron', 'onvolledig', 'anders')",
            name="ck_answer_feedback_reason",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_answer_feedback_created_at", "answer_feedback", ["created_at"])

    settings = get_settings()
    bind = op.get_bind()
    raw_conn = bind.connection.driver_connection
    role_ident = sql.Identifier(settings.postgres_app_user)
    with raw_conn.cursor() as cur:
        cur.execute(
            sql.SQL("GRANT SELECT, INSERT ON TABLE audit_logs, answer_feedback TO {role}").format(
                role=role_ident
            )
        )


def downgrade() -> None:
    op.drop_index("ix_answer_feedback_created_at", table_name="answer_feedback")
    op.drop_table("answer_feedback")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")
