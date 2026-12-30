"""FastAPI dependencies voor sessie-authenticatie, CSRF-validatie, RBAC en RLS."""

from __future__ import annotations

import hmac
from collections.abc import Callable, Generator
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.sessions import get_active_session
from app.config import ROLE_ACCESS_LEVEL, UserRole, get_settings
from app.db.models import User, UserSession
from app.db.session import get_db, set_rls_access_level, set_rls_user_id


@dataclass(frozen=True)
class AuthenticatedContext:
    """Gevalideerde gebruikerscontext voor een inkomend HTTP-verzoek."""

    user: User
    session: UserSession
    csrf_token: str


def require_authenticated_user(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedContext:
    """Controleer de sessie-cookie tegen de database en retourneer de gebruiker."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    result = get_active_session(db, raw_token)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="U bent niet ingelogd of uw sessie is verlopen.",
        )
    db_session, user = result
    return AuthenticatedContext(user=user, session=db_session, csrf_token=db_session.csrf_token)


def require_csrf(
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthenticatedContext:
    """Controleer de X-CSRF-Token header voor muterende verzoeken."""
    if not x_csrf_token or not hmac.compare_digest(x_csrf_token, ctx.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ongeldig of ontbrekend CSRF-token.",
        )
    return ctx


def require_min_role(min_role: UserRole) -> Callable[[AuthenticatedContext], AuthenticatedContext]:
    """Dependency factory die een minimaal toegangsniveau afdwingt."""
    required_level = ROLE_ACCESS_LEVEL[min_role]

    def _checker(
        ctx: AuthenticatedContext = Depends(require_authenticated_user),
    ) -> AuthenticatedContext:
        if ctx.user.access_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="U heeft geen toegang tot deze functie.",
            )
        return ctx

    return _checker


def get_rls_db(
    ctx: AuthenticatedContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> Generator[Session, None, None]:
    """Geef een database-sessie terug met PostgreSQL RLS geactiveerd voor deze gebruiker."""
    set_rls_access_level(db, ctx.user.access_level)
    set_rls_user_id(db, ctx.user.id)
    yield db
