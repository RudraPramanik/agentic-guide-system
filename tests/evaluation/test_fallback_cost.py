"""Per-model cost for fallback calls (4.5). Pure: hand-built ledger and settings."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from src.config import FallbackModel
from src.core.llm.cost import LLMPrices
from src.evaluation.run_context import (
    build_run_context,
    call_price,
    generation_cost,
    soft_fallback_reasons,
)

PRIMARY = "nvidia_nim/primary-model"
PRIMARY_PRICE = LLMPrices(
    input_per_million=Decimal(1),
    output_per_million=Decimal(2),
)


def _fallback(model: str, **prices: str) -> FallbackModel:
    return FallbackModel(
        model=model,
        api_key_setting="GROQ_API_KEY",
        **{key: Decimal(value) for key, value in prices.items()},
    )


def _settings(*fallbacks: FallbackModel) -> SimpleNamespace:
    return SimpleNamespace(
        LLM_MODEL=PRIMARY,
        LLM_FALLBACK_MODELS=list(fallbacks),
        ROUTING_BACKEND="haversine",
    )


def _call(model: str, prompt: int, completion: int, *, fallback: bool = False) -> dict:
    return {
        "model": model,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "fallback": fallback,
    }


def test_primary_only_ledger_is_priced_at_the_primary_rate() -> None:
    state = {"llm_calls": [_call(PRIMARY, 1_000_000, 0)]}
    cost, unpriced = generation_cost(_settings(), state, PRIMARY_PRICE)
    assert cost == Decimal(1)
    assert unpriced == []


def test_priced_fallback_is_counted_at_its_own_rate() -> None:
    groq = _fallback(
        "groq/llama-x",
        input_price_per_million="0.5",
        output_price_per_million="4",
    )
    state = {
        "llm_calls": [
            _call(PRIMARY, 1_000_000, 0),
            _call("groq/llama-x", 0, 1_000_000, fallback=True),
        ]
    }
    cost, unpriced = generation_cost(_settings(groq), state, PRIMARY_PRICE)
    assert cost == Decimal(1) + Decimal(4)
    assert unpriced == []


def test_unpriced_fallback_makes_the_cost_unknown_not_zero() -> None:
    groq = _fallback("groq/llama-x")
    state = {
        "llm_calls": [
            _call(PRIMARY, 1_000_000, 0),
            _call("groq/llama-x", 500_000, 500_000, fallback=True),
        ]
    }
    cost, unpriced = generation_cost(_settings(groq), state, PRIMARY_PRICE)
    assert cost is None
    assert unpriced == ["groq/llama-x"]


def test_fallback_is_never_priced_with_the_primary_rate() -> None:
    groq = _fallback("groq/llama-x")
    assert call_price(_settings(groq), "groq/llama-x", PRIMARY_PRICE) is None
    assert call_price(_settings(groq), PRIMARY, PRIMARY_PRICE) is PRIMARY_PRICE


def test_unconfigured_model_keeps_the_primary_price_as_before() -> None:
    assert call_price(_settings(), "some/other", PRIMARY_PRICE) is PRIMARY_PRICE


def test_without_a_ledger_the_single_price_path_is_unchanged() -> None:
    state = {"token_usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}
    cost, unpriced = generation_cost(_settings(), state, PRIMARY_PRICE)
    assert cost == Decimal(1)
    assert unpriced == []


def test_no_prices_and_no_ledger_is_unknown() -> None:
    state = {"token_usage": {"prompt_tokens": 10, "completion_tokens": 10}}
    assert generation_cost(_settings(), state, None) == (None, [])


def test_run_context_omits_the_cost_and_names_the_unpriced_model() -> None:
    groq = _fallback("groq/llama-x")
    state = {
        "llm_calls": [_call("groq/llama-x", 10, 10, fallback=True)],
        "llm_model": "groq/llama-x",
        "llm_fallback_used": True,
    }
    ctx = build_run_context(_settings(groq), state, "success", PRIMARY_PRICE)
    assert "llm_cost_estimate" not in ctx
    assert ctx["llm_unpriced_models"] == ["groq/llama-x"]
    assert ctx["model"] == "groq/llama-x"
    assert ctx["soft_fallbacks"] == ["llm_fallback"]


def test_run_context_records_the_price_basis_of_a_priced_fallback() -> None:
    groq = _fallback(
        "groq/llama-x",
        input_price_per_million="0.5",
        output_price_per_million="4",
    )
    state = {
        "llm_calls": [
            _call(PRIMARY, 1_000_000, 0),
            _call("groq/llama-x", 0, 1_000_000, fallback=True),
        ],
        "llm_model": "groq/llama-x",
        "llm_fallback_used": True,
    }
    ctx = build_run_context(_settings(groq), state, "success", PRIMARY_PRICE)
    assert Decimal(ctx["llm_cost_estimate"]) == Decimal(5)
    assert "llm_unpriced_models" not in ctx
    assert ctx["price_basis_by_model"] == {
        "groq/llama-x": {"input_per_million": "0.5", "output_per_million": "4"}
    }


def test_primary_only_run_has_no_fallback_price_basis_or_fallback_reason() -> None:
    state = {"llm_calls": [_call(PRIMARY, 10, 10)], "llm_fallback_used": False}
    ctx = build_run_context(_settings(), state, "success", PRIMARY_PRICE)
    assert "price_basis_by_model" not in ctx
    assert ctx["soft_fallbacks"] == []


def test_fallback_answer_is_a_named_soft_fallback() -> None:
    assert soft_fallback_reasons({"llm_fallback_used": True}) == ["llm_fallback"]
    assert soft_fallback_reasons({"llm_fallback_used": False}) == []
