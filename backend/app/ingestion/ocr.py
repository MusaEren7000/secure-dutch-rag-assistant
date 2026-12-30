"""Offline Nederlandse OCR-fallback (Tesseract) voor ingescande PDF-pagina's.

Draait uitsluitend lokaal op pagina's zonder digitale tekstlaag, zonder tijdelijke
bestanden op schijf en zonder documentinhoud te loggen.
"""

from __future__ import annotations

import io
import logging
import shutil
import subprocess

logger = logging.getLogger(__name__)

OCR_MAX_PAGES = 15
OCR_RENDER_SCALE = 2.0
OCR_TIMEOUT_SECONDS = 20


def _tesseract_binary() -> str | None:
    return shutil.which("tesseract")


def is_ocr_available() -> bool:
    """Geeft True terug als zowel Tesseract als pypdfium2/Pillow beschikbaar zijn."""
    if _tesseract_binary() is None:
        return False
    try:
        import PIL.Image  # noqa: F401
        import pypdfium2  # noqa: F401
    except ImportError:
        return False
    return True


def ocr_pdf_page(pdf_bytes: bytes, page_index: int) -> str:
    """Render één PDF-pagina naar PNG in geheugen en lees de tekst via Tesseract OCR."""
    tesseract_bin = _tesseract_binary()
    if tesseract_bin is None:
        return ""

    try:
        import pypdfium2 as pdfium

        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        try:
            page = pdf_doc[page_index]
            bitmap = page.render(scale=OCR_RENDER_SCALE)
            pil_image = bitmap.to_pil()
        finally:
            pdf_doc.close()

        png_buf = io.BytesIO()
        pil_image.save(png_buf, format="PNG")
        png_bytes = png_buf.getvalue()
    except Exception:
        logger.warning("PDF-pagina %d kon niet worden gerenderd voor OCR.", page_index + 1)
        return ""

    for lang in ("nld+eng", "nld"):
        try:
            proc = subprocess.run(  # noqa: S603
                [tesseract_bin, "stdin", "stdout", "-l", lang, "--psm", "6"],
                input=png_bytes,
                capture_output=True,
                timeout=OCR_TIMEOUT_SECONDS,
                shell=False,
                check=False,
            )
            if proc.returncode == 0:
                return proc.stdout.decode("utf-8", errors="ignore").strip()
        except subprocess.TimeoutExpired:
            logger.warning("OCR-time-out op PDF-pagina %d.", page_index + 1)
            return ""
        except OSError:
            return ""
    return ""
