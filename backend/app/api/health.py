"""Health-endpoint dat database-rol en pgvector-beschikbaarheid controleert."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    """Statusoverzicht van backend en database."""

    status: str
    app_env: str
    security_profile: str
    demo_mode: bool
    db_user: str
    pgvector_version: str | None


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Controleer of backend en PostgreSQL (+ pgvector) gezond draaien."""
    settings = get_settings()
    row = db.execute(
        text(
            "SELECT current_user, "
            "(SELECT extversion FROM pg_extension WHERE extname = 'vector')"
        )
    ).one()
    db_user = str(row[0])
    pgvector_version = str(row[1]) if row[1] is not None else None
    return HealthResponse(
        status="ok",
        app_env=settings.app_env.value,
        security_profile=settings.security_profile.value,
        demo_mode=True,
        db_user=db_user,
        pgvector_version=pgvector_version,
    )
