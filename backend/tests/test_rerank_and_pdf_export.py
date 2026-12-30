"""Tests voor deterministische 2-staps reranking en RLS-veilige PDF-dossiernotitie export."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import AuditLog, Document, DocumentChunk
from app.db.session import create_admin_engine
from app.retrieval.rerank import rerank_candidates


@dataclass(frozen=True)
class _FakeCandidate:
    label: str
    title: str
    section_title: str | None
    content: str
    document_date: date
    status_note: str | None
    rrf_score: float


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


def test_reranker_prefers_current_doc_and_respects_explicit_historical_year() -> None:
    """Actuele 2026-regeling wint standaard; expliciet 2024 in de vraag keert volgorde om."""
    old_doc = _FakeCandidate(
        label="2024",
        title="Reiskosten- en Thuiswerkregeling 2024",
        section_title="Vergoedingen",
        content="De kilometervergoeding in 2024 is € 0,21 per kilometer.",
        document_date=date(2024, 1, 1),
        status_note="VEROUDERD — vervangen door 2026",
        rrf_score=0.0320,
    )
    new_doc = _FakeCandidate(
        label="2026",
        title="Reiskosten- en Thuiswerkregeling 2026",
        section_title="Vergoedingen",
        content="De kilometervergoeding in 2026 is € 0,23 per kilometer.",
        document_date=date(2026, 1, 1),
        status_note="ACTUEEL",
        rrf_score=0.0315,
    )

    current_order = rerank_candidates(
        "Wat is de actuele reiskostenvergoeding per kilometer?",
        [old_doc, new_doc],
        top_k=2,
    )
    assert [c.label for c in current_order] == ["2026", "2024"]

    hist_order = rerank_candidates(
        "Wat was de reiskostenvergoeding in 2024?",
        [new_doc, old_doc],
        top_k=2,
    )
    assert [c.label for c in hist_order] == ["2024", "2026"]


def test_reranker_boosts_exact_numeric_code_match() -> None:
    """Exacte code/getalmatches zoals PERS-DEMO-0104 en € 227 schuiven naar positie 1."""
    generic = _FakeCandidate(
        label="generic",
        title="Personeelsoverzicht 2026",
        section_title="Algemeen",
        content="Algemeen overzicht van afdelingen en roosters.",
        document_date=date(2026, 5, 1),
        status_note=None,
        rrf_score=0.0300,
    )
    exact = _FakeCandidate(
        label="exact",
        title="Personeelsmutatie PERS-DEMO-0104",
        section_title="Mutatiecode",
        content="Referentie PERS-DEMO-0104 betreft een fictieve aanpassing van € 227.",
        document_date=date(2026, 3, 1),
        status_note=None,
        rrf_score=0.0285,
    )

    ranked = rerank_candidates("PERS-DEMO-0104 € 227", [generic, exact], top_k=2)
    assert ranked[0].label == "exact"


def test_export_pdf_requires_auth_and_csrf(client: TestClient) -> None:
    """Zonder sessie 401; zonder geldige CSRF-header 403."""
    payload = {"question": "Testvraag?", "answer_markdown": "Testantwoord."}
    assert client.post("/api/chat/export-pdf", json=payload).status_code == 401

    _login(client, "intern")
    assert client.post("/api/chat/export-pdf", json=payload).status_code == 403


def test_export_pdf_utf8_xml_escaping_and_rls_filters_partner_citations(
    client: TestClient,
) -> None:
    """PDF bevat geldige UTF-8/XML-geëscapete tekst en weert L3-bronnen voor stagiair (RLS)."""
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
            l1_chunk_id = l1_row[0].id
            l1_title = l1_row[0].title
            l3_chunk_id = l3_row[0].id
            l3_title = l3_row[0].title
    finally:
        admin_engine.dispose()

    csrf = _login(client, "intern")
    unique_marker = "GEHEIM_ANTWOORD_MARKER_XYZ_987"
    resp = client.post(
        "/api/chat/export-pdf",
        headers={"X-CSRF-Token": csrf},
        json={
            "question": "Wat geldt bij correcties < € 1.000 & reiskosten in 2026?",
            "answer_markdown": (
                f"De vergoeding bedraagt **€ 0,23/km** voor medewerkers (< € 1.000 & BTW) [1]. "
                f"Controle: {unique_marker}"
            ),
            "citation_chunk_ids": [str(l1_chunk_id), str(l3_chunk_id)],
            "citation_quotes": {
                str(l1_chunk_id): "Onbelaste reiskostenvergoeding van € 0,23 per kilometer.",
                str(l3_chunk_id): "MAG_NOOIT_IN_PDF_VERSCHIJNEN",
            },
            "outdated_warning_nl": "Let op: verifieer ook de nieuwste regeling.",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/pdf")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.content.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(resp.content))
    assert len(reader.pages) >= 1
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)

    assert "Van der Berg & De Vries Accountants B.V." in extracted
    assert "€ 0,23/km" in extracted
    assert "< € 1.000 & BTW" in extracted
    assert l1_title in extracted
    # Partner-only bron mag NOOIT worden opgenomen in stagiair-PDF
    assert l3_title not in extracted
    assert "MAG_NOOIT_IN_PDF_VERSCHIJNEN" not in extracted

    # Auditlog bevat export_pdf maar NOOIT de antwoordtekst
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            latest_log = db.scalars(
                select(AuditLog)
                .where(AuditLog.action == "export_pdf", AuditLog.username == "intern")
                .order_by(AuditLog.created_at.desc())
                .limit(1)
            ).first()
            assert latest_log is not None
            assert latest_log.status == "exported"
            assert l1_title in latest_log.cited_titles
            assert l3_title not in latest_log.cited_titles
            assert unique_marker not in str(latest_log.cited_titles)
            db.execute(delete(AuditLog).where(AuditLog.id == latest_log.id))
            db.commit()
    finally:
        admin_engine.dispose()
