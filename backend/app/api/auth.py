"""Authenticatie-endpoints met server-side sessies en CSRF-bescherming."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    AuthenticatedContext,
    require_authenticated_user,
    require_csrf,
)
from app.auth.passwords import burn_dummy_verify, verify_password
from app.auth.sessions import create_user_session, revoke_session
from app.config import ROLE_LABEL_NL, UserRole, get_settings
from app.db.models import User
from app.db.session import get_db
from app.security.limits import enforce_login_rate_limit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    """Inloggegevens voor een demo-account."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserPublic(BaseModel):
    """Publieke gebruikersweergave (zonder wachtwoord-hash)."""

    id: uuid.UUID
    username: str
    display_name: str
    role: str
    role_label: str
    access_level: int


class AuthSessionResponse(BaseModel):
    """Antwoord bij succesvolle login of sessiecontrole."""

    user: UserPublic
    csrf_token: str


class MessageResponse(BaseModel):
    """Eenvoudig Nederlandstalig statusbericht."""

    detail: str


def _to_user_public(user: User) -> UserPublic:
    role_enum = UserRole(user.role)
    return UserPublic(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        role_label=ROLE_LABEL_NL[role_enum],
        access_level=user.access_level,
    )


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Log in en maak een server-side database-sessie met HttpOnly cookie."""
    client_ip = request.client.host if request.client else None
    enforce_login_rate_limit(client_ip)

    username = payload.username.strip().lower()
    user = db.execute(
        select(User).where(User.username == username, User.is_active.is_(True))
    ).scalar_one_or_none()

    if user is None:
        burn_dummy_verify(payload.password)
        logger.info("Mislukte inlogpoging voor onbekende gebruiker: %s", username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ongeldige gebruikersnaam of wachtwoord.",
        )

    if not verify_password(payload.password, user.password_hash):
        logger.info("Mislukte inlogpoging voor gebruiker: %s", username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ongeldige gebruikersnaam of wachtwoord.",
        )

    user_agent = request.headers.get("user-agent")
    raw_token, db_session = create_user_session(
        db,
        user,
        user_agent=user_agent,
        client_ip=client_ip,
    )

    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    logger.info("Gebruiker ingelogd: %s (rol=%s)", user.username, user.role)
    return AuthSessionResponse(user=_to_user_public(user), csrf_token=db_session.csrf_token)


@router.get("/me", response_model=AuthSessionResponse)
def me(ctx: AuthenticatedContext = Depends(require_authenticated_user)) -> AuthSessionResponse:
    """Geef de huidige ingelogde gebruiker en het bijbehorende CSRF-token terug."""
    return AuthSessionResponse(user=_to_user_public(ctx.user), csrf_token=ctx.csrf_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Trek de actieve sessie in en verwijder de sessie-cookie."""
    revoke_session(db, ctx.session)
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    logger.info("Gebruiker uitgelogd: %s", ctx.user.username)
    return MessageResponse(detail="U bent uitgelogd.")
