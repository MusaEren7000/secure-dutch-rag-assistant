"""Tests voor Partner CSV-auditexport, documentversievergelijking (RLS) en offline NL OCR."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import AuditLog, Document
from app.db.session import create_admin_engine
from app.ingestion.ocr import is_ocr_available
from app.ingestion.parsers import parse_pdf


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


def test_audit_csv_export_rbac_utf8_bom_and_formula_neutralization(client: TestClient) -> None:
    """Alleen partners mogen CSV exporteren; formules (=, +, -, @) worden geneutraliseerd."""
    assert client.get("/api/audit/export.csv").status_code == 401

    _login(client, "intern")
    assert client.get("/api/audit/export.csv").status_code == 403

    _login(client, "accountant")
    assert client.get("/api/audit/export.csv").status_code == 403

    admin_engine = create_admin_engine()
    created_id = None
    try:
        with Session(admin_engine) as db:
            row = AuditLog(
                username="=SUM(A1:A2)",
                role="intern",
                action="chat",
                status="answered",
                search_mode="hybrid",
                citation_count=1,
                cited_titles=["@HYPERLINK(evil)"],
                injection_alerts_count=0,
            )
            db.add(row)
            db.commit()
            created_id = row.id
    finally:
        admin_engine.dispose()

    try:
        _login(client, "partner")
        resp = client.get("/api/audit/export.csv")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/csv")
        assert resp.headers.get("x-content-type-options") == "nosniff"
        raw = resp.content
        assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM voor NL Excel

        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        assert rows[0][0] == "tijdstip_utc"
        injected = [r for r in rows[1:] if "SUM(A1:A2)" in r[1]]
        assert len(injected) == 1
        assert injected[0][1].startswith("'=SUM")
        assert injected[0][7].startswith("'@HYPERLINK")
    finally:
        if created_id is not None:
            admin_engine = create_admin_engine()
            try:
                with Session(admin_engine) as db:
                    db.execute(delete(AuditLog).where(AuditLog.id == created_id))
                    db.commit()
            finally:
                admin_engine.dispose()


def test_document_compare_diff_and_rls_isolation(client: TestClient) -> None:
    """Versievergelijking toont 2024 vs 2026 verschillen en blokkeert L3 voor stagiair (404)."""
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            d2024 = db.scalars(
                select(Document).where(Document.title.ilike("%Reiskosten%2024%")).limit(1)
            ).first()
            d2026 = db.scalars(
                select(Document).where(Document.title.ilike("%Reiskosten%2026%")).limit(1)
            ).first()
            l3 = db.scalars(select(Document).where(Document.access_level == 3).limit(1)).first()
            assert d2024 is not None
            assert d2026 is not None
            assert l3 is not None
            id_2024, id_2026, id_l3 = d2024.id, d2026.id, l3.id
    finally:
        admin_engine.dispose()

    assert (
        client.get(f"/api/documents/compare?left_id={id_2024}&right_id={id_2026}").status_code
        == 401
    )

    _login(client, "intern")
    ok = client.get(f"/api/documents/compare?left_id={id_2024}&right_id={id_2026}")
    assert ok.status_code == 200
    body = ok.json()
    assert body["removed_count"] >= 1
    assert body["added_count"] >= 1
    joined_left = " ".join(r["left_text"] or "" for r in body["rows"])
    joined_right = " ".join(r["right_text"] or "" for r in body["rows"])
    assert "0,21" in joined_left
    assert "0,23" in joined_right

    # Stagiair mag NIET vergelijken met een Partner-only document (404 via RLS)
    blocked = client.get(f"/api/documents/compare?left_id={id_2026}&right_id={id_l3}")
    assert blocked.status_code == 404


def test_scanned_pdf_offline_dutch_ocr_fallback() -> None:
    """Afbeelding-PDF zonder tekstlaag wordt lokaal gelezen via Tesseract NL OCR."""
    assert is_ocr_available(), "tesseract-ocr-nld en pypdfium2 moeten geïnstalleerd zijn"

    img = Image.new("RGB", (1400, 320), color="white")
    draw = ImageDraw.Draw(img)
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    font = (
        ImageFont.truetype(str(font_path), 64)
        if font_path.exists()
        else ImageFont.load_default()
    )
    draw.text((60, 110), "Factuur 2026 Reiskosten 250", fill="black", font=font)

    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_buf.seek(0)

    pdf_buf = io.BytesIO()
    c = rl_canvas.Canvas(pdf_buf, pagesize=A4)
    c.drawImage(ImageReader(img_buf), 40, 620, width=515, height=118)
    c.showPage()
    c.save()
    pdf_bytes = pdf_buf.getvalue()

    # Bevestig dat de PDF echt GEEN digitale tekstlaag heeft
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert (reader.pages[0].extract_text() or "").strip() == ""

    segments = parse_pdf(pdf_bytes)
    assert len(segments) == 1
    extracted = segments[0].text
    assert "Factuur" in extracted
    assert "2026" in extracted
