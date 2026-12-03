"""Every Settings *_ENABLED / *_ENFORCE bool must be classified for the cache key."""

from __future__ import annotations

from src.config import Settings
from src.planner.cache import (
    CACHE_FLAG_EXEMPTIONS,
    ITINERARY_AFFECTING_FLAGS,
)


def _settings_enable_enforce_bools() -> set[str]:
    names: set[str] = set()
    for name, field in Settings.model_fields.items():
        if not (name.endswith("_ENABLED") or name.endswith("_ENFORCE")):
            continue
        annotation = field.annotation
        if annotation is bool or annotation == bool:
            names.add(name)
            continue
        # Optional / Annotated wrappers: accept plain bool defaults.
        default = field.default
        if isinstance(default, bool):
            names.add(name)
    return names


def test_every_enable_enforce_flag_is_classified() -> None:
    affecting = set(ITINERARY_AFFECTING_FLAGS)
    exempt = set(CACHE_FLAG_EXEMPTIONS)
    classified = affecting | exempt
    found = _settings_enable_enforce_bools()
    missing = sorted(found - classified)
    extra_affecting = sorted(affecting - found)
    assert not missing, f"unclassified Settings flags: {missing}"
    assert not extra_affecting, f"affecting flags missing from Settings: {extra_affecting}"
    for name, reason in CACHE_FLAG_EXEMPTIONS.items():
        assert reason.strip(), f"exemption {name} needs a non-empty reason"
        assert name not in affecting, f"{name} cannot be both affecting and exempt"
