"""Compute the USD cost of one API call from its token usage.

Prices are USD per 1M tokens (input, output), current as of 2026-12 from the
Anthropic pricing reference. An unknown model has an unknown cost (None) rather
than a guessed one.
"""

from __future__ import annotations

from dataclasses import dataclass

TOKENS_PER_MILLION = 1_000_000

# model id -> (input $/1M, output $/1M)
PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-6": (4.0, 20.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-fable-5": (10.0, 50.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-opus-4-5": (5.0, 25.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


@dataclass(frozen=True)
class CostBreakdown:
    model: str
    input_tokens: int
    output_tokens: int
    input_usd: float | None
    output_usd: float | None
    total_usd: float | None


def price_for(model: str) -> tuple[float, float] | None:
    """Return (input, output) $/1M rates for a model, or None if unknown."""
    return PRICES.get(model)


def usage_cost(model: str, input_tokens: int, output_tokens: int) -> CostBreakdown:
    """Compute the cost of a single call. Tokens must be non-negative."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must be non-negative")
    rates = price_for(model)
    if rates is None:
        return CostBreakdown(model, input_tokens, output_tokens, None, None, None)
    input_usd = input_tokens / TOKENS_PER_MILLION * rates[0]
    output_usd = output_tokens / TOKENS_PER_MILLION * rates[1]
    return CostBreakdown(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        input_usd=round(input_usd, 6),
        output_usd=round(output_usd, 6),
        total_usd=round(input_usd + output_usd, 6),
    )
