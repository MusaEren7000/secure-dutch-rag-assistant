"""Idempotente seed van de drie fictieve demo-gebruikers."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, verify_password
from app.config import ROLE_ACCESS_LEVEL, Settings, UserRole, get_settings
from app.db.models import User
from app.db.session import create_admin_engine

logger = logging.getLogger(__name__)


def _demo_accounts(settings: Settings) -> list[tuple[str, str, UserRole, str]]:
    return [
        (
            "intern",
            "Sanne Jansen (Stagiair)",
            UserRole.INTERN,
            settings.demo_intern_password.get_secret_value(),
        ),
        (
            "accountant",
            "Daan Vermeulen (Accountant)",
            UserRole.ACCOUNTANT,
            settings.demo_accountant_password.get_secret_value(),
        ),
        (
            "partner",
            "Mr. Karin van der Berg (Partner)",
            UserRole.PARTNER,
            settings.demo_partner_password.get_secret_value(),
        ),
    ]


def seed_demo_users(settings: Settings | None = None) -> int:
    """Maak de drie demo-gebruikers aan als ze nog niet bestaan.

    Retourneert het aantal nieuw aangemaakte gebruikers.
    """
    cfg = settings or get_settings()
    engine = create_admin_engine()
    created = 0
    try:
        with Session(engine) as session:
            for username, display_name, role, plain_password in _demo_accounts(cfg):
                existing = session.execute(
                    select(User).where(User.username == username)
                ).scalar_one_or_none()
                access_level = ROLE_ACCESS_LEVEL[role]
                if existing is None:
                    session.add(
                        User(
                            username=username,
                            display_name=display_name,
                            role=role.value,
                            access_level=access_level,
                            password_hash=hash_password(plain_password),
                            is_active=True,
                        )
                    )
                    created += 1
                    logger.info("Demo-gebruiker aangemaakt: %s (niveau %d)", username, access_level)
                else:
                    changed = False
                    if existing.display_name != display_name:
                        existing.display_name = display_name
                        changed = True
                    if existing.role != role.value or existing.access_level != access_level:
                        existing.role = role.value
                        existing.access_level = access_level
                        changed = True
                    if not verify_password(plain_password, existing.password_hash):
                        existing.password_hash = hash_password(plain_password)
                        changed = True
                    if not existing.is_active:
                        existing.is_active = True
                        changed = True
                    if changed:
                        logger.info("Demo-gebruiker bijgewerkt: %s", username)
            session.commit()
    finally:
        engine.dispose()
    return created
