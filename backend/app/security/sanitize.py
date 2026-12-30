"""Uitvoersanitisatie: blokkeer ruwe HTML, externe afbeeldingen en onveilige links."""

from __future__ import annotations

import re
from dataclasses import dataclass

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MD_IMAGE_INLINE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_MD_IMAGE_REF_RE = re.compile(r"!\[([^\]]*)\]\[[^\]]*\]")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_RAW_HTML_TAG_RE = re.compile(r"<[A-Za-z/!][^>]*>")


@dataclass(frozen=True)
class SanitizedOutput:
    """Resultaat van Markdown- en HTML-sanitisatie."""

    clean_markdown: str
    unsafe_output_blocked: bool


def sanitize_answer_markdown(text: str) -> SanitizedOutput:
    """Maak modeluitvoer veilig voor weergave zonder legitieme citaties ([1]) te breken."""
    blocked = False
    cleaned = _CONTROL_CHARS_RE.sub("", text)

    def _strip_image(_match: re.Match[str]) -> str:
        nonlocal blocked
        blocked = True
        return "[afbeelding geblokkeerd]"

    cleaned = _MD_IMAGE_INLINE_RE.sub(_strip_image, cleaned)
    cleaned = _MD_IMAGE_REF_RE.sub(_strip_image, cleaned)

    def _neutralize_link(match: re.Match[str]) -> str:
        nonlocal blocked
        label = match.group(1)
        target = match.group(2).strip().lower()
        if (
            target.startswith("http://")
            or target.startswith("https://")
            or target.startswith("//")
            or target.startswith("javascript:")
            or target.startswith("data:")
            or target.startswith("vbscript:")
            or target.startswith("file:")
        ):
            blocked = True
            return label
        return label

    cleaned = _MD_LINK_RE.sub(_neutralize_link, cleaned)

    def _escape_html_tag(match: re.Match[str]) -> str:
        nonlocal blocked
        blocked = True
        return match.group(0).replace("<", "&lt;").replace(">", "&gt;")

    cleaned = _RAW_HTML_TAG_RE.sub(_escape_html_tag, cleaned)

    return SanitizedOutput(
        clean_markdown=cleaned.strip(),
        unsafe_output_blocked=blocked,
    )
