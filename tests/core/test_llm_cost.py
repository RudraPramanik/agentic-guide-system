"""Pure cost accounting: hand-computed values, unknown never becomes zero."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.core.llm.cost import LLMPrices, compute_cost, prices_from_settings

PRICES = LLMPrices(input_per_million=Decimal("2"), output_per_million=Decimal("10"))


def test_cost_matches_hand_computation() -> None:
    # 1,500,000 prompt * 2 / 1e6 = 3 ; 500,000 completion * 10 / 1e6 = 5
    usage = {
        "prompt_tokens": 1_500_000,
        "completion_tokens": 500_000,
        "total_tokens": 2_000_000,
        "call_count": 3,
    }
    assert compute_cost(usage, PRICES) == Decimal("8")


def test_cost_is_exact_decimal_not_float() -> None:
    prices = LLMPrices(Decimal("0.1"), Decimal("0.2"))
    usage = {"prompt_tokens": 3, "completion_tokens": 3}
    # (3 * 0.1 + 3 * 0.2) / 1e6 = 0.0000009 — float would drift.
    assert compute_cost(usage, prices) == Decimal("0.0000009")


def test_missing_completion_count_is_unknown() -> None:
    assert compute_cost({"prompt_tokens": 100}, PRICES) is None


def test_missing_prompt_count_is_unknown() -> None:
    assert compute_cost({"completion_tokens": 100}, PRICES) is None


def test_no_usage_is_unknown() -> None:
    assert compute_cost(None, PRICES) is None
    assert compute_cost({}, PRICES) is None


def test_no_prices_is_unknown_not_zero() -> None:
    usage = {"prompt_tokens": 100, "completion_tokens": 100}
    assert compute_cost(usage, None) is None


def test_deliberate_zero_price_is_zero_and_priced() -> None:
    free = LLMPrices(Decimal("0"), Decimal("0"))
    usage = {"prompt_tokens": 1000, "completion_tokens": 1000, "call_count": 2}
    cost = compute_cost(usage, free)
    assert cost == Decimal("0")
    assert cost is not None


def test_calls_made_but_provider_reported_no_tokens_is_unknown() -> None:
    # Usage absent from the provider response collapses to zeros in the gateway.
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "call_count": 2}
    assert compute_cost(usage, PRICES) is None


def test_zero_tokens_with_no_calls_is_zero() -> None:
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "call_count": 0}
    assert compute_cost(usage, PRICES) == Decimal("0")


@pytest.mark.parametrize("bad", [-1, 1.5, "7", True, None])
def test_unusable_counts_are_unknown(bad) -> None:
    assert compute_cost({"prompt_tokens": bad, "completion_tokens": 5}, PRICES) is None


def test_basis_is_json_safe_strings() -> None:
    assert PRICES.as_basis() == {
        "input_per_million": "2",
        "output_per_million": "10",
    }


def test_prices_from_settings_requires_both() -> None:
    both = SimpleNamespace(
        LLM_PRICE_INPUT_PER_MILLION=Decimal("1"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("2"),
    )
    assert prices_from_settings(both) == LLMPrices(Decimal("1"), Decimal("2"))

    only_input = SimpleNamespace(
        LLM_PRICE_INPUT_PER_MILLION=Decimal("1"),
        LLM_PRICE_OUTPUT_PER_MILLION=None,
    )
    assert prices_from_settings(only_input) is None
    assert prices_from_settings(SimpleNamespace()) is None


def test_prices_from_settings_keeps_zero_distinct_from_unset() -> None:
    zero = SimpleNamespace(
        LLM_PRICE_INPUT_PER_MILLION=Decimal("0"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("0"),
    )
    assert prices_from_settings(zero) == LLMPrices(Decimal("0"), Decimal("0"))


def test_prices_from_settings_ignores_non_decimal_stand_ins() -> None:
    # A MagicMock-style settings stand-in must not be read as a price.
    stand_in = SimpleNamespace(
        LLM_PRICE_INPUT_PER_MILLION="2",
        LLM_PRICE_OUTPUT_PER_MILLION=2.0,
    )
    assert prices_from_settings(stand_in) is None
