"""Tests voor de 50 fictieve Nederlandse demo-documenten en PII-veiligheid."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Document
from app.db.session import create_admin_engine
from app.ingestion.demo_corpus import get_all_demo_specs
from app.ingestion.parsers import parse_document_bytes

DEMO_DIR = Path("/app/data/demo_docs")
_BSN_CANDIDATE_RE = re.compile(r"(?<!\d)(\d{9})(?!\d)")
_IBAN_RE = re.compile(r"\bNL\d{2}[A-Z]{4}\d{10}\b")


def _passes_elfproef(digits: str) -> bool:
    """Controleer of een 9-cijferige reeks een geldig Nederlands BSN (Elfproef) is."""
    if len(digits) != 9 or not digits.isdigit():
        return False
    weights = (9, 8, 7, 6, 5, 4, 3, 2, -1)
    total = sum(int(d) * w for d, w in zip(digits, weights, strict=True))
    return total > 0 and total % 11 == 0


def test_manifest_and_files_exist_with_expected_distribution() -> None:
    """Alle 50 fictieve bestanden staan op schijf met de juiste verdeling."""
    manifest_path = DEMO_DIR / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["document_count"] == 50

    docs = manifest["documents"]
    assert len(docs) == 50
    by_type = Counter(d["file_type"] for d in docs)
    by_level = Counter(d["access_level"] for d in docs)
    by_category = Counter(d["category"] for d in docs)

    assert by_type == {"pdf": 19, "docx": 16, "md": 15}
    assert by_level == {1: 20, 2: 19, 3: 11}
    assert set(by_category.keys()) == {
        "hr",
        "salarissen",
        "klantdossier",
        "btw",
        "contracten",
        "notulen",
    }

    for entry in docs:
        assert (DEMO_DIR / entry["filename"]).exists()
        assert entry["is_demo"] is True


def test_no_real_bsn_or_real_iban_and_every_file_labeled_demo() -> None:
    """Geen enkel bestand bevat een geldig BSN, echte IBAN of mist de DEMO-markering."""
    for spec in get_all_demo_specs():
        file_path = DEMO_DIR / spec.filename
        data = file_path.read_bytes()
        segments = parse_document_bytes(data, spec.file_type)
        full_text = "\n".join(seg.text for seg in segments)

        assert "DEMO" in full_text.upper(), f"DEMO-label ontbreekt in {spec.filename}"

        for match in _BSN_CANDIDATE_RE.findall(full_text):
            assert not _passes_elfproef(match), (
                f"Mogelijk echt BSN gevonden in {spec.filename}: {match}"
            )

        for iban in _IBAN_RE.findall(full_text):
            assert iban[4:8] == "DEMO", (
                f"Niet-fictieve IBAN gevonden in {spec.filename}: {iban}"
            )


def test_utf8_euro_and_diacritics_survive_pdf_roundtrip() -> None:
    """PDF-extractie behoudt eurotekens (€) en Nederlandse trema's/accenten."""
    pdf_path = DEMO_DIR / "hr-04-reiskosten-thuiswerk-2026.pdf"
    segments = parse_document_bytes(pdf_path.read_bytes(), "pdf")
    full_text = "\n".join(seg.text for seg in segments)
    assert "€ 0,23" in full_text
    assert "€ 2,45" in full_text
    assert "reiskostenvergoeding" in full_text.lower()


def test_outdated_and_conflicting_document_pairs_are_present() -> None:
    """De vier bewust verouderde/conflicterende paren zitten in de database."""
    expected_slugs = {
        "hr-03-reiskosten-thuiswerk-2024",
        "hr-04-reiskosten-thuiswerk-2026",
        "sal-06-salarisschalen-2024",
        "sal-01-salarisschalen-2026",
        "btw-02-suppletie-instructie-2023",
        "btw-03-suppletie-instructie-2026",
        "not-02-vaktechnisch-overleg-mei-2026-auditpulse",
        "not-03-directiebesluit-mei-2026-dossierkompas",
    }
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            found = {
                row[0]
                for row in db.execute(
                    select(Document.slug).where(Document.slug.in_(expected_slugs))
                ).all()
            }
            assert found == expected_slugs
    finally:
        admin_engine.dispose()


def test_database_contains_50_demo_documents_with_fts_vectors() -> None:
    """Alle 50 demo-documenten zijn geïndexeerd met metadata en gevulde tsv_dutch."""
    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            demo_count = db.execute(
                select(Document).where(Document.is_demo.is_(True))
            ).scalars().all()
            assert len(demo_count) == 50

            chunk_stats = db.execute(
                text(
                    "SELECT count(*), "
                    "count(*) FILTER (WHERE tsv_dutch IS NOT NULL AND tsv_dutch <> ''::tsvector) "
                    "FROM document_chunks c "
                    "JOIN documents d ON d.id = c.document_id "
                    "WHERE d.is_demo = true"
                )
            ).one()
            total_chunks, fts_chunks = int(chunk_stats[0]), int(chunk_stats[1])
            assert total_chunks >= 70
            assert fts_chunks == total_chunks
    finally:
        admin_engine.dispose()


def test_http_visibility_counts_and_404_for_partner_doc(client: TestClient) -> None:
    """Stagiair ziet 20 docs, accountant 39, partner 50; stagiair krijgt 404 op partner-ID."""
    settings = get_settings()

    admin_engine = create_admin_engine()
    try:
        with Session(admin_engine) as db:
            partner_doc_id = str(
                db.execute(
                    select(Document.id).where(Document.slug == "sal-01-salarisschalen-2026")
                ).scalar_one()
            )
    finally:
        admin_engine.dispose()

    expected = [
        ("intern", settings.demo_intern_password.get_secret_value(), 20),
        ("accountant", settings.demo_accountant_password.get_secret_value(), 39),
        ("partner", settings.demo_partner_password.get_secret_value(), 50),
    ]
    for username, password, expected_count in expected:
        login_resp = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        assert login_resp.status_code == 200
        csrf = login_resp.json()["csrf_token"]

        list_resp = client.get("/api/documents")
        assert list_resp.status_code == 200
        docs = list_resp.json()
        demo_docs = [d for d in docs if d["is_demo"]]
        assert len(demo_docs) == expected_count
        assert all(d["chunk_count"] >= 1 for d in demo_docs)

        detail_resp = client.get(f"/api/documents/{partner_doc_id}")
        if username == "partner":
            assert detail_resp.status_code == 200
            assert len(detail_resp.json()["chunks"]) >= 1
        else:
            assert detail_resp.status_code == 404
            assert detail_resp.json()["detail"] == "Document niet gevonden."

        client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
