"""Tests voor gedeelde PostgreSQL rate limiting en RLS-beveiligde PDF-weergave."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.db.session import create_admin_engine
from app.ingestion.storage import get_uploads_dir
from app.security.limits import PostgresSlidingWindowRateLimiter


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return str(res.json()["csrf_token"])


def _make_sample_pdf_bytes(text_line: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 12)
    c.drawString(72, 750, text_line)
    c.showPage()
    c.drawString(72, 750, "Tweede pagina van het testdocument.")
    c.showPage()
    c.save()
    return buf.getvalue()


def test_shared_postgres_rate_limiter_across_instances() -> None:
    """Twee afzonderlijke limiter-instanties (replicas) delen exact dezelfde PG-teller."""
    replica_a = PostgresSlidingWindowRateLimiter(window_seconds=2.0)
    replica_b = PostgresSlidingWindowRateLimiter(window_seconds=2.0)
    bucket = "test:shared_replica_bucket"

    ok1, wait1 = replica_a.check_and_consume(bucket, 2)
    ok2, wait2 = replica_b.check_and_consume(bucket, 2)
    ok3, wait3 = replica_a.check_and_consume(bucket, 2)

    assert (ok1, wait1) == (True, 0)
    assert (ok2, wait2) == (True, 0)
    assert ok3 is False
    assert wait3 >= 1

    # Na verstrijken van het tijdvenster wordt de teller automatisch vrijgegeven.
    time.sleep(2.15)
    ok4, wait4 = replica_b.check_and_consume(bucket, 2)
    assert (ok4, wait4) == (True, 0)


def test_rate_limit_preserves_caller_rls_context(client: TestClient) -> None:
    """Een rate-limit check mag nooit het transactie-lokale RLS-niveau van een intern breken."""
    csrf = _login(client, "intern", "Demo-Stagiair-2026!")

    search_res = client.post(
        "/api/retrieval/search",
        json={"query": "salarisschalen 2026", "mode": "hybrid", "top_k": 5},
        headers={"X-CSRF-Token": csrf},
    )
    assert search_res.status_code == 200, search_res.text
    for item in search_res.json()["results"]:
        assert item["access_level"] <= 1


def test_demo_pdf_file_and_page_png_endpoints_with_rls(client: TestClient) -> None:
    """Partner ziet originele PDF + PNG-pagina's; intern krijgt strikt 404 (RLS)."""
    engine = create_admin_engine()
    try:
        with Session(engine) as db:
            pdf_doc = db.execute(
                select(Document).where(
                    Document.slug == "sal-01-salarisschalen-2026",
                    Document.file_type == "pdf",
                )
            ).scalar_one()
            pdf_chunk = db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == pdf_doc.id)
                .order_by(DocumentChunk.chunk_index.asc())
            ).scalars().first()
            assert pdf_chunk is not None

            md_doc = db.execute(
                select(Document).where(Document.file_type == "md")
            ).scalars().first()
            assert md_doc is not None
            md_chunk = db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == md_doc.id)
                .order_by(DocumentChunk.chunk_index.asc())
            ).scalars().first()
            assert md_chunk is not None

            pdf_doc_id = pdf_doc.id
            pdf_chunk_id = pdf_chunk.id
            md_chunk_id = md_chunk.id
    finally:
        engine.dispose()

    # Partner mag de L3-PDF en alle PNG-pagina's bekijken.
    _login(client, "partner", "Demo-Partner-2026!")

    chunk_res = client.get(f"/api/chunks/{pdf_chunk_id}")
    assert chunk_res.status_code == 200, chunk_res.text
    chunk_data = chunk_res.json()
    assert chunk_data["has_pdf_preview"] is True
    assert chunk_data["pdf_page_count"] >= 1

    md_chunk_res = client.get(f"/api/chunks/{md_chunk_id}")
    assert md_chunk_res.status_code == 200, md_chunk_res.text
    assert md_chunk_res.json()["has_pdf_preview"] is False

    file_res = client.get(f"/api/documents/{pdf_doc_id}/file")
    assert file_res.status_code == 200
    assert file_res.headers["content-type"].startswith("application/pdf")
    assert file_res.content.startswith(b"%PDF")
    assert "nosniff" in file_res.headers.get("x-content-type-options", "").lower()

    png_res = client.get(f"/api/documents/{pdf_doc_id}/pages/1.png")
    assert png_res.status_code == 200
    assert png_res.headers["content-type"] == "image/png"
    assert png_res.content.startswith(b"\x89PNG")
    assert int(png_res.headers["x-pdf-page-count"]) >= 1

    bad_page = client.get(f"/api/documents/{pdf_doc_id}/pages/99.png")
    assert bad_page.status_code == 404

    # Intern mag het bestaan noch de inhoud van een L3-partner-PDF opvragen.
    client.cookies.clear()
    _login(client, "intern", "Demo-Stagiair-2026!")
    assert client.get(f"/api/documents/{pdf_doc_id}/file").status_code == 404
    assert client.get(f"/api/documents/{pdf_doc_id}/pages/1.png").status_code == 404


def test_uploaded_pdf_persisted_for_preview_and_purged_on_delete(client: TestClient) -> None:
    """Een geüploade PDF wordt onder UUID opgeslagen voor preview en gewist bij delete."""
    csrf = _login(client, "partner", "Demo-Partner-2026!")
    unique_marker = f"PreviewTest-{time.time_ns()}"
    pdf_bytes = _make_sample_pdf_bytes(f"Demo preview upload {unique_marker}")

    upload_res = client.post(
        "/api/documents/upload",
        data={
            "title": f"Preview Upload {unique_marker}",
            "category": "algemeen",
            "document_date": "2026-12-30",
            "access_level": "3",
        },
        files={"file": ("preview-test.pdf", pdf_bytes, "application/pdf")},
        headers={"X-CSRF-Token": csrf},
    )
    assert upload_res.status_code == 201, upload_res.text
    doc_id = upload_res.json()["id"]
    stored_path = get_uploads_dir() / f"{doc_id}.pdf"
    assert stored_path.exists()

    try:
        file_res = client.get(f"/api/documents/{doc_id}/file")
        assert file_res.status_code == 200
        assert file_res.content.startswith(b"%PDF")

        page2_res = client.get(f"/api/documents/{doc_id}/pages/2.png")
        assert page2_res.status_code == 200
        assert page2_res.content.startswith(b"\x89PNG")
        assert page2_res.headers["x-pdf-page-count"] == "2"
    finally:
        del_res = client.delete(
            f"/api/documents/{doc_id}",
            headers={"X-CSRF-Token": csrf},
        )
        assert del_res.status_code == 200, del_res.text

    assert not stored_path.exists()
