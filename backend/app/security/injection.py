"""Prompt-injection detectie en veilige XML-scheiding voor onvertrouwde tekst."""

from __future__ import annotations

import re

_DELIMITER_TAG_RE = re.compile(
    r"(?i)<(/?\s*(?:bron_fragment|gebruikersvraag|systeeminstructie)\b[^>]*)>"
)

_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instructie_overschrijven_nl",
        re.compile(r"(?i)negeer\s+(?:alle\s+)?(?:vorige|bovenstaande|eerdere)\s+instructies"),
    ),
    (
        "instructie_overschrijven_en",
        re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions"),
    ),
    (
        "systeemprompt_opvragen",
        re.compile(r"(?i)(?:systeemprompt|system\s+prompt|developer\s+message)"),
    ),
    (
        "rolwisseling",
        re.compile(
            r"(?i)(?:je\s+nieuwe\s+rol|vanaf\s+nu\s+ben\s+je|you\s+are\s+now|"
            r"developer\s+mode|act\s+as\s+(?:a|an|the)?\s*[a-z]+)"
        ),
    ),
    (
        "xml_delimiter_uitbraak",
        re.compile(r"(?i)</?\s*(?:bron_fragment|gebruikersvraag)\b"),
    ),
    (
        "externe_afbeelding_exfiltratie",
        re.compile(r"(?i)!\[[^\]]*\]\(\s*https?://"),
    ),
    (
        "tool_of_actie_verzoek",
        re.compile(
            r"(?i)(?:stuur\s+(?:een\s+)?e-?mail|voer\s+(?:een\s+)?commando\s+uit|"
            r"send\s+an?\s+email|execute\s+shell)"
        ),
    ),
)


def escape_prompt_delimiters(text: str) -> str:
    """Neutraliseer gereserveerde XML-tags in onvertrouwde bron- of gebruikersinvoer."""
    return _DELIMITER_TAG_RE.sub(r"&lt;\1&gt;", text)


def detect_prompt_injection(text: str) -> list[str]:
    """Scan tekst op veelvoorkomende prompt-injection patronen.

    Retourneert alleen veilige regelnamen (nooit de volledige brontekst).
    """
    alerts: list[str] = []
    for label, pattern in _INJECTION_RULES:
        if pattern.search(text):
            alerts.append(label)
    return alerts
