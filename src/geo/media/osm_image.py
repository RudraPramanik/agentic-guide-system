"""OSM image tag provider — reads Place.tags only, no HTTP.

It cannot error (there is no call), so it reports a hit or a miss. An `image` tag that points at a
Commons file is handled by the Wikimedia provider instead, where the credit comes from Commons.
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.core.observability.logging import get_logger
from src.geo.media.credit import plain_credit
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.geo.media.still_image import url_is_still_image
from src.geo.media.url_policy import check_provider_url

logger = get_logger(__name__)


def resolve_osm_image(place: PlaceSnapshot) -> ProviderResult:
    tags = place.tags
    url = tags.get("image")
    if not isinstance(url, str):
        return ProviderResult.skipped()
    url = url.strip()
    if not check_provider_url("osm", url, logger) or not url_is_still_image(url):
        return ProviderResult.miss()
    attribution = plain_credit(tags.get("attribution") or tags.get("artist"))
    if not attribution:
        return ProviderResult.miss()
    return ProviderResult.hit(
        PlaceMedia(
            url=url,
            source="osm",
            attribution=attribution,
            fetched_at=datetime.now(timezone.utc),
        )
    )
