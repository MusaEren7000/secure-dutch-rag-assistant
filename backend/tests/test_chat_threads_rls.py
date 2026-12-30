"""Tests voor server-side chatgeschiedenis met per-user PostgreSQL FORCE RLS."""

from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ChatMessage, ChatThread, User
from app.db.session import create_admin_engine, get_runtime_engine, set_rls_user_id


def _login(client: TestClient, username: str) -> tuple[str, uuid.UUID]:
    settings = get_settings()
    pw_map = {
        "intern": settings.demo_intern_password.get_secret_value(),
        "accountant": settings.demo_accountant_password.get_secret_value(),
        "partner": settings.demo_partner_password.get_secret_value(),
    }
    resp = client.post(
        "/api/auth/login",
        json={"username": username, "password": pw_map[username]},
    )
    assert resp.status_code == 200
    body = resp.json()
    return str(body["csrf_token"]), uuid.UUID(str(body["user"]["id"]))


@pytest.fixture()
def cleanup_thread_ids() -> Generator[list[uuid.UUID], None, None]:
    ids: list[uuid.UUID] = []
    try:
        yield ids
    finally:
        if ids:
            admin_engine = create_admin_engine()
            try:
                with Session(admin_engine) as db:
                    db.execute(delete(ChatThread).where(ChatThread.id.in_(ids)))
                    db.commit()
            finally:
                admin_engine.dispose()


def test_threads_rls_fail_closed_and_cross_user_blocked(
    cleanup_thread_ids: list[uuid.UUID],
) -> None:
    """Zonder app.current_user_id geeft rag_app 0 rijen; andere user mag niets zien/schrijven."""
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            intern = db.scalars(select(User).where(User.username == "intern")).one()
            partner = db.scalars(select(User).where(User.username == "partner")).one()
            intern_id = intern.id
            partner_id = partner.id
            thread_id = uuid.uuid4()
            msg_id = uuid.uuid4()
            cleanup_thread_ids.append(thread_id)
            db.add(
                ChatThread(
                    id=thread_id,
                    user_id=intern_id,
                    title="Privé intern gesprek",
                    pinned=False,
                )
            )
            db.add(
                ChatMessage(
                    id=msg_id,
                    thread_id=thread_id,
                    user_id=intern_id,
                    kind="retrieval",
                    question="Wat is de reiskostenvergoeding?",
                    payload_json={},
                )
            )
            db.commit()
    finally:
        admin_engine.dispose()

    runtime_engine = get_runtime_engine()

    # 1. Fail-closed: zonder GUC retourneert PostgreSQL 0 rijen
    with Session(runtime_engine) as db:
        t_rows = db.execute(
            text("SELECT id FROM chat_threads WHERE id = :tid"), {"tid": thread_id}
        ).all()
        m_rows = db.execute(
            text("SELECT id FROM chat_messages WHERE id = :mid"), {"mid": msg_id}
        ).all()
        assert t_rows == []
        assert m_rows == []

    # 2. Partner ziet intern's thread en berichten NIET via RLS
    with Session(runtime_engine) as db:
        set_rls_user_id(db, partner_id)
        t_rows = db.execute(
            text("SELECT id FROM chat_threads WHERE id = :tid"), {"tid": thread_id}
        ).all()
        m_rows = db.execute(
            text("SELECT id FROM chat_messages WHERE id = :mid"), {"mid": msg_id}
        ).all()
        assert t_rows == []
        assert m_rows == []

        # 3. Partner mag ook geen rij invoegen op naam van intern (WITH CHECK)
        with pytest.raises(ProgrammingError):
            db.execute(
                text(
                    "INSERT INTO chat_threads (id, user_id, title, pinned) "
                    "VALUES (:id, :uid, :title, false)"
                ),
                {"id": uuid.uuid4(), "uid": intern_id, "title": "Spoof poging"},
            )
            db.flush()
        db.rollback()

    # 4. Intern ziet zijn eigen thread en bericht WEL
    with Session(runtime_engine) as db:
        set_rls_user_id(db, intern_id)
        t_rows = db.execute(
            text("SELECT id FROM chat_threads WHERE id = :tid"), {"tid": thread_id}
        ).all()
        m_rows = db.execute(
            text("SELECT id FROM chat_messages WHERE id = :mid"), {"mid": msg_id}
        ).all()
        assert [r[0] for r in t_rows] == [thread_id]
        assert [r[0] for r in m_rows] == [msg_id]


def test_threads_api_requires_auth_and_csrf(client: TestClient) -> None:
    """Niet-ingelogde verzoeken krijgen 401; mutaties zonder CSRF krijgen 403."""
    assert client.get("/api/threads").status_code == 401
    assert client.post("/api/threads", json={"title": "Test"}).status_code == 401

    csrf, _ = _login(client, "intern")
    assert client.post("/api/threads", json={"title": "Zonder CSRF"}).status_code == 403
    assert (
        client.patch(
            f"/api/threads/{uuid.uuid4()}",
            json={"pinned": True},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/threads/{uuid.uuid4()}",
            headers={"X-CSRF-Token": "verkeerd"},
        ).status_code
        == 403
    )
    assert client.get("/api/threads", headers={"X-CSRF-Token": csrf}).status_code == 200


def test_threads_crud_lifecycle_and_partner_isolation(
    client: TestClient,
    cleanup_thread_ids: list[uuid.UUID],
) -> None:
    """Volledige CRUD voor intern, strikte isolatie tegen partner, en cascade delete."""
    intern_csrf, _ = _login(client, "intern")
    headers_intern = {"X-CSRF-Token": intern_csrf}

    thread_id = uuid.uuid4()
    msg1_id = uuid.uuid4()
    cleanup_thread_ids.append(thread_id)

    create_resp = client.post(
        "/api/threads",
        headers=headers_intern,
        json={
            "id": str(thread_id),
            "title": "  Reiskosten   2026  ",
            "initial_message": {
                "id": str(msg1_id),
                "kind": "rag",
                "question": "Wat is de reiskostenvergoeding in 2026?",
                "payload_json": {
                    "error": "Tijdelijk",
                    "progressStep": "niet-opslaan",
                },
            },
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["id"] == str(thread_id)
    assert created["title"] == "Reiskosten 2026"
    assert created["pinned"] is False
    assert len(created["messages"]) == 1
    assert created["messages"][0]["id"] == str(msg1_id)
    assert "progressStep" not in created["messages"][0]["payload_json"]
    assert created["messages"][0]["payload_json"]["error"] == "Tijdelijk"

    # Bericht toevoegen en payload bijwerken
    msg2_id = uuid.uuid4()
    append_resp = client.post(
        f"/api/threads/{thread_id}/messages",
        headers=headers_intern,
        json={
            "id": str(msg2_id),
            "kind": "retrieval",
            "question": "En thuiswerkvergoeding?",
            "payload_json": {},
        },
    )
    assert append_resp.status_code == 201
    patch_msg_resp = client.patch(
        f"/api/threads/{thread_id}/messages/{msg2_id}",
        headers=headers_intern,
        json={
            "payload_json": {
                "feedbackRating": "helpful",
                "feedbackReason": None,
                "extraUnknownField": "ignored",
            }
        },
    )
    assert patch_msg_resp.status_code == 200
    assert patch_msg_resp.json()["payload_json"] == {
        "feedbackRating": "helpful",
        "feedbackReason": None,
    }

    # Hernoemen + vastzetten
    patch_thread_resp = client.patch(
        f"/api/threads/{thread_id}",
        headers=headers_intern,
        json={"title": "Controle reiskosten 2026", "pinned": True},
    )
    assert patch_thread_resp.status_code == 200
    patched = patch_thread_resp.json()
    assert patched["title"] == "Controle reiskosten 2026"
    assert patched["pinned"] is True
    assert len(patched["messages"]) == 2

    # Lege titel wordt geweigerd
    assert (
        client.patch(
            f"/api/threads/{thread_id}",
            headers=headers_intern,
            json={"title": "   "},
        ).status_code
        == 422
    )

    # Partner mag de thread van intern op geen enkele manier zien of wijzigen
    partner_csrf, _ = _login(client, "partner")
    headers_partner = {"X-CSRF-Token": partner_csrf}

    partner_list = client.get("/api/threads")
    assert partner_list.status_code == 200
    assert all(t["id"] != str(thread_id) for t in partner_list.json())

    assert (
        client.patch(
            f"/api/threads/{thread_id}",
            headers=headers_partner,
            json={"title": "Gekaapt"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/threads/{thread_id}/messages",
            headers=headers_partner,
            json={"kind": "rag", "question": "Injectie", "payload_json": {}},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/threads/{thread_id}/messages/{msg1_id}",
            headers=headers_partner,
            json={"payload_json": {"error": "overschreven"}},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/threads/{thread_id}",
            headers=headers_partner,
        ).status_code
        == 404
    )

    # Intern kan zijn thread nog steeds zien en vervolgens verwijderen (cascade)
    intern_csrf_2, _ = _login(client, "intern")
    headers_intern_2 = {"X-CSRF-Token": intern_csrf_2}

    intern_list = client.get("/api/threads")
    assert intern_list.status_code == 200
    found = [t for t in intern_list.json() if t["id"] == str(thread_id)]
    assert len(found) == 1
    assert found[0]["title"] == "Controle reiskosten 2026"
    assert found[0]["pinned"] is True
    assert len(found[0]["messages"]) == 2

    del_resp = client.delete(f"/api/threads/{thread_id}", headers=headers_intern_2)
    assert del_resp.status_code == 200
    assert client.delete(f"/api/threads/{thread_id}", headers=headers_intern_2).status_code == 404
