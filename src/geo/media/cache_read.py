"""Read-time check of stored media. Shared by the stop read and the destination area read.

A stored row can be older than the current rules, so it is checked again when it is read: the source
must be one the caller may show, the URL must pass the host policy and the still-image rule, and the
credit is reduced to its visible text. A row that fails is dropped, not shown.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime

from src.core.observability.logging import get_logger
from src.geo.media.credit import plain_credit
from src.geo.media.schemas import PlaceMedia
from src.geo.media.still_image import url_is_still_image
from src.geo.media.url_policy import check_provider_url

log = get_logger(__name__)

COMMONS_CREDIT_FALLBACK = "Wikimedia Commons"


def items_from_cache(raw: list | None, allowed_sources: Collection[str]) -> list[PlaceMedia]:
    """Stored items that pass the rules now. Anything else is left out."""
    if not raw:
        return []
    out: list[PlaceMedia] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        source = entry.get("source")
        attribution = entry.get("attribution")
        fetched_at = entry.get("fetched_at")
        if not isinstance(url, str) or not isinstance(source, str):
            continue
        if source not in allowed_sources:
            continue
        if not check_provider_url(source, url, log):
            continue
        if not url_is_still_image(url):
            continue
        # Rows stored before the credit rule may hold markup. Show the visible text only.
        attribution = plain_credit(attribution)
        if not attribution:
            if source != "wikimedia":
                continue
            attribution = COMMONS_CREDIT_FALLBACK
        if isinstance(fetched_at, str):
            try:
                fetched_at = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
            except ValueError:
                continue
        if not isinstance(fetched_at, datetime):
            continue
        try:
            out.append(
                PlaceMedia.model_validate(
                    {
                        "url": url,
                        "source": source,
                        "attribution": attribution,
                        "fetched_at": fetched_at,
                    }
                )
            )
        except ValueError:
            continue
    return out
