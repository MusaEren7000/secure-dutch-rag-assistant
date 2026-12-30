"""Server-side database-sessies met gehashte cookie-tokens en CSRF-tokens."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import User, UserSession


def hash_session_token(raw_token: str) -> str:
    """Bereken de SHA-256-hash van een ruw sessie-token.

    Alleen deze hash wordt opgeslagen in PostgreSQL, nooit de ruwe cookie-waarde.
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_ip(client_ip: str | None) -> str | None:
    """Hash een IP-adres voor minimale opslag in het kader van dataminimalisatie."""
    if not client_ip:
        return None
    return hashlib.sha256(client_ip.encode("utf-8")).hexdigest()


def create_user_session(
    db: Session,
    user: User,
    *,
    user_agent: str | None = None,
    client_ip: str | None = None,
) -> tuple[str, UserSession]:
    """Maak een nieuwe server-side sessie en retourneer (raw_token, UserSession)."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)

    db_session = UserSession(
        session_token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        user_agent=user_agent[:255] if user_agent else None,
        ip_hash=hash_ip(client_ip),
    )
    db.add(db_session)
    db.commit()
    db.refresh(db_session)
    return raw_token, db_session


def get_active_session(db: Session, raw_token: str | None) -> tuple[UserSession, User] | None:
    """Zoek een geldige, niet-ingetrokken en niet-verlopen sessie op basis van de cookie."""
    if not raw_token:
        return None

    token_hash = hash_session_token(raw_token)
    now = datetime.now(UTC)

    stmt = (
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(
            UserSession.session_token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            User.is_active.is_(True),
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        return None
    return row[0], row[1]


def revoke_session(db: Session, db_session: UserSession) -> None:
    """Trek een actieve sessie direct in."""
    db_session.revoked_at = datetime.now(UTC)
    db.add(db_session)
    db.commit()
