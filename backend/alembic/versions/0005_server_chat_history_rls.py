"""Voeg server-side chat_threads en chat_messages toe met per-user FORCE RLS.

Revision ID: 0005_server_chat_history_rls
Revises: 0004_document_categories
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql
from sqlalchemy.dialects import postgresql

from app.config import get_settings

revision: str = "0005_server_chat_history_rls"
down_revision: str | None = "0004_document_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_threads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_chat_threads_user_pinned_updated",
        "chat_threads",
        ["user_id", "pinned", "updated_at"],
    )

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("kind IN ('rag', 'retrieval')", name="ck_chat_messages_kind"),
        sa.ForeignKeyConstraint(["thread_id"], ["chat_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_chat_messages_thread_created",
        "chat_messages",
        ["thread_id", "created_at"],
    )
    op.create_index("ix_chat_messages_user_id", "chat_messages", ["user_id"])

    # Fail-closed per-gebruiker Row-Level Security (zonder app.current_user_id = 0 rijen)
    op.execute("ALTER TABLE chat_threads ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chat_threads FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chat_messages FORCE ROW LEVEL SECURITY")

    bind = op.get_bind()
    raw_conn = bind.connection.driver_connection
    settings = get_settings()
    role_ident = sql.Identifier(settings.postgres_app_user)
    with raw_conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE chat_threads, chat_messages TO {role}"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "CREATE POLICY chat_threads_owner_policy ON chat_threads "
                "FOR ALL TO {role} "
                "USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid) "
                "WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"
            ).format(role=role_ident)
        )
        cur.execute(
            sql.SQL(
                "CREATE POLICY chat_messages_owner_policy ON chat_messages "
                "FOR ALL TO {role} "
                "USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid) "
                "WITH CHECK ("
                "  user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid "
                "  AND EXISTS ("
                "    SELECT 1 FROM chat_threads t "
                "    WHERE t.id = chat_messages.thread_id "
                "      AND t.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid"
                "  )"
                ")"
            ).format(role=role_ident)
        )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS chat_messages_owner_policy ON chat_messages")
    op.execute("DROP POLICY IF EXISTS chat_threads_owner_policy ON chat_threads")
    op.drop_table("chat_messages")
    op.drop_table("chat_threads")
