"""EvaluationService persists run_context and cost; unknown cost stays NULL."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.config import get_settings
from src.evaluation.service import EvaluationService


async def _record(state: dict[str, Any], **setting_overrides: Any) -> dict[str, Any]:
    settings = get_settings().model_copy(update=setting_overrides)
    service = EvaluationService(MagicMock())
    service.repo.create_generation = AsyncMock(return_value=MagicMock())
    with patch("src.evaluation.service.get_settings", return_value=settings):
        await service.record_generation(
            {"destination_id": str(uuid.uuid4()), "raw_input": "x", **state}
        )
    return service.repo.create_generation.await_args.args[0]


_USAGE = {
    "prompt_tokens": 1_000_000,
    "completion_tokens": 500_000,
    "total_tokens": 1_500_000,
    "call_count": 2,
}


@pytest.mark.asyncio
async def test_cost_and_price_basis_are_stored_together() -> None:
    data = await _record(
        {"token_usage": _USAGE, "terminal_status": "success"},
        LLM_PRICE_INPUT_PER_MILLION=Decimal("2"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("4"),
    )

    # 1.0M * 2 + 0.5M * 4 = 4
    assert data["llm_cost_estimate"] == Decimal("4")
    ctx = data["run_context"]
    assert ctx["price_basis"] == {
        "input_per_million": "2",
        "output_per_million": "4",
    }
    assert ctx["llm_cost_estimate"] == "4"
    assert ctx["terminal_status"] == "success"


@pytest.mark.asyncio
async def test_without_prices_cost_is_null_not_zero() -> None:
    data = await _record(
        {"token_usage": _USAGE},
        LLM_PRICE_INPUT_PER_MILLION=None,
        LLM_PRICE_OUTPUT_PER_MILLION=None,
    )

    assert data["llm_cost_estimate"] is None
    assert "price_basis" not in data["run_context"]
    assert "llm_cost_estimate" not in data["run_context"]


@pytest.mark.asyncio
async def test_calls_without_reported_usage_are_unknown_not_free() -> None:
    data = await _record(
        {
            "token_usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "call_count": 3,
            }
        },
        LLM_PRICE_INPUT_PER_MILLION=Decimal("2"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("4"),
    )

    assert data["llm_cost_estimate"] is None


@pytest.mark.asyncio
async def test_a_price_change_does_not_alter_an_already_built_row() -> None:
    state = {"token_usage": _USAGE}
    first = await _record(
        state,
        LLM_PRICE_INPUT_PER_MILLION=Decimal("2"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("4"),
    )
    snapshot = (first["llm_cost_estimate"], dict(first["run_context"]["price_basis"]))

    second = await _record(
        state,
        LLM_PRICE_INPUT_PER_MILLION=Decimal("10"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("10"),
    )

    # The earlier row still carries the prices it was computed from.
    assert (first["llm_cost_estimate"], first["run_context"]["price_basis"]) == snapshot
    assert second["llm_cost_estimate"] == Decimal("15")
    assert second["run_context"]["price_basis"]["input_per_million"] == "10"


@pytest.mark.asyncio
async def test_run_id_and_zero_price_flow_into_the_row() -> None:
    data = await _record(
        {"token_usage": _USAGE, "run_id": "r-1"},
        LLM_PRICE_INPUT_PER_MILLION=Decimal("0"),
        LLM_PRICE_OUTPUT_PER_MILLION=Decimal("0"),
    )

    # A deliberate zero price is a real value: cost 0, not unknown.
    assert data["llm_cost_estimate"] == Decimal("0")
    assert data["run_context"]["run_id"] == "r-1"
