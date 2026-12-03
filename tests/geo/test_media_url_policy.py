"""Media URL policy: scheme, credentials, dot-bounded host allowlist, read and write."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from geoalchemy2.shape import from_shape
from pydantic import ValidationError
from shapely.geometry import Point

from src.config import get_settings
from src.geo.media import resolve_place_media
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.url_policy import (
    REJECT_HOST,
    REJECT_NOT_HTTPS,
    REJECT_USERINFO,
    allowed_media_hosts,
    check_provider_url,
    media_url_rejection,
    parse_allowed_hosts,
)
from src.places.media_service import _items_from_cache
from src.geo.media.snapshot import PlaceSnapshot
from src.places.models import Place
from src.trips.schemas import PlaceMediaOut

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DEFAULT_ALLOWED = frozenset({"upload.wikimedia.org"})


def _place(**kwargs) -> PlaceSnapshot:
    defaults = dict(
        id=uuid.uuid4(),
        osm_id=f"node/{uuid.uuid4().hex[:8]}",
        name="Tiger Hill",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.28, 27.0), srid=4326),
        destination_id=uuid.uuid4(),
    )
    defaults.update(kwargs)
    return PlaceSnapshot.from_place(Place(**defaults))


# ── Pure rules ──────────────────────────────────────────────────────────────


def test_plain_http_is_rejected() -> None:
    assert media_url_rejection(
        "http://upload.wikimedia.org/a.jpg", DEFAULT_ALLOWED
    ) == REJECT_NOT_HTTPS


def test_embedded_credentials_are_rejected() -> None:
    assert media_url_rejection(
        "https://user:secret@upload.wikimedia.org/a.jpg", DEFAULT_ALLOWED
    ) == REJECT_USERINFO


def test_userinfo_without_password_is_rejected() -> None:
    assert media_url_rejection(
        "https://user@upload.wikimedia.org/a.jpg", DEFAULT_ALLOWED
    ) == REJECT_USERINFO


def test_exact_allowed_host_passes() -> None:
    assert media_url_rejection("https://upload.wikimedia.org/a.jpg", DEFAULT_ALLOWED) is None


def test_legitimate_subdomain_passes() -> None:
    assert (
        media_url_rejection("https://img.upload.wikimedia.org/a.jpg", DEFAULT_ALLOWED)
        is None
    )


def test_attacker_suffix_host_is_rejected() -> None:
    assert media_url_rejection(
        "https://upload.wikimedia.org.attacker.example/a.jpg", DEFAULT_ALLOWED
    ) == REJECT_HOST


def test_prefix_lookalike_is_rejected_under_a_broader_allowlist() -> None:
    # Dot-bounded: "evil-wikimedia.org.attacker.example" must not match "wikimedia.org".
    broad = frozenset({"wikimedia.org"})
    assert media_url_rejection(
        "https://evil-wikimedia.org.attacker.example/x.jpg", broad
    ) == REJECT_HOST
    assert media_url_rejection("https://evil-wikimedia.org/x.jpg", broad) == REJECT_HOST


def test_real_host_under_a_broad_allowlist_passes() -> None:
    assert media_url_rejection("https://upload.wikimedia.org/x.jpg", {"wikimedia.org"}) is None


def test_host_outside_the_allowlist_is_rejected() -> None:
    assert media_url_rejection("https://example.com/a.jpg", DEFAULT_ALLOWED) == REJECT_HOST


def test_empty_allowlist_rejects_everything() -> None:
    assert media_url_rejection("https://upload.wikimedia.org/a.jpg", frozenset()) == REJECT_HOST


@pytest.mark.parametrize("bad", ["", "   ", None, 42, "https://", "not a url"])
def test_malformed_input_is_rejected_not_raised(bad) -> None:
    assert media_url_rejection(bad, DEFAULT_ALLOWED) is not None


def test_allowlist_parsing_normalizes_case_and_dots() -> None:
    assert parse_allowed_hosts(" Upload.Wikimedia.ORG. , , example.org ") == frozenset(
        {"upload.wikimedia.org", "example.org"}
    )


def test_default_allowlist_is_the_recorded_host_set() -> None:
    # The default must equal what the free providers actually returned, not a guess.
    assert allowed_media_hosts() == DEFAULT_ALLOWED


def test_every_host_in_the_recorded_samples_is_allowed() -> None:
    from urllib.parse import urlsplit

    wiki = json.loads((FIXTURES / "wikimedia_commons_sample.json").read_text("utf-8"))
    otm = json.loads((FIXTURES / "otm_preview_sample.json").read_text("utf-8"))
    urls = [u for p in wiki["pages"] for u in p["imageinfo_urls"]]
    urls += [s["preview_source"] for s in otm["samples"]]

    hosts = {urlsplit(u).hostname for u in urls}
    assert hosts, "recorded samples contain no image URLs"
    for host in hosts:
        assert media_url_rejection(f"https://{host}/x.jpg", allowed_media_hosts()) is None


# ── Logging: provider and reason only, never the URL ────────────────────────


def test_rejection_is_logged_with_provider_and_reason_but_not_the_url() -> None:
    logger = MagicMock()
    secret_url = "https://example.com/a.jpg?token=supersecret"

    assert check_provider_url("osm", secret_url, logger) is False

    logger.info.assert_called_once()
    event, kwargs = logger.info.call_args.args[0], logger.info.call_args.kwargs
    assert event == "media_url_rejected"
    assert kwargs == {"provider": "osm", "reason": REJECT_HOST}
    assert "supersecret" not in str(logger.info.call_args)


def test_accepted_url_is_not_logged() -> None:
    logger = MagicMock()
    assert check_provider_url("wikimedia", "https://upload.wikimedia.org/a.jpg", logger)
    logger.info.assert_not_called()


# ── Write path: a rejected provider result falls through ────────────────────


@pytest.mark.asyncio
async def test_http_osm_image_falls_through_to_the_next_provider(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm,wikimedia,opentripmap")
    fallback = PlaceMedia(
        url="https://upload.wikimedia.org/fallback.jpg",
        source="wikimedia",
        attribution="Wikimedia Commons",
        fetched_at=datetime.now(timezone.utc),
    )
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.hit(fallback)))
    otm = mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.miss()))

    place = _place(
        tags={"image": "http://upload.wikimedia.org/a.jpg", "attribution": "OSM contributor"}
    )
    items = await resolve_place_media(place)

    assert [i.source for i in items] == ["wikimedia"]
    assert all(i.url.startswith("https://") for i in items)
    # Wikimedia answered, so the chain stops there and OpenTripMap is not called.
    otm.assert_not_awaited()


@pytest.mark.asyncio
async def test_off_allowlist_osm_image_falls_through(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm,wikimedia")
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.miss()))

    place = _place(
        tags={"image": "https://example.com/a.jpg", "attribution": "OSM contributor"}
    )
    assert await resolve_place_media(place) == []


@pytest.mark.asyncio
async def test_every_provider_rejected_is_an_empty_list(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm")
    place = _place(tags={"image": "https://attacker.example/a.jpg", "attribution": "x"})

    assert await resolve_place_media(place) == []


def test_placemedia_dto_rejects_http() -> None:
    with pytest.raises(ValidationError):
        PlaceMedia(
            url="http://upload.wikimedia.org/a.jpg",
            source="osm",
            attribution="x",
            fetched_at=datetime.now(timezone.utc),
        )


# ── Read path: stored rows are filtered by the same policy ──────────────────


def _cached(url: str, source: str = "osm") -> dict:
    return {
        "url": url,
        "source": source,
        "attribution": "OSM contributor",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def test_read_drops_stored_http_and_off_allowlist_rows() -> None:
    raw = [
        _cached("http://upload.wikimedia.org/a.jpg"),
        _cached("https://evil.example/a.jpg"),
        _cached("https://user:pw@upload.wikimedia.org/a.jpg"),
        _cached("https://upload.wikimedia.org/ok.jpg"),
    ]

    items = _items_from_cache(raw)

    assert [i.url for i in items] == ["https://upload.wikimedia.org/ok.jpg"]


def test_read_drops_unknown_source_even_with_a_good_url() -> None:
    items = _items_from_cache([_cached("https://upload.wikimedia.org/a.jpg", source="google")])
    assert items == []


def test_read_of_no_rows_is_empty_not_an_error() -> None:
    assert _items_from_cache(None) == []
    assert _items_from_cache([]) == []


def test_output_dto_rejects_credentials_directly() -> None:
    with pytest.raises(ValidationError):
        PlaceMediaOut(
            url="https://user:pw@upload.wikimedia.org/a.jpg",
            source="osm",
            attribution="x",
            fetched_at=datetime.now(timezone.utc),
        )
