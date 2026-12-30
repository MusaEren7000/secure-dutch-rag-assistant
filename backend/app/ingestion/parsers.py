"""Veilige parsers voor PDF-, DOCX- en Markdown-documenten met bronmetadata."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from app.ingestion.exceptions import IngestionError
from app.ingestion.ocr import OCR_MAX_PAGES, is_ocr_available, ocr_pdf_page

_MD_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_HEADING_STYLE_NAMES = frozenset(
    {"title", "heading 1", "heading 2", "heading 3", "heading 4"}
)


@dataclass(frozen=True)
class ParsedSegment:
    """Een logisch tekstblok met exacte pagina- of sectieherkomst."""

    text: str
    page_number: int | None
    section_title: str | None


def _normalize_whitespace(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.replace("\x00", "")
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def parse_pdf(data: bytes) -> list[ParsedSegment]:
    """Lees een PDF pagina voor pagina uit (met offline NL OCR-fallback voor scans)."""
    reader = PdfReader(io.BytesIO(data), strict=False)
    segments: list[ParsedSegment] = []
    ocr_ready: bool | None = None

    for index, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        text = _normalize_whitespace(raw_text)
        if not text and index <= OCR_MAX_PAGES:
            if ocr_ready is None:
                ocr_ready = is_ocr_available()
            if ocr_ready:
                ocr_raw = ocr_pdf_page(data, index - 1)
                text = _normalize_whitespace(ocr_raw)
        if not text:
            continue
        first_line = text.splitlines()[0].strip()
        section = first_line[:120] if first_line else f"Pagina {index}"
        segments.append(
            ParsedSegment(
                text=text,
                page_number=index,
                section_title=section,
            )
        )

    if not segments:
        raise IngestionError("Het document bevat geen leesbare tekst.", status_code=422)
    return segments


def _serialize_table(table: Table) -> str:
    lines: list[str] = []
    for row in table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        if any(cells):
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def parse_docx(data: bytes) -> list[ParsedSegment]:
    """Lees paragrafen én tabellen in exacte leesvolgorde met sectiekoppen."""
    doc = DocxDocument(io.BytesIO(data))
    segments: list[ParsedSegment] = []
    current_section = "Algemeen"
    current_parts: list[str] = []

    def _flush() -> None:
        if current_parts:
            combined = _normalize_whitespace("\n\n".join(current_parts))
            if combined:
                segments.append(
                    ParsedSegment(
                        text=combined,
                        page_number=None,
                        section_title=current_section,
                    )
                )
            current_parts.clear()

    for block in doc.iter_inner_content():
        if isinstance(block, Paragraph):
            text = _normalize_whitespace(block.text)
            if not text:
                continue
            style_name = (block.style.name or "").strip().lower() if block.style else ""
            if style_name in _HEADING_STYLE_NAMES:
                _flush()
                current_section = text[:200]
                current_parts.append(text)
            else:
                current_parts.append(text)
        elif isinstance(block, Table):
            table_text = _serialize_table(block)
            if table_text:
                current_parts.append(table_text)

    _flush()

    if not segments:
        raise IngestionError("Het document bevat geen leesbare tekst.", status_code=422)
    return segments


def parse_markdown(data: bytes) -> list[ParsedSegment]:
    """Splits Markdown op koppen (# t/m ####) met behoud van sectietitels."""
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    segments: list[ParsedSegment] = []
    current_section = "Algemeen"
    current_lines: list[str] = []

    def _flush() -> None:
        body = _normalize_whitespace("\n".join(current_lines))
        if body:
            segments.append(
                ParsedSegment(
                    text=body,
                    page_number=None,
                    section_title=current_section,
                )
            )
        current_lines.clear()

    for line in text.splitlines():
        match = _MD_HEADING_RE.match(line)
        if match:
            _flush()
            current_section = match.group(2).strip()[:200]
            current_lines.append(line.strip())
        else:
            current_lines.append(line)

    _flush()

    if not segments:
        raise IngestionError("Het document bevat geen leesbare tekst.", status_code=422)
    return segments


def parse_document_bytes(data: bytes, file_type: str) -> list[ParsedSegment]:
    """Parse een gevalideerd document op basis van het bestandstype."""
    if file_type == "pdf":
        return parse_pdf(data)
    if file_type == "docx":
        return parse_docx(data)
    if file_type == "md":
        return parse_markdown(data)
    raise IngestionError("Niet-ondersteund bestandstype.", status_code=400)
