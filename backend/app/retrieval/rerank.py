"""Deterministische 2-staps reranker met actualiteits- en jaartalweging.

Herordent een door PostgreSQL RLS/SQL vooraf gefilterde kandidatenlijst zonder
extra taalmodelaanroep (snel, reproduceerbaar en 0 extra API-kosten).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from typing import Protocol

_OUTDATED_STATUS_RE = re.compile(
    r"(verouderd|vervangen|ingetrokken|historisch|niet meer geldig)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[A-Za-z0-9À-ÿ]+(?:[-.,][A-Za-z0-9À-ÿ]+)*")
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_HISTORICAL_INTENT_RE = re.compile(
    r"\b(verouderd\w*|oud|oude|vroeger|destijds|historisch\w*|voorlopig\w*)\b",
    re.IGNORECASE,
)
_DUTCH_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "het",
        "een",
        "van",
        "en",
        "in",
        "op",
        "te",
        "is",
        "wat",
        "hoe",
        "wie",
        "waar",
        "wanneer",
        "welke",
        "voor",
        "met",
        "aan",
        "bij",
        "om",
        "tot",
        "uit",
        "over",
        "onder",
        "naar",
        "als",
        "dan",
        "ook",
        "niet",
        "geen",
        "wel",
        "zijn",
        "was",
        "worden",
        "wordt",
        "kan",
        "mag",
        "moet",
        "dat",
        "die",
        "dit",
        "deze",
        "er",
        "zo",
        "per",
        "mijn",
        "ons",
        "onze",
        "hun",
        "ik",
        "wij",
        "we",
        "je",
        "u",
        "ze",
    }
)


class RerankCandidate(Protocol):
    """Minimale structuur die een retrieval-kandidaat nodig heeft voor reranking."""

    @property
    def title(self) -> str: ...

    @property
    def section_title(self) -> str | None: ...

    @property
    def content(self) -> str: ...

    @property
    def document_date(self) -> date: ...

    @property
    def status_note(self) -> str | None: ...

    @property
    def rrf_score(self) -> float: ...


def _is_outdated(status_note: str | None) -> bool:
    if not status_note:
        return False
    return bool(_OUTDATED_STATUS_RE.search(status_note))


def _query_tokens(query: str) -> list[str]:
    tokens: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN_RE.findall(query):
        tok = raw.strip(".,-").lower()
        if len(tok) < 2 or tok in _DUTCH_STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        tokens.append(tok)
    return tokens


def rerank_candidates[T: RerankCandidate](
    query: str,
    candidates: Sequence[T],
    *,
    top_k: int,
) -> list[T]:
    """Herorden RRF-kandidaten deterministisch en retourneer de sterkste `top_k`."""
    if len(candidates) <= 1 or top_k <= 0:
        return list(candidates[: max(0, top_k)])

    tokens = _query_tokens(query)
    explicit_years = set(_YEAR_RE.findall(query))
    max_doc_year = max(c.document_date.year for c in candidates)
    explicit_older_year = any(int(y) < max_doc_year for y in explicit_years)
    asks_historical = bool(_HISTORICAL_INTENT_RE.search(query)) or explicit_older_year

    max_rrf = max((c.rrf_score for c in candidates), default=0.0)
    rrf_denom = max_rrf if max_rrf > 0 else 1.0

    min_ord = min(c.document_date.toordinal() for c in candidates)
    max_ord = max(c.document_date.toordinal() for c in candidates)
    ord_span = max_ord - min_ord

    scored: list[tuple[float, float, date, T]] = []
    for cand in candidates:
        rrf_norm = cand.rrf_score / rrf_denom
        title_sec_lower = f"{cand.title} {cand.section_title or ''}".lower()
        body_lower = cand.content.lower()

        if tokens:
            title_hits = sum(1 for tok in tokens if tok in title_sec_lower)
            title_overlap = title_hits / len(tokens)

            body_weight_total = 0.0
            body_weight_hit = 0.0
            for tok in tokens:
                w = 1.5 if any(ch.isdigit() for ch in tok) else 1.0
                body_weight_total += w
                if tok in body_lower or tok in title_sec_lower:
                    body_weight_hit += w
            body_overlap = body_weight_hit / body_weight_total if body_weight_total > 0 else 0.0
        else:
            title_overlap = 0.0
            body_overlap = 0.0

        year_adj = 0.0
        matched_explicit_year = False
        if explicit_years:
            doc_year_str = str(cand.document_date.year)
            title_years = set(_YEAR_RE.findall(title_sec_lower))
            if doc_year_str in explicit_years or bool(title_years & explicit_years):
                year_adj = 0.10
                matched_explicit_year = True
            elif title_years and not (title_years & explicit_years):
                year_adj = -0.08
            elif doc_year_str not in explicit_years:
                year_adj = -0.04

        outdated_adj = 0.0
        if _is_outdated(cand.status_note) and not asks_historical and not matched_explicit_year:
            outdated_adj = -0.10

        recency_adj = 0.0
        if not asks_historical and ord_span > 0:
            recency_adj = 0.04 * ((cand.document_date.toordinal() - min_ord) / ord_span)

        final_score = (
            0.62 * rrf_norm
            + 0.16 * title_overlap
            + 0.12 * body_overlap
            + year_adj
            + outdated_adj
            + recency_adj
        )
        scored.append((final_score, cand.rrf_score, cand.document_date, cand))

    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[3] for item in scored[:top_k]]
