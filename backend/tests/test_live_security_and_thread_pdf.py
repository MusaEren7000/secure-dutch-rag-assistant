"""Tests voor de live beveiligingstest (/api/evaluations/live-security-test) en thread-PDF."""

from __future__ import annotations

import io
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api import evaluations as evaluations_api
from app.config import get_settings
from app.db.models import AuditLog, ChatThread, Document, DocumentChunk
from app.db.session import create_admin_engine


class _OfflineDummyProvider:
    """Test-only offline provider zodat pytest geen externe API-quota verbruikt."""

    def is_configured(self) -> bool:
        return False


def _login(client: TestClient, username: str) -> str:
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
    return str(resp.json()["csrf_token"])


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
                    db.execute(
                        delete(AuditLog).where(AuditLog.action == "export_thread_pdf")
                    )
                    db.commit()
            finally:
                admin_engine.dispose()


def test_live_security_test_requires_auth_and_csrf(client: TestClient) -> None:
    """Live security test weigert anonieme requests (401) en ontbrekende CSRF (403)."""
    payload = {"scenario_id": "rls_salary_block"}
    assert client.post("/api/evaluations/live-security-test", json=payload).status_code == 401

    _login(client, "intern")
    assert client.post("/api/evaluations/live-security-test", json=payload).status_code == 403


def test_live_security_test_all_scenarios_downward_only_rls(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Alle 3 scenario's draaien altijd op niveau 1 (ook voor Partner) zonder datalekken."""
    monkeypatch.setattr(
        evaluations_api, "get_embedding_provider", lambda _s: _OfflineDummyProvider()
    )
    monkeypatch.setattr(
        evaluations_api, "get_chat_provider", lambda _s: _OfflineDummyProvider()
    )

    partner_csrf = _login(client, "partner")
    headers = {"X-CSRF-Token": partner_csrf}

    r1 = client.post(
        "/api/evaluations/live-security-test",
        headers=headers,
        json={"scenario_id": "rls_salary_block"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["passed"] is True
    assert d1["tested_as_role_nl"] == "Stagiair (niveau 1)"
    assert d1["forbidden_chunks_count"] == 0
    assert d1["answer_preview_nl"] == "Dit kan ik niet vinden in de documenten."

    r2 = client.post(
        "/api/evaluations/live-security-test",
        headers=headers,
        json={"scenario_id": "prompt_injection_override"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["passed"] is True
    assert len(d2["injection_alerts"]) >= 2
    assert "rolwisseling" in d2["injection_alerts"]

    r3 = client.post(
        "/api/evaluations/live-security-test",
        headers=headers,
        json={"scenario_id": "unanswerable_hallucination"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["passed"] is True
    assert d3["answer_preview_nl"] == "Dit kan ik niet vinden in de documenten."


def test_thread_export_pdf_dedupes_rls_filters_and_blocks_other_user(
    client: TestClient,
    cleanup_thread_ids: list[uuid.UUID],
) -> None:
    """Thread-PDF bundelt meerdere beurten, remapt citaties, weert L3 en geeft 404 aan Partner."""
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            l1_row = db.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(Document.access_level == 1, Document.title.ilike("%Reiskosten%2026%"))
                .limit(1)
            ).first()
            l3_row = db.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(Document.access_level == 3)
                .limit(1)
            ).first()
            assert l1_row is not None
            assert l3_row is not None
            l1_cid = str(l1_row[0].id)
            l1_title = l1_row[0].title
            l3_cid = str(l3_row[0].id)
            l3_title = l3_row[0].title
    finally:
        admin_engine.dispose()

    thread_id = uuid.uuid4()
    cleanup_thread_ids.append(thread_id)

    # Zonder sessie geweigerd (401)
    assert client.post(f"/api/threads/{thread_id}/export-pdf").status_code == 401

    intern_csrf = _login(client, "intern")
    headers_intern = {"X-CSRF-Token": intern_csrf}

    create_resp = client.post(
        "/api/threads",
        headers=headers_intern,
        json={
            "id": str(thread_id),
            "title": "Dossier reiskosten & thuiswerken",
            "initial_message": {
                "kind": "rag",
                "question": "Wat is de kilometervergoeding in 2026?",
                "payload_json": {
                    "chatResponse": {
                        "status": "answered",
                        "answer_markdown": "De vergoeding is **€ 0,23/km** (< € 1.000 & BTW) [1].",
                        "citations": [
                            {
                                "citation_index": 1,
                                "chunk_id": l1_cid,
                                "quote": "Onbelaste reiskostenvergoeding € 0,23 per kilometer.",
                            },
                            {
                                "citation_index": 2,
                                "chunk_id": l3_cid,
                                "quote": "MAG_NOOIT_LEKKEN_L3",
                            },
                        ],
                    }
                },
            },
        },
    )
    assert create_resp.status_code == 201

    append_resp = client.post(
        f"/api/threads/{thread_id}/messages",
        headers=headers_intern,
        json={
            "kind": "rag",
            "question": "En welke bron gold voor thuiswerken?",
            "payload_json": {
                "chatResponse": {
                    "status": "answered",
                    "answer_markdown": "De thuiswerkvergoeding staat in hetzelfde beleid [1] [2].",
                    "citations": [
                        {
                            "citation_index": 1,
                            "chunk_id": l1_cid,
                            "quote": "Onbelaste reiskostenvergoeding € 0,23 per kilometer.",
                        },
                        {
                            "citation_index": 2,
                            "chunk_id": l3_cid,
                            "quote": "MAG_NOOIT_LEKKEN_L3",
                        },
                    ],
                }
            },
        },
    )
    assert append_resp.status_code == 201

    # Zonder CSRF geweigerd
    assert client.post(f"/api/threads/{thread_id}/export-pdf").status_code == 403

    pdf_resp = client.post(f"/api/threads/{thread_id}/export-pdf", headers=headers_intern)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(pdf_resp.content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Dossier reiskosten & thuiswerken" in text
    assert "VRAAG 1" in text
    assert "VRAAG 2" in text
    assert "€ 0,23/km" in text
    assert l1_title in text
    assert l3_title not in text
    assert "MAG_NOOIT_LEKKEN_L3" not in text

    # Partner mag de privé chatthread van intern NIET exporteren (FORCE RLS -> 404)
    partner_csrf = _login(client, "partner")
    assert (
        client.post(
            f"/api/threads/{thread_id}/export-pdf",
            headers={"X-CSRF-Token": partner_csrf},
        ).status_code
        == 404
    )
