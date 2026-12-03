"""Named soft fallbacks on the generate path.

A soft fallback is a degradation the planner survives: default preferences, a template
narrative, a default tool pick, a geo or routing fallback, or a fallback LLM model
answering in place of the primary. The fallback model reason is set by the gateway
ledger (``llm_fallback_used``), not by a node warning.

Pure constants. Nodes emit the warning codes; the evaluation domain reads them.
Keeping them in ``core`` lets both sides depend on one definition without
``evaluation`` importing ``planner``.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

# Warning codes written to ``TravelState["warnings"]``.
WARNING_PREFERENCES_DEFAULTS = "preferences_defaults_used"
WARNING_NARRATIVE_TEMPLATE = "narrative_template_used"
# Already emitted by the agent node before this change.
WARNING_AGENT_DEFAULT_TOOL = "agent_no_tool_call_default_used"

# warning code -> fallback reason recorded in run context.
SOFT_FALLBACK_WARNINGS: Mapping[str, str] = MappingProxyType(
    {
        WARNING_PREFERENCES_DEFAULTS: "preferences_defaults",
        WARNING_NARRATIVE_TEMPLATE: "narrative_template",
        WARNING_AGENT_DEFAULT_TOOL: "agent_default_tool",
    }
)

# TravelState boolean flag -> fallback reason.
SOFT_FALLBACK_STATE_FLAGS: Mapping[str, str] = MappingProxyType(
    {
        "used_geo_fallback": "geo_fallback",
        "used_osrm_fallback": "osrm_fallback",
        # Set on the final state from the gateway ledger: a fallback LLM model answered.
        "llm_fallback_used": "llm_fallback",
    }
)

# Terminal state flags that make a saved generation DEGRADED rather than COMPLETED.
# Derived from the flag map so a new fallback flag cannot be added without being counted.
DEGRADING_STATE_FLAGS: tuple[str, ...] = tuple(SOFT_FALLBACK_STATE_FLAGS)
