"""Gedeelde datastructuren en renderers voor de 50 fictieve Nederlandse demo-documenten."""

from __future__ import annotations

import hashlib
import io
import json
import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Document
from app.db.session import create_admin_engine
from app.ingestion.service import ingest_document_bytes

logger = logging.getLogger(__name__)

DEMO_BANNER = (
    "DEMO DATA — VOLLEDIG FICTIEF ACCOUNTANTSKANTOOR "
    "(Van der Berg & De Vries Accountants B.V.) — "
    "Geen echte bedrijven, personen, BSN's of IBAN's."
)

ROLE_LABEL_BY_LEVEL: dict[int, str] = {
    1: "Stagiair / Alle medewerkers (niveau 1)",
    2: "Accountant & Partner (niveau 2)",
    3: "Uitsluitend Partner (niveau 3)",
}

_DEJAVU_REGULAR = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_DEJAVU_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
_FONTS_REGISTERED = False


@dataclass(frozen=True)
class DemoSection:
    """Eén sectie (of pagina bij PDF met page_break_before) in een fictief document."""

    heading: str
    paragraphs: tuple[str, ...]
    table: tuple[tuple[str, ...], ...] = ()
    page_break_before: bool = False


@dataclass(frozen=True)
class DemoDocSpec:
    """Volledige specificatie van één fictief Nederlands document."""

    slug: str
    title: str
    file_type: str  # 'pdf' | 'docx' | 'md'
    category: str
    document_date: date
    access_level: int
    sections: tuple[DemoSection, ...]
    status_note: str | None = None
    doc_code: str = ""
    extra_tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def filename(self) -> str:
        return f"{self.slug}.{self.file_type}"


def _ensure_pdf_fonts() -> tuple[str, str]:
    """Registreer DejaVuSans voor volledige UTF-8-ondersteuning (€, ë, é, ï, §)."""
    global _FONTS_REGISTERED
    if _DEJAVU_REGULAR.exists() and _DEJAVU_BOLD.exists():
        if not _FONTS_REGISTERED:
            pdfmetrics.registerFont(TTFont("DejaVuSans", str(_DEJAVU_REGULAR)))
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(_DEJAVU_BOLD)))
            _FONTS_REGISTERED = True
        return "DejaVuSans", "DejaVuSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_pdf(spec: DemoDocSpec) -> bytes:
    """Genereer een nette, doorzoekbare UTF-8 PDF met watermark en metadata."""
    font_regular, font_bold = _ensure_pdf_fonts()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2.0 * cm,
        rightMargin=2.0 * cm,
        topMargin=2.4 * cm,
        bottomMargin=2.0 * cm,
        title=spec.title,
        author="Van der Berg & De Vries Accountants B.V. (DEMO)",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DemoTitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=16,
        leading=20,
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "DemoMeta",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        leading=12,
        textColor="#334155",
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "DemoH2",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=12,
        leading=16,
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "DemoBody",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "DemoCell",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=8.5,
        leading=11,
    )
    cell_bold_style = ParagraphStyle(
        "DemoCellBold",
        parent=cell_style,
        fontName=font_bold,
    )

    def _draw_chrome(canvas: Any, pdf_doc: Any) -> None:
        canvas.saveState()
        canvas.setFont(font_bold, 7.5)
        canvas.setFillColorRGB(0.65, 0.25, 0.05)
        canvas.drawCentredString(
            A4[0] / 2,
            A4[1] - 0.95 * cm,
            (
                "DEMO DATA — VOLLEDIG FICTIEF ACCOUNTANTSKANTOOR "
                "(Van der Berg & De Vries Accountants B.V.)"
            ),
        )
        canvas.setFont(font_regular, 7.0)
        canvas.setFillColorRGB(0.42, 0.46, 0.52)
        canvas.drawCentredString(
            A4[0] / 2,
            A4[1] - 1.35 * cm,
            "Geen echte bedrijven, personen, BSN's of IBAN's.",
        )
        canvas.setStrokeColorRGB(0.86, 0.89, 0.93)
        canvas.setLineWidth(0.6)
        canvas.line(
            2.0 * cm,
            A4[1] - 1.65 * cm,
            A4[0] - 2.0 * cm,
            A4[1] - 1.65 * cm,
        )
        canvas.setFont(font_regular, 8)
        canvas.setFillColorRGB(0.35, 0.40, 0.45)
        page_num = getattr(pdf_doc, "page", 1)
        canvas.drawRightString(
            A4[0] - 2.0 * cm,
            1.1 * cm,
            f"DEMO DATA — {spec.filename} — Pagina {page_num}",
        )
        canvas.restoreState()

    story: list[object] = [
        Paragraph(_xml_escape(spec.title), title_style),
        Paragraph(
            _xml_escape(
                f"Datum: {spec.document_date.isoformat()} | "
                f"Categorie: {spec.category} | "
                f"Toegang: {ROLE_LABEL_BY_LEVEL[spec.access_level]}"
                + (f" | Status: {spec.status_note}" if spec.status_note else "")
            ),
            meta_style,
        ),
        Spacer(1, 0.2 * cm),
    ]

    for section in spec.sections:
        if section.page_break_before:
            story.append(PageBreak())
        story.append(Paragraph(_xml_escape(section.heading), h2_style))
        for para in section.paragraphs:
            story.append(Paragraph(_xml_escape(para), body_style))
        if section.table:
            rl_rows = []
            for r_idx, row in enumerate(section.table):
                st = cell_bold_style if r_idx == 0 else cell_style
                rl_rows.append([Paragraph(_xml_escape(cell), st) for cell in row])
            col_count = max(len(r) for r in section.table)
            col_width = (A4[0] - 4.0 * cm) / col_count
            tbl = Table(rl_rows, colWidths=[col_width] * col_count, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), "#e2e8f0"),
                        ("GRID", (0, 0), (-1, -1), 0.5, "#94a3b8"),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(Spacer(1, 0.15 * cm))
            story.append(tbl)
            story.append(Spacer(1, 0.25 * cm))

    doc.build(story, onFirstPage=_draw_chrome, onLaterPages=_draw_chrome)
    return buffer.getvalue()


def render_docx(spec: DemoDocSpec) -> bytes:
    """Genereer een gestructureerd Word-document (.docx) met koppen en tabellen."""
    doc = DocxDocument()

    banner_para = doc.add_paragraph()
    banner_run = banner_para.add_run(DEMO_BANNER)
    banner_run.bold = True
    banner_run.font.size = Pt(8)

    doc.add_heading(spec.title, level=1)
    meta_parts = [
        f"Documentdatum: {spec.document_date.isoformat()}",
        f"Categorie: {spec.category}",
        f"Toegang: {ROLE_LABEL_BY_LEVEL[spec.access_level]}",
    ]
    if spec.status_note:
        meta_parts.append(f"Status: {spec.status_note}")
    doc.add_paragraph(" | ".join(meta_parts))

    for section in spec.sections:
        doc.add_heading(section.heading, level=2)
        for para in section.paragraphs:
            doc.add_paragraph(para)
        if section.table:
            rows = len(section.table)
            cols = max(len(r) for r in section.table)
            table = doc.add_table(rows=rows, cols=cols)
            table.style = "Table Grid"
            for r_idx, row in enumerate(section.table):
                for c_idx, cell_value in enumerate(row):
                    table.cell(r_idx, c_idx).text = cell_value

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def render_markdown(spec: DemoDocSpec) -> bytes:
    """Genereer een UTF-8 Markdown-document met demo-banner en koppen."""
    lines: list[str] = [
        f"> **{DEMO_BANNER}**",
        "",
        f"# {spec.title}",
        "",
        f"- **Documentdatum:** {spec.document_date.isoformat()}",
        f"- **Categorie:** {spec.category}",
        f"- **Toegang:** {ROLE_LABEL_BY_LEVEL[spec.access_level]}",
    ]
    if spec.status_note:
        lines.append(f"- **Status:** {spec.status_note}")
    lines.append("")

    for section in spec.sections:
        lines.append(f"## {section.heading}")
        lines.append("")
        for para in section.paragraphs:
            lines.append(para)
            lines.append("")
        if section.table:
            header = section.table[0]
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| " + " | ".join("---" for _ in header) + " |")
            for row in section.table[1:]:
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")

    return "\n".join(lines).strip().encode("utf-8") + b"\n"


def render_spec(spec: DemoDocSpec) -> bytes:
    """Render een DemoDocSpec naar bytes in het opgegeven bestandsformaat."""
    if spec.file_type == "pdf":
        return render_pdf(spec)
    if spec.file_type == "docx":
        return render_docx(spec)
    if spec.file_type == "md":
        return render_markdown(spec)
    raise ValueError(f"Onbekend bestandstype in demo-corpus: {spec.file_type}")


def get_all_demo_specs() -> list[DemoDocSpec]:
    """Geef alle 50 fictieve documentdefinities terug in vaste volgorde."""
    from app.ingestion.demo_specs_a import SPECS_PART_A
    from app.ingestion.demo_specs_b import SPECS_PART_B

    specs = [*SPECS_PART_A, *SPECS_PART_B]
    return specs


def generate_demo_files(output_dir: Path) -> dict[str, tuple[DemoDocSpec, bytes, str]]:
    """Schrijf alle 50 fictieve documenten + manifest.json deterministisch weg."""
    disk_writable = True
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        disk_writable = False
        logger.warning(
            "Kon demo-map %s niet aanmaken (%s); bestanden worden alleen in geheugen gebruikt.",
            output_dir,
            exc,
        )

    specs = get_all_demo_specs()
    rendered: dict[str, tuple[DemoDocSpec, bytes, str]] = {}
    manifest_entries: list[dict[str, object]] = []

    for spec in specs:
        content_bytes = render_spec(spec)
        sha256 = hashlib.sha256(content_bytes).hexdigest()
        target_path = output_dir / spec.filename
        if disk_writable:
            try:
                # Schrijf alleen als nieuw of gewijzigd om onnodige schijfacties te vermijden.
                if not target_path.exists() or target_path.read_bytes() != content_bytes:
                    target_path.write_bytes(content_bytes)
            except OSError as exc:
                disk_writable = False
                logger.warning(
                    "Kon demo-bestand %s niet naar schijf schrijven (%s); ga door in geheugen.",
                    target_path,
                    exc,
                )
        rendered[spec.slug] = (spec, content_bytes, sha256)
        manifest_entries.append(
            {
                "slug": spec.slug,
                "filename": spec.filename,
                "title": spec.title,
                "file_type": spec.file_type,
                "category": spec.category,
                "document_date": spec.document_date.isoformat(),
                "access_level": spec.access_level,
                "status_note": spec.status_note,
                "sha256": sha256,
                "size_bytes": len(content_bytes),
                "is_demo": True,
            }
        )

    manifest_path = output_dir / "manifest.json"
    manifest_json = json.dumps(
        {
            "firm": "Van der Berg & De Vries Accountants B.V. (DEMO)",
            "notice": DEMO_BANNER,
            "document_count": len(manifest_entries),
            "documents": manifest_entries,
        },
        ensure_ascii=False,
        indent=2,
    )
    manifest_payload = manifest_json + "\n"
    if disk_writable:
        try:
            if (
                not manifest_path.exists()
                or manifest_path.read_text(encoding="utf-8") != manifest_payload
            ):
                manifest_path.write_text(manifest_payload, encoding="utf-8")
        except OSError as exc:
            logger.warning(
                "Kon manifest %s niet naar schijf schrijven (%s); seeding gaat wel door.",
                manifest_path,
                exc,
            )
    return rendered


def seed_demo_documents(
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[int, int]:
    """Genereer en importeer alle 50 fictieve documenten idempotent in PostgreSQL.

    Retourneert (aantal_nieuw_of_bijgewerkt, aantal_overgeslagen).
    """
    cfg = settings or get_settings()
    target_dir = output_dir or (Path(__file__).resolve().parents[2] / "data" / "demo_docs")
    rendered = generate_demo_files(target_dir)
    max_bytes = cfg.max_upload_size_mb * 1024 * 1024

    ingested = 0
    skipped = 0
    engine = create_admin_engine()
    try:
        with Session(engine) as db:
            for slug, (spec, content_bytes, sha256) in rendered.items():
                existing = db.execute(
                    select(Document).where(Document.slug == slug)
                ).scalar_one_or_none()
                if existing is not None and existing.content_sha256 == sha256:
                    skipped += 1
                    continue
                if existing is not None:
                    db.execute(delete(Document).where(Document.id == existing.id))
                    db.commit()

                ingest_document_bytes(
                    db,
                    data=content_bytes,
                    raw_filename=spec.filename,
                    title=spec.title,
                    category=spec.category,
                    document_date=spec.document_date,
                    access_level=spec.access_level,
                    max_bytes=max_bytes,
                    is_demo=True,
                    status_note=spec.status_note,
                    slug=slug,
                    uploaded_by_user_id=None,
                )
                ingested += 1
    finally:
        engine.dispose()

    logger.info(
        "Demo-corpus gesynchroniseerd: %d verwerkt, %d ongewijzigd overgeslagen.",
        ingested,
        skipped,
    )
    return ingested, skipped
