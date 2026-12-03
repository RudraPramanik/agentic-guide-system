"""What a media provider answered. A hit, a clean miss, an error, or skipped (not callable)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.geo.media.schemas import PlaceMedia


class ProviderStatus(StrEnum):
    HIT = "hit"          # a showable item was found
    MISS = "miss"        # the provider answered and nothing showable exists for this place
    ERROR = "error"      # timeout, connection error, HTTP 429, or 5xx: no answer
    SKIPPED = "skipped"  # not callable (missing key or user agent, or no input): no call made


class MediaProviderError(Exception):
    """A provider could not answer. Raised inside a provider, never escapes it."""


@dataclass(frozen=True)
class ProviderResult:
    status: ProviderStatus
    item: PlaceMedia | None = None

    @classmethod
    def hit(cls, item: PlaceMedia) -> "ProviderResult":
        return cls(ProviderStatus.HIT, item)

    @classmethod
    def miss(cls) -> "ProviderResult":
        return cls(ProviderStatus.MISS)

    @classmethod
    def error(cls) -> "ProviderResult":
        return cls(ProviderStatus.ERROR)

    @classmethod
    def skipped(cls) -> "ProviderResult":
        return cls(ProviderStatus.SKIPPED)
