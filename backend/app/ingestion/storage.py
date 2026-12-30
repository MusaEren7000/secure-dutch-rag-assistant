"""Veilige PDF-opslag en in-memory paginarenderer voor de originele PDF-weergave.

Bestanden van uploads worden uitsluitend opgeslagen onder hun UUID (nooit onder
de gebruikersbestandsnaam) om path traversal uit te sluiten. Pagina's worden in
het geheugen naar PNG gerenderd met pypdfium2 zodat de strikte CSP en
X-Frame-Options: DENY intact blijven.
"""

from __future__ import annotations

import io
import logging
import re
import threading
import uuid
from collections import OrderedDict
from pathlib import Path

from app.db.models import Document

logger = logging.getLogger(__name__)

_PDFIUM_LOCK = threading.Lock()
_MAX_CACHED_PNGS = 64
_MAX_CACHED_PAGE_COUNTS = 256
_png_cache: OrderedDict[tuple[str, int, float], tuple[bytes, int]] = OrderedDict()
_page_count_cache: OrderedDict[str, int] = OrderedDict()

_SAFE_HEADER_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def get_demo_docs_dir() -> Path:
    """Pad naar de meegeleverde fictieve demo-documenten."""
    return Path(__file__).resolve().parents[2] / "data" / "demo_docs"


def get_uploads_dir() -> Path:
    """Pad naar de veilige opslagmap voor geüploade PDF-bestanden."""
    return Path(__file__).resolve().parents[2] / "data" / "uploads"


def _uploaded_pdf_path(document_id: uuid.UUID) -> Path:
    return get_uploads_dir() / f"{document_id}.pdf"


def save_uploaded_pdf(document_id: uuid.UUID, data: bytes) -> Path | None:
    """Bewaar een geüploade PDF veilig onder `{document_id}.pdf`."""
    uploads_dir = get_uploads_dir()
    target = _uploaded_pdf_path(document_id)
    try:
        uploads_dir.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    except OSError as exc:
        logger.warning(
            "Kon geüploade PDF niet opslaan voor preview (doc_id=%s): %s",
            document_id,
            exc,
        )
        return None
    return target


def delete_stored_document_file(document_id: uuid.UUID) -> None:
    """Verwijder een opgeslagen PDF-upload zodra het document wordt verwijderd."""
    target = _uploaded_pdf_path(document_id)
    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        logger.warning(
            "Kon opgeslagen PDF niet verwijderen (doc_id=%s): %s",
            document_id,
            exc,
        )


def load_document_pdf_bytes(doc: Document) -> bytes | None:
    """Laad de ruwe PDF-bytes voor een reeds via RLS toegestaan document."""
    if doc.file_type != "pdf":
        return None

    if not doc.is_demo:
        target = _uploaded_pdf_path(doc.id)
        try:
            if target.exists() and target.is_file():
                return target.read_bytes()
        except OSError as exc:
            logger.warning(
                "Kon geüploade PDF niet lezen (doc_id=%s): %s",
                doc.id,
                exc,
            )
        return None

    # Demo-document: eerst veilig op basename in data/demo_docs kijken.
    demo_dir = get_demo_docs_dir().resolve()
    safe_name = Path(doc.filename).name
    if safe_name and safe_name.lower().endswith(".pdf"):
        candidate = (demo_dir / safe_name).resolve()
        if candidate.parent == demo_dir and candidate.exists() and candidate.is_file():
            try:
                return candidate.read_bytes()
            except OSError:
                pass

    # Fallback (bijv. schone CI-omgeving zonder voorgeïmporteerde demo_docs-map).
    if doc.slug:
        from app.ingestion.demo_corpus import get_all_demo_specs, render_spec

        for spec in get_all_demo_specs():
            if spec.slug == doc.slug and spec.file_type == "pdf":
                return render_spec(spec)
    return None


def safe_pdf_header_filename(filename: str) -> str:
    """Maak een veilige ASCII-bestandsnaam voor Content-Disposition headers."""
    stem = Path(filename).stem or "document"
    cleaned = _SAFE_HEADER_NAME_RE.sub("-", stem).strip("-._")[:80] or "document"
    return f"{cleaned}.pdf"


def get_pdf_page_count(content_sha256: str, pdf_bytes: bytes) -> int:
    """Bepaal het aantal pagina's van een PDF (thread-safe & gecached op SHA-256)."""
    with _PDFIUM_LOCK:
        cached = _page_count_cache.get(content_sha256)
        if cached is not None:
            _page_count_cache.move_to_end(content_sha256)
            return cached

        import pypdfium2 as pdfium

        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            count = len(pdf_doc)
        finally:
            pdf_doc.close()

        _page_count_cache[content_sha256] = count
        if len(_page_count_cache) > _MAX_CACHED_PAGE_COUNTS:
            _page_count_cache.popitem(last=False)
        return count


def render_pdf_page_png(
    content_sha256: str,
    pdf_bytes: bytes,
    page_number: int,
    *,
    scale: float = 2.0,
) -> tuple[bytes, int]:
    """Render één 1-gebaseerde PDF-pagina naar PNG-bytes in geheugen.

    Retourneert (png_bytes, totaal_aantal_paginas). Gooit ValueError bij een
    ongeldig paginanummer.
    """
    cache_key = (content_sha256, page_number, scale)
    with _PDFIUM_LOCK:
        cached = _png_cache.get(cache_key)
        if cached is not None:
            _png_cache.move_to_end(cache_key)
            return cached

        import pypdfium2 as pdfium

        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            page_count = len(pdf_doc)
            if page_number < 1 or page_number > page_count:
                raise ValueError("Paginanummer valt buiten het document.")
            page = pdf_doc[page_number - 1]
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()
        finally:
            pdf_doc.close()

        _page_count_cache[content_sha256] = page_count
        if len(_page_count_cache) > _MAX_CACHED_PAGE_COUNTS:
            _page_count_cache.popitem(last=False)

        png_buf = io.BytesIO()
        pil_image.save(png_buf, format="PNG")
        result = (png_buf.getvalue(), page_count)

        _png_cache[cache_key] = result
        if len(_png_cache) > _MAX_CACHED_PNGS:
            _png_cache.popitem(last=False)
        return result
