"""LLM cost accounting — pure, no I/O, no provider SDK.

Prices are operator input (settings). Nothing here knows a provider, a model or a
currency. Unknown stays unknown: a missing price or missing usage gives ``None``,
never ``Decimal(0)``. A price the operator set to 0 is a real free-tier value.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

# Prices in settings are expressed per million tokens.
_TOKENS_PER_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class LLMPrices:
    """Operator-supplied prices per million tokens. Both are always present."""

    input_per_million: Decimal
    output_per_million: Decimal

    def as_basis(self) -> dict[str, str]:
        """JSON-safe record of the prices used, stored next to the cost."""
        return {
            "input_per_million": str(self.input_per_million),
            "output_per_million": str(self.output_per_million),
        }


def prices_from_settings(settings: Any) -> LLMPrices | None:
    """Both prices set -> LLMPrices; either unset (or not a Decimal) -> None."""
    input_price = getattr(settings, "LLM_PRICE_INPUT_PER_MILLION", None)
    output_price = getattr(settings, "LLM_PRICE_OUTPUT_PER_MILLION", None)
    if not isinstance(input_price, Decimal) or not isinstance(output_price, Decimal):
        return None
    return LLMPrices(input_per_million=input_price, output_per_million=output_price)


def _count(usage: Mapping[str, Any], key: str) -> int | None:
    """A non-negative integer count, or None when absent or not usable."""
    if key not in usage:
        return None
    value = usage[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def compute_cost(
    usage: Mapping[str, Any] | None,
    prices: LLMPrices | None,
) -> Decimal | None:
    """Cost of one generation, or None when it cannot be known.

    None when: no prices, no usage, a prompt or completion count is absent, or the
    gateway made calls but the provider reported no tokens at all (usage missing,
    which would otherwise read as a free generation).
    """
    if prices is None or not isinstance(usage, Mapping):
        return None
    prompt_tokens = _count(usage, "prompt_tokens")
    completion_tokens = _count(usage, "completion_tokens")
    if prompt_tokens is None or completion_tokens is None:
        return None
    calls = _count(usage, "call_count") or 0
    if calls > 0 and prompt_tokens + completion_tokens == 0:
        return None
    return (
        Decimal(prompt_tokens) * prices.input_per_million
        + Decimal(completion_tokens) * prices.output_per_million
    ) / _TOKENS_PER_MILLION
