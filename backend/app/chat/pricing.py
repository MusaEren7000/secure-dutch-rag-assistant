"""Kostencalculatie op basis van officiële Gemini-tarieven (per 1M tokens)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

# Tarieven geverifieerd tegen ai.google.dev/gemini-api/docs/pricing (Dec 2026 / vanaf jan 2027).
_MODEL_RATES_PER_1M_USD: dict[str, tuple[Decimal, Decimal]] = {
    "gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50")),
    "gemini-helium": (Decimal("1.50"), Decimal("7.50")),
    "gemini-3.8-flash": (Decimal("1.50"), Decimal("7.50")),
    "gemini-embedding-2": (Decimal("0.20"), Decimal("0.00")),
    "gemini-embedding-001": (Decimal("0.15"), Decimal("0.00")),
}

_ONE_MILLION = Decimal("1000000")
_QUANT = Decimal("0.000001")


def calculate_call_cost_usd(
    provider: str,
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    thinking_tokens: int = 0,
    *,
    gemini_billing_tier: Literal["free", "paid"] = "free",
) -> tuple[Decimal, Decimal]:
    """Bereken (gefactureerde_kosten_usd, paid_tier_equivalent_usd).

    Op de Google AI Studio Free Tier en bij lokaal Ollama is billed_cost_usd altijd $0.00.
    """
    normalized_provider = provider.strip().lower()
    if normalized_provider == "ollama":
        return Decimal("0.000000"), Decimal("0.000000")

    rates = _MODEL_RATES_PER_1M_USD.get(model_name.strip().lower())
    if rates is None:
        return Decimal("0.000000"), Decimal("0.000000")

    in_rate, out_rate = rates
    billable_output = max(0, output_tokens) + max(0, thinking_tokens)
    paid_equiv = (
        (Decimal(max(0, input_tokens)) * in_rate / _ONE_MILLION)
        + (Decimal(billable_output) * out_rate / _ONE_MILLION)
    ).quantize(_QUANT)

    if gemini_billing_tier == "free":
        return Decimal("0.000000"), paid_equiv
    return paid_equiv, paid_equiv
