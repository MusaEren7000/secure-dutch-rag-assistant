"""Voeg rate_limit_events tabel toe voor gedeelde PostgreSQL sliding-window rate limiting.

Revision ID: 0006_shared_rate_limit_events
Revises: 0005_server_chat_history_rls
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from psycopg import sql
from sqlalchemy.dialects import postgresql

from app.config import get_settings

revision: str = "0006_shared_rate_limit_events"
down_revision: str | None = "0005_server_chat_history_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("bucket_key", sa.String(128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_rate_limit_events_bucket_created",
        "rate_limit_events",
        ["bucket_key", "created_at"],
    )

    bind = op.get_bind()
    raw_conn = bind.connection.driver_connection
    settings = get_settings()
    role_ident = sql.Identifier(settings.postgres_app_user)
    with raw_conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, DELETE ON TABLE rate_limit_events TO {role}"
            ).format(role=role_ident)
        )


def downgrade() -> None:
    op.drop_table("rate_limit_events")
