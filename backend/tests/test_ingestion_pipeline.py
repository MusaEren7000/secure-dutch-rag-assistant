"""Tests voor uploadbeveiliging, parsing, chunking en privilege-escalatiepreventie."""

from __future__ import annotations

import io
import logging
import uuid
import zipfile
from collections.abc import Generator
from datetime import date

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Document
from app.db.session import create_admin_engine
from app.ingestion.demo_corpus import DemoDocSpec, DemoSection, render_pdf


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["csrf_token"])


def _make_minimal_docx(*, add_macro: bool = False, xxe_xml: bool = False) -> bytes:
    doc = DocxDocument()
    doc.add_heading("Hoofdstuk 1: Testsectie", level=1)
    doc.add_paragraph("Dit is een fictief testdocument met € 1.250,00 en café.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Post"
    table.cell(0, 1).text = "Bedrag"
    table.cell(1, 0).text = "Advies"
    table.cell(1, 1).text = "€ 1.250,00"
    buf = io.BytesIO()
    doc.save(buf)

    if not add_macro and not xxe_xml:
        return buf.getvalue()

    rebuilt = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(buf.getvalue()), "r") as zin,
        zipfile.ZipFile(rebuilt, "w", compression=zipfile.ZIP_DEFLATED) as zout,
    ):
        for item in zin.infolist():
            content = zin.read(item.filename)
            if xxe_xml and item.filename == "word/document.xml":
                content = b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>' + content
            zout.writestr(item, content)
        if add_macro:
            zout.writestr("word/vbaProject.bin", b"fake-macro-binary")
    return rebuilt.getvalue()


def _make_zip_bomb_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("[Content_Types].xml", "<Types></Types>")
        zout.writestr("word/document.xml", "<w:document></w:document>")
        # 31 MB nullen comprimeert naar slechts ~30 KB maar triggert de 30 MB limiet.
        zout.writestr("word/padding.bin", b"\x00" * (31 * 1024 * 1024))
    return buf.getvalue()


@pytest.fixture()
def cleanup_docs() -> Generator[list[uuid.UUID], None, None]:
    created_ids: list[uuid.UUID] = []
    yield created_ids
    if created_ids:
        admin_engine = create_admin_engine()
        try:
            with Session(admin_engine) as db:
                db.execute(delete(Document).where(Document.id.in_(created_ids)))
                db.commit()
        finally:
            admin_engine.dispose()


def test_valid_pdf_docx_md_uploads_preserve_metadata_and_no_content_in_logs(
    client: TestClient,
    cleanup_docs: list[uuid.UUID],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Geldige PDF, DOCX en MD uploads werken, behouden metadata en loggen geen tekst."""
    settings = get_settings()
    csrf = _login(client, "accountant", settings.demo_accountant_password.get_secret_value())
    headers = {"X-CSRF-Token": csrf}

    secret_marker = f"GEHEIME_TESTINHOUD_{uuid.uuid4().hex}"
    caplog.set_level(logging.INFO)

    # 1. Multi-page PDF
    pdf_spec = DemoDocSpec(
        slug="pytest-upload",
        title="Upload Test PDF",
        file_type="pdf",
        category="btw",
        document_date=date(2026, 7, 1),
        access_level=2,
        sections=(
            DemoSection(
                heading="Pagina Een",
                paragraphs=(f"Inhoud met € 450,00 en {secret_marker}.",),
            ),
            DemoSection(
                heading="Pagina Twee",
                paragraphs=("Tweede pagina met belastingregels en trema's: financiële.",),
                page_break_before=True,
            ),
        ),
    )
    pdf_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        data={
            "title": "Upload Test PDF",
            "category": "btw",
            "document_date": "2026-07-01",
            "access_level": "2",
        },
        files={"file": ("test.pdf", render_pdf(pdf_spec), "application/pdf")},
    )
    assert pdf_resp.status_code == 201
    pdf_id = uuid.UUID(pdf_resp.json()["id"])
    cleanup_docs.append(pdf_id)
    assert pdf_resp.json()["chunk_count"] >= 2

    pdf_detail = client.get(f"/api/documents/{pdf_id}").json()
    page_numbers = {c["page_number"] for c in pdf_detail["chunks"]}
    assert page_numbers == {1, 2}

    # 2. DOCX met kop en tabel
    docx_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        data={
            "title": "Upload Test DOCX",
            "category": "hr",
            "document_date": "2026-07-02",
            "access_level": "2",
        },
        files={
            "file": (
                "test.docx",
                _make_minimal_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_resp.status_code == 201
    docx_id = uuid.UUID(docx_resp.json()["id"])
    cleanup_docs.append(docx_id)
    docx_detail = client.get(f"/api/documents/{docx_id}").json()
    assert docx_detail["chunks"][0]["section_title"] == "Hoofdstuk 1: Testsectie"

    # 3. Markdown met sectie
    md_bytes = f"# Sectie Alpha\n\nTekst over BTW-verlegging en {secret_marker}.\n".encode()
    md_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        data={
            "title": "Upload Test MD",
            "category": "notulen",
            "document_date": "2026-07-03",
            "access_level": "1",
        },
        files={"file": ("test.md", md_bytes, "text/markdown")},
    )
    assert md_resp.status_code == 201
    md_id = uuid.UUID(md_resp.json()["id"])
    cleanup_docs.append(md_id)
    md_detail = client.get(f"/api/documents/{md_id}").json()
    assert md_detail["chunks"][0]["section_title"] == "Sectie Alpha"

    # Controleer dat de documentinhoud NIET in logs terechtkwam
    assert secret_marker not in caplog.text


def test_upload_requires_csrf_and_blocks_privilege_escalation(client: TestClient) -> None:
    """Upload zonder CSRF geeft 403; stagiair kan geen niveau-3 document uploaden."""
    settings = get_settings()
    csrf = _login(client, "intern", settings.demo_intern_password.get_secret_value())
    md_bytes = b"# Test\n\nKorte tekst.\n"

    # Zonder CSRF
    no_csrf = client.post(
        "/api/documents/upload",
        data={"document_date": "2026-07-01", "access_level": "1", "category": "hr"},
        files={"file": ("a.md", md_bytes, "text/markdown")},
    )
    assert no_csrf.status_code == 403

    # Hoger toegangsniveau dan eigen rol (intern=1 probeert 3)
    escalation = client.post(
        "/api/documents/upload",
        headers={"X-CSRF-Token": csrf},
        data={"document_date": "2026-07-01", "access_level": "3", "category": "salarissen"},
        files={"file": ("b.md", md_bytes, "text/markdown")},
    )
    assert escalation.status_code == 403
    assert "hoger toegangsniveau" in escalation.json()["detail"]


@pytest.mark.parametrize(
    ("filename", "payload", "expected_status"),
    [
        ("script.exe", b"MZ\x90\x00fake", 400),
        ("fake.pdf", b"dit is geen echte pdf", 400),
        ("active.pdf", b"%PDF-1.4\n1 0 obj << /JS (app.alert(1)) >> endobj\n%%EOF", 400),
        ("fake.docx", b"geen zip archief", 400),
        ("macro.docx", _make_minimal_docx(add_macro=True), 400),
        ("xxe.docx", _make_minimal_docx(xxe_xml=True), 400),
        ("bomb.docx", _make_zip_bomb_docx(), 400),
        ("binary.md", b"%PDF-1.7\nspoofed markdown", 400),
        ("empty.md", b"", 400),
    ],
)
def test_malicious_or_invalid_uploads_are_rejected(
    client: TestClient,
    filename: str,
    payload: bytes,
    expected_status: int,
) -> None:
    """Ongeldige extensies, gespoofte magic bytes, macro's, XXE en ZIP-bommen worden geweigerd."""
    settings = get_settings()
    csrf = _login(client, "partner", settings.demo_partner_password.get_secret_value())
    resp = client.post(
        "/api/documents/upload",
        headers={"X-CSRF-Token": csrf},
        data={"document_date": "2026-07-01", "access_level": "1", "category": "hr"},
        files={"file": (filename, payload, "application/octet-stream")},
    )
    assert resp.status_code == expected_status


def test_oversized_upload_returns_413(client: TestClient) -> None:
    """Bestanden boven MAX_UPLOAD_SIZE_MB worden direct afgebroken met HTTP 413."""
    settings = get_settings()
    csrf = _login(client, "partner", settings.demo_partner_password.get_secret_value())

    oversized = b"A" * (settings.max_upload_size_mb * 1024 * 1024 + 1024)
    resp = client.post(
        "/api/documents/upload",
        headers={"X-CSRF-Token": csrf},
        data={"document_date": "2026-07-01", "access_level": "1", "category": "hr"},
        files={"file": ("te-groot.md", oversized, "text/markdown")},
    )
    assert resp.status_code == 413
    assert "te groot" in resp.json()["detail"].lower()
