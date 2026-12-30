"""Tests voor server-side sessies, Argon2-login, CSRF-validatie en verloop."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.sessions import hash_session_token
from app.config import get_settings
from app.db.models import UserSession
from app.db.session import create_admin_engine


@pytest.mark.parametrize(
    ("username", "env_attr", "expected_role", "expected_level"),
    [
        ("intern", "demo_intern_password", "intern", 1),
        ("accountant", "demo_accountant_password", "accountant", 2),
        ("partner", "demo_partner_password", "partner", 3),
    ],
)
def test_login_creates_hashed_db_session_and_httponly_cookie(
    client: TestClient,
    username: str,
    env_attr: str,
    expected_role: str,
    expected_level: int,
) -> None:
    """Login zet HttpOnly/SameSite=Lax cookie en slaat alleen de SHA-256-hash op."""
    settings = get_settings()
    password = getattr(settings, env_attr).get_secret_value()

    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["username"] == username
    assert data["user"]["role"] == expected_role
    assert data["user"]["access_level"] == expected_level
    assert len(data["csrf_token"]) >= 32

    set_cookie = response.headers.get("set-cookie", "").lower()
    assert f"{settings.session_cookie_name}=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    raw_cookie = response.cookies.get(settings.session_cookie_name)
    assert raw_cookie is not None
    expected_hash = hash_session_token(raw_cookie)

    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            # Ruwe cookie-waarde mag NOOIT in de database staan
            raw_match = db.execute(
                select(UserSession).where(UserSession.session_token_hash == raw_cookie)
            ).scalar_one_or_none()
            assert raw_match is None

            stored = db.execute(
                select(UserSession).where(UserSession.session_token_hash == expected_hash)
            ).scalar_one_or_none()
            assert stored is not None
            assert len(stored.session_token_hash) == 64
            assert stored.revoked_at is None
            db.execute(delete(UserSession).where(UserSession.id == stored.id))
            db.commit()
    finally:
        admin_engine.dispose()


def test_wrong_password_and_unknown_user_return_401_dutch(client: TestClient) -> None:
    """Onjuist wachtwoord en onbekende gebruiker geven identieke Nederlandse 401-fout."""
    r1 = client.post("/api/auth/login", json={"username": "intern", "password": "fout"})
    r2 = client.post("/api/auth/login", json={"username": "bestaatniet", "password": "fout"})
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r1.json()["detail"] == "Ongeldige gebruikersnaam of wachtwoord."
    assert r2.json()["detail"] == "Ongeldige gebruikersnaam of wachtwoord."


def test_logout_enforces_csrf_and_revokes_session(client: TestClient) -> None:
    """Uitloggen zonder geldig CSRF-token geeft 403; met token wordt sessie ingetrokken."""
    settings = get_settings()
    pw = settings.demo_intern_password.get_secret_value()
    login_resp = client.post("/api/auth/login", json={"username": "intern", "password": pw})
    assert login_resp.status_code == 200
    csrf_token = login_resp.json()["csrf_token"]
    raw_cookie = login_resp.cookies.get(settings.session_cookie_name)
    assert raw_cookie is not None

    # Controleer dat /api/auth/me werkt
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["username"] == "intern"

    # Zonder CSRF-header -> 403
    no_csrf = client.post("/api/auth/logout")
    assert no_csrf.status_code == 403

    # Met verkeerde CSRF-header -> 403
    bad_csrf = client.post("/api/auth/logout", headers={"X-CSRF-Token": "verkeerd"})
    assert bad_csrf.status_code == 403

    # Met juiste CSRF-header -> 200
    ok_logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert ok_logout.status_code == 200
    assert ok_logout.json()["detail"] == "U bent uitgelogd."

    # Oude cookie is direct ongeldig geworden in de database
    after_logout = client.get(
        "/api/auth/me",
        cookies={settings.session_cookie_name: raw_cookie},
    )
    assert after_logout.status_code == 401

    # Opruimen
    token_hash = hash_session_token(raw_cookie)
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            db.execute(delete(UserSession).where(UserSession.session_token_hash == token_hash))
            db.commit()
    finally:
        admin_engine.dispose()


def test_expired_session_is_rejected(client: TestClient) -> None:
    """Een verlopen sessie in PostgreSQL wordt geweigerd met HTTP 401."""
    settings = get_settings()
    pw = settings.demo_accountant_password.get_secret_value()
    login_resp = client.post("/api/auth/login", json={"username": "accountant", "password": pw})
    assert login_resp.status_code == 200
    raw_cookie = login_resp.cookies.get(settings.session_cookie_name)
    assert raw_cookie is not None
    token_hash = hash_session_token(raw_cookie)

    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            sess = db.execute(
                select(UserSession).where(UserSession.session_token_hash == token_hash)
            ).scalar_one()
            sess.expires_at = datetime.now(UTC) - timedelta(minutes=5)
            db.commit()

        expired_resp = client.get("/api/auth/me")
        assert expired_resp.status_code == 401

        with Session(admin_engine) as db:
            db.execute(delete(UserSession).where(UserSession.session_token_hash == token_hash))
            db.commit()
    finally:
        admin_engine.dispose()
