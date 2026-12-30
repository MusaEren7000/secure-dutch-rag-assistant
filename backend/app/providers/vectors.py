"""Hulpfuncties voor vectorvalidatie, L2-normalisatie en pgvector-formatting."""

from __future__ import annotations

import math
from collections.abc import Sequence

from app.providers.errors import ProviderResponseError


def ensure_normalized_vector(
    vec: Sequence[float],
    expected_dim: int,
    *,
    tolerance: float = 1e-3,
) -> tuple[list[float], bool]:
    """Valideer dimensie/getallen en normaliseer naar L2-lengte 1.0 indien nodig.

    Retourneert (genormaliseerde_vector, was_al_genormaliseerd).
    """
    if len(vec) != expected_dim:
        raise ProviderResponseError(
            f"Ongeldige vectordimensie ontvangen: verwacht {expected_dim}, kreeg {len(vec)}."
        )

    floats = [float(x) for x in vec]
    if any(not math.isfinite(x) for x in floats):
        raise ProviderResponseError("De ontvangen embedding bevat ongeldige getallen (NaN/Inf).")

    norm = math.sqrt(sum(x * x for x in floats))
    if norm <= 1e-12:
        raise ProviderResponseError("De ontvangen embedding is een nulvector.")

    was_already_normalized = abs(norm - 1.0) <= tolerance
    if abs(norm - 1.0) > 1e-6:
        floats = [x / norm for x in floats]

    return floats, was_already_normalized


def format_pgvector_literal(vec: Sequence[float]) -> str:
    """Converteer een float-vector naar een canonieke pgvector tekstliteral."""
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"
