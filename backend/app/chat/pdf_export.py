"""Server-side PDF-generator voor zakelijke dossiernotities (ReportLab, UTF-8, XML-veilig)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.retrieval.hybrid import is_outdated_status_note

_DEJAVU_REGULAR = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_DEJAVU_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

NAVY = colors.HexColor("#132A4A")
NAVY_SOFT = colors.HexColor("#F1F5FA")
SLATE_900 = colors.HexColor("#0F172A")
SLATE_700 = colors.HexColor("#334155")
SLATE_500 = colors.HexColor("#64748B")
BORDER = colors.HexColor("#CBD5E1")
AMBER_BG = colors.HexColor("#FFFBEB")
AMBER_BORDER = colors.HexColor("#D97706")
AMBER_TEXT = colors.HexColor("#78350F")

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_CITATION_RE = re.compile(r"\[(\d{1,2})\]")
_ACCESS_LABELS: dict[int, str] = {
    1: "Stagiair+",
    2: "Accountant+",
    3: "Alleen Partner",
}


@dataclass(frozen=True)
class VerifiedPdfCitation:
    """Uit PostgreSQL (RLS) opnieuw geverifieerde bronverwijzing voor de PDF."""

    citation_index: int
    title: str
    filename: str
    file_type: str
    category: str
    document_date: date
    page_number: int | None
    section_title: str | None
    access_level: int
    status_note: str | None
    quote: str


@dataclass(frozen=True)
class DossierMemoInput:
    """Invoer voor een exporteerbare dossiernotitie."""

    question: str
    answer_markdown: str
    citations: list[VerifiedPdfCitation]
    user_display_name: str
    user_role_label: str
    user_access_level: int
    security_profile: str
    generated_at: datetime
    outdated_warning_nl: str | None = None
    rewritten_query: str | None = None


def _ensure_pdf_fonts() -> tuple[str, str]:
    """Registreer DejaVuSans eenmalig zodat €-tekens en Nederlandse diacrieten kloppen."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    if _DEJAVU_REGULAR.exists() and _DEJAVU_BOLD.exists():
        if "DejaVuSans" not in registered:
            pdfmetrics.registerFont(TTFont("DejaVuSans", str(_DEJAVU_REGULAR)))
        if "DejaVuSans-Bold" not in registered:
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(_DEJAVU_BOLD)))
        return "DejaVuSans", "DejaVuSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _format_inline_safe(text: str) -> str:
    """Escapet eerst alle XML/HTML, formatteert daarna uitsluitend **vet** en [N]."""
    escaped = _xml_escape(text)
    escaped = _BOLD_RE.sub(r"<b>\1</b>", escaped)
    return _CITATION_RE.sub(r'<font color="#132A4A"><b>[\1]</b></font>', escaped)


def _build_answer_flowables(
    markdown_text: str,
    body_style: ParagraphStyle,
    bullet_style: ParagraphStyle,
    heading_style: ParagraphStyle,
) -> list[Any]:
    flowables: list[Any] = []
    paragraph_buf: list[str] = []

    def _flush_paragraph() -> None:
        if paragraph_buf:
            joined = " ".join(line.strip() for line in paragraph_buf if line.strip())
            if joined:
                flowables.append(Paragraph(_format_inline_safe(joined), body_style))
                flowables.append(Spacer(1, 2.5 * mm))
            paragraph_buf.clear()

    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            _flush_paragraph()
            continue
        if line.startswith("#"):
            _flush_paragraph()
            cleaned = line.lstrip("#").strip()
            if cleaned:
                flowables.append(Paragraph(_xml_escape(cleaned), heading_style))
                flowables.append(Spacer(1, 1.5 * mm))
            continue
        if line.startswith(("- ", "* ")):
            _flush_paragraph()
            item_text = line[2:].strip()
            flowables.append(Paragraph(f"• {_format_inline_safe(item_text)}", bullet_style))
            flowables.append(Spacer(1, 1.2 * mm))
            continue
        paragraph_buf.append(line)

    _flush_paragraph()
    if not flowables:
        flowables.append(Paragraph("Geen antwoordtekst beschikbaar.", body_style))
    return flowables


def _draw_page_chrome(canvas: Any, doc: Any, font_reg: str) -> None:
    canvas.saveState()
    page_w, _page_h = A4
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(20 * mm, 15 * mm, page_w - 20 * mm, 15 * mm)
    canvas.setFont(font_reg, 7.5)
    canvas.setFillColor(SLATE_500)
    canvas.drawString(
        20 * mm,
        10.5 * mm,
        "Van der Berg & De Vries Accountants B.V. — DEMO DATA (volledig fictief)",
    )
    canvas.drawRightString(page_w - 20 * mm, 10.5 * mm, f"Pagina {doc.page}")
    canvas.restoreState()


def build_dossier_memo_pdf(memo: DossierMemoInput) -> bytes:
    """Genereer een strakke A4 dossiernotitie in PDF-formaat met geverifieerde bronnen."""
    font_reg, font_bold = _ensure_pdf_fonts()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title="Dossiernotitie — Van der Berg & De Vries Accountants B.V. (DEMO)",
        author="Van der Berg & De Vries Accountants B.V. (DEMO)",
    )
    content_w = A4[0] - 40 * mm

    st_header_title = ParagraphStyle(
        "HeaderTitle",
        fontName=font_bold,
        fontSize=13,
        leading=17,
        textColor=colors.white,
    )
    st_header_sub = ParagraphStyle(
        "HeaderSub",
        fontName=font_reg,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#CBD5E1"),
    )
    st_meta_label = ParagraphStyle(
        "MetaLabel",
        fontName=font_bold,
        fontSize=8,
        leading=11,
        textColor=SLATE_500,
    )
    st_meta_val = ParagraphStyle(
        "MetaVal",
        fontName=font_reg,
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE_900,
    )
    st_section = ParagraphStyle(
        "Section",
        fontName=font_bold,
        fontSize=9.5,
        leading=13,
        textColor=NAVY,
        spaceBefore=2 * mm,
        spaceAfter=2 * mm,
    )
    st_question = ParagraphStyle(
        "Question",
        fontName=font_bold,
        fontSize=9.5,
        leading=14,
        textColor=SLATE_900,
    )
    st_body = ParagraphStyle(
        "Body",
        fontName=font_reg,
        fontSize=9.5,
        leading=14,
        textColor=SLATE_700,
    )
    st_bullet = ParagraphStyle(
        "Bullet",
        fontName=font_reg,
        fontSize=9.5,
        leading=13.5,
        textColor=SLATE_700,
        leftIndent=5 * mm,
    )
    st_subheading = ParagraphStyle(
        "Subheading",
        fontName=font_bold,
        fontSize=9.5,
        leading=13,
        textColor=SLATE_900,
    )
    st_warn = ParagraphStyle(
        "Warn",
        fontName=font_reg,
        fontSize=8.5,
        leading=12.5,
        textColor=AMBER_TEXT,
    )
    st_cit_title = ParagraphStyle(
        "CitTitle",
        fontName=font_bold,
        fontSize=8.8,
        leading=12,
        textColor=SLATE_900,
    )
    st_cit_meta = ParagraphStyle(
        "CitMeta",
        fontName=font_reg,
        fontSize=7.8,
        leading=11,
        textColor=SLATE_500,
    )
    st_cit_quote = ParagraphStyle(
        "CitQuote",
        fontName=font_reg,
        fontSize=8.2,
        leading=11.5,
        textColor=SLATE_700,
    )

    story: list[Any] = []

    # 1. Marineblauwe kantoorheader
    header_table = Table(
        [
            [
                Paragraph("Van der Berg &amp; De Vries Accountants B.V.", st_header_title),
            ],
            [
                Paragraph(
                    "DOSSIERNOTITIE  ·  Gegenereerd met geverifieerde bronnen  ·  "
                    "FICTIEVE DEMO-DATA",
                    st_header_sub,
                ),
            ],
        ],
        colWidths=[content_w],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 11),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 0),
                ("BOTTOMPADDING", (0, 1), (0, 1), 11),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 5 * mm))

    # 2. Metagegevens-overzicht
    ts_str = memo.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    class_label = _ACCESS_LABELS.get(memo.user_access_level, f"Niveau {memo.user_access_level}")
    meta_table = Table(
        [
            [
                Paragraph("Datum", st_meta_label),
                Paragraph(_xml_escape(ts_str), st_meta_val),
                Paragraph("Opgesteld voor", st_meta_label),
                Paragraph(
                    _xml_escape(f"{memo.user_display_name} ({memo.user_role_label})"),
                    st_meta_val,
                ),
            ],
            [
                Paragraph("Beveiligingsprofiel", st_meta_label),
                Paragraph(_xml_escape(memo.security_profile), st_meta_val),
                Paragraph("Max. classificatie", st_meta_label),
                Paragraph(_xml_escape(class_label), st_meta_val),
            ],
        ],
        colWidths=[30 * mm, 48 * mm, 32 * mm, content_w - 110 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 5 * mm))

    # 3. Vraag
    story.append(Paragraph("VRAAG", st_section))
    q_lines: list[Any] = [Paragraph(_xml_escape(memo.question), st_question)]
    if memo.rewritten_query:
        q_lines.append(Spacer(1, 1.2 * mm))
        q_lines.append(
            Paragraph(
                _xml_escape(f'Gezocht als: "{memo.rewritten_query}"'),
                st_cit_meta,
            )
        )
    q_table = Table([[q_lines]], colWidths=[content_w])
    q_table.setStyle(
        TableStyle(
            [
                ("LINEBEFORE", (0, 0), (0, -1), 2.5, NAVY),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(q_table)
    story.append(Spacer(1, 5 * mm))

    # 4. Antwoord
    story.append(Paragraph("ANTWOORD", st_section))
    story.extend(_build_answer_flowables(memo.answer_markdown, st_body, st_bullet, st_subheading))

    # 5. Actualiteitswaarschuwing (indien van toepassing)
    if memo.outdated_warning_nl:
        story.append(Spacer(1, 2 * mm))
        warn_table = Table(
            [
                [
                    Paragraph(
                        f"<b>Let op — verouderde bron:</b> "
                        f"{_xml_escape(memo.outdated_warning_nl)}",
                        st_warn,
                    )
                ]
            ],
            colWidths=[content_w],
        )
        warn_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.5, AMBER_BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 9),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(warn_table)

    # 6. Geverifieerde bronnenlijst (her-gevalideerd via PostgreSQL RLS)
    story.append(Spacer(1, 5 * mm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=BORDER))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("GEVERIFIEERDE BRONNEN (RLS-GECONTROLEERD)", st_section))

    if not memo.citations:
        story.append(
            Paragraph(
                "Geen geverifieerde bronverwijzingen beschikbaar voor dit toegangsniveau.",
                st_cit_meta,
            )
        )
    else:
        for cit in memo.citations:
            loc_parts = [
                cit.file_type.upper(),
                cit.document_date.isoformat(),
                cit.category.upper(),
                _ACCESS_LABELS.get(cit.access_level, f"L{cit.access_level}"),
            ]
            if cit.page_number is not None:
                loc_parts.append(f"Pagina {cit.page_number}")
            if cit.section_title:
                loc_parts.append(cit.section_title)
            outdated_tag = (
                '  <font color="#B45309"><b>[VEROUDERD]</b></font>'
                if is_outdated_status_note(cit.status_note)
                else ""
            )

            card_inner: list[Any] = [
                Paragraph(
                    f'<font color="#132A4A">[{cit.citation_index}]</font> '
                    f"{_xml_escape(cit.title)}{outdated_tag}",
                    st_cit_title,
                ),
                Spacer(1, 0.8 * mm),
                Paragraph(_xml_escape("  ·  ".join(loc_parts)), st_cit_meta),
            ]
            if cit.quote.strip():
                card_inner.append(Spacer(1, 1.5 * mm))
                card_inner.append(
                    Paragraph(f'"{_xml_escape(cit.quote.strip())}"', st_cit_quote)
                )

            cit_table = Table([[card_inner]], colWidths=[content_w])
            cit_table.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                        ("LEFTPADDING", (0, 0), (-1, -1), 9),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(cit_table)
            story.append(Spacer(1, 2.5 * mm))

    def _on_page(canvas: Any, doc_obj: Any) -> None:
        _draw_page_chrome(canvas, doc_obj, font_reg)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buffer.getvalue()


@dataclass(frozen=True)
class ThreadPdfTurn:
    """Eén voltooide vraag-antwoordbeurt binnen een geëxporteerd gesprek."""

    question: str
    answer_markdown: str
    outdated_warning_nl: str | None = None
    rewritten_query: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class ThreadMemoInput:
    """Invoer voor het exporteren van een volledige gespreksthread naar PDF."""

    thread_title: str
    turns: list[ThreadPdfTurn]
    citations: list[VerifiedPdfCitation]
    user_display_name: str
    user_role_label: str
    user_access_level: int
    security_profile: str
    generated_at: datetime


def build_thread_memo_pdf(memo: ThreadMemoInput) -> bytes:
    """Genereer een A4 dossiernotitie voor een volledig gesprek met ontdubbelde bronnenlijst."""
    font_reg, font_bold = _ensure_pdf_fonts()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"Dossiergesprek — {memo.thread_title}",
        author="Van der Berg & De Vries Accountants B.V. (DEMO)",
    )
    content_w = A4[0] - 40 * mm

    st_header_title = ParagraphStyle(
        "ThreadHeaderTitle",
        fontName=font_bold,
        fontSize=13,
        leading=17,
        textColor=colors.white,
    )
    st_header_sub = ParagraphStyle(
        "ThreadHeaderSub",
        fontName=font_reg,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#CBD5E1"),
    )
    st_meta_label = ParagraphStyle(
        "ThreadMetaLabel",
        fontName=font_bold,
        fontSize=8,
        leading=11,
        textColor=SLATE_500,
    )
    st_meta_val = ParagraphStyle(
        "ThreadMetaVal",
        fontName=font_reg,
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE_900,
    )
    st_section = ParagraphStyle(
        "ThreadSection",
        fontName=font_bold,
        fontSize=9.5,
        leading=13,
        textColor=NAVY,
        spaceBefore=2 * mm,
        spaceAfter=2 * mm,
    )
    st_question = ParagraphStyle(
        "ThreadQuestion",
        fontName=font_bold,
        fontSize=9.3,
        leading=13.5,
        textColor=SLATE_900,
    )
    st_body = ParagraphStyle(
        "ThreadBody",
        fontName=font_reg,
        fontSize=9.2,
        leading=13.5,
        textColor=SLATE_700,
    )
    st_bullet = ParagraphStyle(
        "ThreadBullet",
        fontName=font_reg,
        fontSize=9.2,
        leading=13,
        textColor=SLATE_700,
        leftIndent=5 * mm,
    )
    st_subheading = ParagraphStyle(
        "ThreadSubheading",
        fontName=font_bold,
        fontSize=9.2,
        leading=13,
        textColor=SLATE_900,
    )
    st_warn = ParagraphStyle(
        "ThreadWarn",
        fontName=font_reg,
        fontSize=8.3,
        leading=12,
        textColor=AMBER_TEXT,
    )
    st_cit_title = ParagraphStyle(
        "ThreadCitTitle",
        fontName=font_bold,
        fontSize=8.6,
        leading=11.8,
        textColor=SLATE_900,
    )
    st_cit_meta = ParagraphStyle(
        "ThreadCitMeta",
        fontName=font_reg,
        fontSize=7.7,
        leading=10.8,
        textColor=SLATE_500,
    )
    st_cit_quote = ParagraphStyle(
        "ThreadCitQuote",
        fontName=font_reg,
        fontSize=8.1,
        leading=11.3,
        textColor=SLATE_700,
    )

    story: list[Any] = []

    # 1. Marineblauwe kantoorheader
    header_table = Table(
        [
            [Paragraph("Van der Berg &amp; De Vries Accountants B.V.", st_header_title)],
            [
                Paragraph(
                    "DOSSIERGESPREK  ·  Gegenereerd met geverifieerde bronnen  ·  "
                    "FICTIEVE DEMO-DATA",
                    st_header_sub,
                )
            ],
        ],
        colWidths=[content_w],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 11),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 0),
                ("BOTTOMPADDING", (0, 1), (0, 1), 11),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 5 * mm))

    # 2. Metagegevens
    ts_str = memo.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    class_label = _ACCESS_LABELS.get(memo.user_access_level, f"Niveau {memo.user_access_level}")
    meta_table = Table(
        [
            [
                Paragraph("Onderwerp", st_meta_label),
                Paragraph(_xml_escape(memo.thread_title), st_meta_val),
                Paragraph("Datum", st_meta_label),
                Paragraph(_xml_escape(ts_str), st_meta_val),
            ],
            [
                Paragraph("Opgesteld voor", st_meta_label),
                Paragraph(
                    _xml_escape(f"{memo.user_display_name} ({memo.user_role_label})"),
                    st_meta_val,
                ),
                Paragraph("Beurten / Niveau", st_meta_label),
                Paragraph(
                    _xml_escape(f"{len(memo.turns)} · {class_label}"),
                    st_meta_val,
                ),
            ],
        ],
        colWidths=[27 * mm, 63 * mm, 29 * mm, content_w - 119 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 5 * mm))

    # 3. Alle vraag- en antwoordbeurten
    for turn_idx, turn in enumerate(memo.turns, start=1):
        story.append(Paragraph(f"VRAAG {turn_idx}", st_section))
        q_lines: list[Any] = [Paragraph(_xml_escape(turn.question), st_question)]
        if turn.rewritten_query:
            q_lines.append(Spacer(1, 1 * mm))
            q_lines.append(
                Paragraph(
                    _xml_escape(f'Gezocht als: "{turn.rewritten_query}"'),
                    st_cit_meta,
                )
            )
        q_table = Table([[q_lines]], colWidths=[content_w])
        q_table.setStyle(
            TableStyle(
                [
                    ("LINEBEFORE", (0, 0), (0, -1), 2.5, NAVY),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(q_table)
        story.append(Spacer(1, 2.5 * mm))

        story.extend(
            _build_answer_flowables(turn.answer_markdown, st_body, st_bullet, st_subheading)
        )

        if turn.outdated_warning_nl:
            warn_table = Table(
                [
                    [
                        Paragraph(
                            f"<b>Let op — verouderde bron:</b> "
                            f"{_xml_escape(turn.outdated_warning_nl)}",
                            st_warn,
                        )
                    ]
                ],
                colWidths=[content_w],
            )
            warn_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
                        ("LINEBEFORE", (0, 0), (0, -1), 2.5, AMBER_BORDER),
                        ("LEFTPADDING", (0, 0), (-1, -1), 9),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(warn_table)
            story.append(Spacer(1, 2 * mm))

        if turn_idx < len(memo.turns):
            story.append(Spacer(1, 2 * mm))
            story.append(HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#E2E8F0")))
            story.append(Spacer(1, 2.5 * mm))

    # 4. Eén ontdubbelde, RLS-gecontroleerde bronnenlijst
    story.append(Spacer(1, 4 * mm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=BORDER))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("GEVERIFIEERDE BRONNEN (RLS-GECONTROLEERD)", st_section))

    if not memo.citations:
        story.append(
            Paragraph(
                "Geen geverifieerde bronverwijzingen beschikbaar voor dit toegangsniveau.",
                st_cit_meta,
            )
        )
    else:
        for cit in memo.citations:
            loc_parts = [
                cit.file_type.upper(),
                cit.document_date.isoformat(),
                cit.category.upper(),
                _ACCESS_LABELS.get(cit.access_level, f"L{cit.access_level}"),
            ]
            if cit.page_number is not None:
                loc_parts.append(f"Pagina {cit.page_number}")
            if cit.section_title:
                loc_parts.append(cit.section_title)
            outdated_tag = (
                '  <font color="#B45309"><b>[VEROUDERD]</b></font>'
                if is_outdated_status_note(cit.status_note)
                else ""
            )

            card_inner: list[Any] = [
                Paragraph(
                    f'<font color="#132A4A">[{cit.citation_index}]</font> '
                    f"{_xml_escape(cit.title)}{outdated_tag}",
                    st_cit_title,
                ),
                Spacer(1, 0.8 * mm),
                Paragraph(_xml_escape("  ·  ".join(loc_parts)), st_cit_meta),
            ]
            if cit.quote.strip():
                card_inner.append(Spacer(1, 1.3 * mm))
                card_inner.append(
                    Paragraph(f'"{_xml_escape(cit.quote.strip())}"', st_cit_quote)
                )

            cit_table = Table([[card_inner]], colWidths=[content_w])
            cit_table.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                        ("LEFTPADDING", (0, 0), (-1, -1), 9),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
                    ]
                )
            )
            story.append(cit_table)
            story.append(Spacer(1, 2.2 * mm))

    def _on_page(canvas: Any, doc_obj: Any) -> None:
        _draw_page_chrome(canvas, doc_obj, font_reg)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buffer.getvalue()
