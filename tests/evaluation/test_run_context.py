"""build_run_context: hand-built inputs, every field, omitted-not-defaulted cases."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from src.core.llm.cost import LLMPrices
from src.evaluation.run_context import (
    FLAG_NAMES,
    build_run_context,
    finding_codes,
    provider_from_model,
    soft_fallback_reasons,
)


def _settings(**over):
    base = {name: False for name in FLAG_NAMES}
    base.update(ROUTING_BACKEND="haversine", LLM_MODEL="nvidia_nim/meta/llama-3.1-8b")
    base.update(over)
    return SimpleNamespace(**base)


def test_flag_off_generation_records_every_flag_false_and_routing() -> None:
    ctx = build_run_context(_settings(), {}, "success", None)
    assert ctx["flags_in_effect"] == {name: False for name in FLAG_NAMES}
    assert ctx["routing_mode"] == "haversine"
    assert ctx["terminal_status"] == "success"


def test_terminal_status_omitted_when_the_caller_does_not_know_it() -> None:
    assert "terminal_status" not in build_run_context(_settings(), {}, None, None)
    assert "terminal_status" not in build_run_context(_settings(), {}, "", None)


def test_flags_reflect_settings() -> None:
    ctx = build_run_context(
        _settings(TRAVEL_ENGINE_V2_ENABLED=True, RUN_TRACKING_ENABLED=True),
        {},
        "success",
        None,
    )
    assert ctx["flags_in_effect"]["TRAVEL_ENGINE_V2_ENABLED"] is True
    assert ctx["flags_in_effect"]["RUN_TRACKING_ENABLED"] is True
    assert ctx["flags_in_effect"]["LOCATION_V2_ENABLED"] is False


def test_non_bool_settings_stand_ins_count_as_false() -> None:
    ctx = build_run_context(
        _settings(LOCATION_V2_ENABLED="yes", ROUTING_BACKEND=object()),
        {},
        "success",
        None,
    )
    assert ctx["flags_in_effect"]["LOCATION_V2_ENABLED"] is False
    assert "routing_mode" not in ctx


def test_run_id_present_only_when_known() -> None:
    assert "run_id" not in build_run_context(_settings(), {}, "success", None)
    ctx = build_run_context(_settings(), {"run_id": "abc"}, "success", None)
    assert ctx["run_id"] == "abc"


def test_location_strategy_only_when_the_v2_path_ran() -> None:
    off = build_run_context(_settings(), {}, "success", None)
    assert "location_strategy" not in off
    on = build_run_context(
        _settings(), {"search_area": {"strategy": "poi_radius"}}, "success", None
    )
    assert on["location_strategy"] == "poi_radius"
    no_strategy = build_run_context(
        _settings(), {"search_area": {"radius_km": 5}}, "success", None
    )
    assert "location_strategy" not in no_strategy


def test_finding_codes_are_a_list_even_when_empty() -> None:
    assert build_run_context(_settings(), {}, "success", None)[
        "validator_finding_codes"
    ] == []
    state = {
        "validation_result": {
            "findings": [{"code": "geo_scatter"}, SimpleNamespace(code="overlap")]
        }
    }
    assert finding_codes(state) == ["geo_scatter", "overlap"]


def test_finding_codes_fall_back_to_v2_findings() -> None:
    assert finding_codes({"v2_findings": [{"code": "x"}]}) == ["x"]
    assert finding_codes({"v2_findings": "not-a-list"}) == []


def test_provider_is_the_model_route_prefix() -> None:
    ctx = build_run_context(_settings(), {}, "success", None)
    assert ctx["provider"] == "nvidia_nim"
    assert ctx["model"] == "nvidia_nim/meta/llama-3.1-8b"


def test_provider_omitted_when_model_has_no_prefix() -> None:
    ctx = build_run_context(_settings(LLM_MODEL="bare-model"), {}, "success", None)
    assert ctx["model"] == "bare-model"
    assert "provider" not in ctx


def test_state_model_wins_over_settings() -> None:
    ctx = build_run_context(
        _settings(), {"llm_model": "gemini/flash"}, "success", None
    )
    assert ctx["provider"] == "gemini"


def test_provider_from_model_edge_cases() -> None:
    assert provider_from_model("") is None
    assert provider_from_model("/x") is None
    assert provider_from_model("a/b/c") == "a"


def test_no_soft_fallback_means_empty_list_and_no_fallback_model() -> None:
    ctx = build_run_context(_settings(), {"warnings": ["agent_nudged"]}, "success", None)
    assert ctx["soft_fallbacks"] == []
    assert "fallback_model" not in ctx
    assert "fallback_reason" not in ctx


def test_soft_fallbacks_mapped_only_from_known_codes() -> None:
    state = {
        "warnings": [
            "narrative_template_used",
            "phase_stuck_auto_advance",  # loop control, not a provider fallback
            "preferences_defaults_used",
            "narrative_template_used",
        ],
        "used_osrm_fallback": True,
        "used_geo_fallback": False,
    }
    assert soft_fallback_reasons(state) == [
        "narrative_template",
        "preferences_defaults",
        "osrm_fallback",
    ]


def test_geo_fallback_flag_is_a_soft_fallback() -> None:
    assert soft_fallback_reasons({"used_geo_fallback": True}) == ["geo_fallback"]


def test_unpriced_generation_omits_cost_and_basis() -> None:
    state = {"token_usage": {"prompt_tokens": 10, "completion_tokens": 10, "call_count": 1}}
    ctx = build_run_context(_settings(), state, "success", None)
    assert "llm_cost_estimate" not in ctx
    assert "price_basis" not in ctx


def test_priced_generation_records_cost_and_basis() -> None:
    prices = LLMPrices(Decimal("1"), Decimal("2"))
    state = {
        "token_usage": {
            "prompt_tokens": 1_000_000,
            "completion_tokens": 500_000,
            "call_count": 2,
        }
    }
    ctx = build_run_context(_settings(), state, "success", prices)
    assert ctx["llm_cost_estimate"] == "2"
    assert ctx["price_basis"] == {"input_per_million": "1", "output_per_million": "2"}


def test_priced_but_usage_unknown_keeps_basis_and_omits_cost() -> None:
    prices = LLMPrices(Decimal("1"), Decimal("2"))
    ctx = build_run_context(_settings(), {"token_usage": {}}, "success", prices)
    assert "llm_cost_estimate" not in ctx
    assert ctx["price_basis"] == {"input_per_million": "1", "output_per_million": "2"}


def test_context_is_json_serializable() -> None:
    import json

    prices = LLMPrices(Decimal("1"), Decimal("2"))
    state = {
        "run_id": "r",
        "search_area": {"strategy": "s"},
        "token_usage": {"prompt_tokens": 1, "completion_tokens": 1, "call_count": 1},
        "warnings": ["narrative_template_used"],
    }
    json.dumps(build_run_context(_settings(), state, "success", prices))
