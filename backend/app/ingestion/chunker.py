"""Structuurbewuste chunker die pagina- en sectiegrenzen respecteert."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from app.ingestion.parsers import ParsedSegment

TARGET_CHUNK_CHARS = 1400
MAX_CHUNK_CHARS = 1800
OVERLAP_CHARS = 200

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ChunkDraft:
    """Voorlopige chunk klaar voor opslag in document_chunks."""

    chunk_index: int
    title: str
    page_number: int | None
    section_title: str | None
    document_date: date
    access_level: int
    content: str
    token_estimate: int


def estimate_tokens(text: str) -> int:
    """Conservatieve token-schatting (~4 tekens per token voor Nederlands)."""
    return max(1, (len(text) + 3) // 4)


def _split_long_unit(unit: str, max_chars: int) -> list[str]:
    """Splits een uitzonderlijk lang tekstblok eerst op zinnen en daarna op lengte."""
    if len(unit) <= max_chars:
        return [unit]

    sentences = _SENTENCE_SPLIT_RE.split(unit)
    parts: list[str] = []
    current = ""

    for sentence in sentences:
        sent = sentence.strip()
        if not sent:
            continue
        if len(sent) > max_chars:
            if current:
                parts.append(current)
                current = ""
            start = 0
            while start < len(sent):
                end = min(start + max_chars, len(sent))
                parts.append(sent[start:end].strip())
                if end == len(sent):
                    break
                start = max(end - OVERLAP_CHARS, start + 1)
            continue

        candidate = f"{current} {sent}".strip() if current else sent
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                parts.append(current)
            current = sent

    if current:
        parts.append(current)
    return parts


def _split_segment_text(text: str) -> list[str]:
    """Splits één pagina/sectie in chunks met gecontroleerde overlap."""
    if len(text) <= MAX_CHUNK_CHARS:
        return [text]

    raw_paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    units: list[str] = []
    for para in raw_paragraphs:
        units.extend(_split_long_unit(para, MAX_CHUNK_CHARS))

    chunks: list[str] = []
    current = ""

    for unit in units:
        candidate = f"{current}\n\n{unit}".strip() if current else unit
        if len(candidate) <= TARGET_CHUNK_CHARS or (
            not current and len(candidate) <= MAX_CHUNK_CHARS
        ):
            current = candidate
            continue

        if len(candidate) <= MAX_CHUNK_CHARS and len(current) < TARGET_CHUNK_CHARS:
            current = candidate
            continue

        if current:
            chunks.append(current)
            tail = current[-OVERLAP_CHARS:].strip()
            overlap_start = tail.find(" ")
            overlap = tail[overlap_start + 1 :].strip() if overlap_start != -1 else tail
            with_overlap = f"{overlap}\n\n{unit}".strip() if overlap else unit
            current = with_overlap if len(with_overlap) <= MAX_CHUNK_CHARS else unit
        else:
            current = unit

    if current:
        chunks.append(current)
    return chunks


def chunk_segments(
    segments: list[ParsedSegment],
    *,
    title: str,
    document_date: date,
    access_level: int,
) -> list[ChunkDraft]:
    """Zet geparsede segmenten om in chunks zonder pagina- of sectiegrenzen te mengen."""
    drafts: list[ChunkDraft] = []
    chunk_index = 0

    for segment in segments:
        for chunk_text in _split_segment_text(segment.text):
            cleaned = chunk_text.strip()
            if not cleaned:
                continue
            drafts.append(
                ChunkDraft(
                    chunk_index=chunk_index,
                    title=title,
                    page_number=segment.page_number,
                    section_title=segment.section_title,
                    document_date=document_date,
                    access_level=access_level,
                    content=cleaned,
                    token_estimate=estimate_tokens(cleaned),
                )
            )
            chunk_index += 1

    return drafts
