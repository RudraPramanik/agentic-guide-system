"""Place media DTOs for the geo media facade."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from src.geo.media.url_policy import scheme_userinfo_rejection


class PlaceMedia(BaseModel):
    url: str
    # `pexels` is returned only by the destination area read, never by a stop read.
    source: Literal["osm", "wikimedia", "opentripmap", "pexels"]
    attribution: str = Field(min_length=1)
    fetched_at: datetime

    @field_validator("url")
    @classmethod
    def _https_without_credentials(cls, value: str) -> str:
        # Defense in depth: providers already reject these before building an item.
        reason = scheme_userinfo_rejection(value)
        if reason is not None:
            raise ValueError(f"media url rejected: {reason}")
        return value
