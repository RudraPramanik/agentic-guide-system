"""Wikimedia evidence ladder (tasks 3.2-3.7, 4.1). Commons, Wikidata, and Wikipedia calls are faked."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.config import get_settings
from src.geo.media import wikimedia
from src.geo.media.outcome import ProviderStatus
from src.geo.media.wikimedia import _is_retryable, resolve_wikimedia
from src.geo.media.snapshot import PlaceSnapshot
from src.places.models import Place

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"
ASAD_RESPONSE = json.loads((FIXTURES / "commons_imageinfo_asad_gate.json").read_text(encoding="utf-8"))["response"]
ASAD_POINT = (23.7266, 90.3977)  # near Asad Gate, Dhaka (approximate)


def _place(**kwargs) -> PlaceSnapshot:
    defaults = dict(
        id=uuid.uuid4(),
        osm_id=f"node/{uuid.uuid4().hex[:8]}",
        name="Asad Gate",
        category="landmark",
        tags={},
        location=from_shape(Point(ASAD_POINT[1], ASAD_POINT[0]), srid=4326),
        destination_id=uuid.uuid4(),
    )
    defaults.update(kwargs)
    return PlaceSnapshot.from_place(Place(**defaults))


def _record(url: str, *, mime: str = "image/jpeg", width: int = 1200, artist: str | None = "Jane Doe") -> dict:
    meta = {}
    if artist is not None:
        meta["Artist"] = {"value": artist}
    return {"url": url, "mime": mime, "width": width, "extmetadata": meta}


JPG = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Sample_photo.jpg?utm_source=x"
PDF = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Gazette.pdf"


def _fake_commons(*, files: dict[str, dict] | None = None, members: list[str] | None = None,
                  geo: list[dict] | None = None, claims: list[dict] | None = None,
                  pageimage: str | None = None, fail: Exception | None = None):
    """Returns a fake `_get_json` that answers by request shape, and records every call."""
    files = files or {}
    calls: list[tuple[str, dict]] = []

    async def fake(url: str, params: dict, user_agent: str) -> dict:
        calls.append((url, dict(params)))
        if fail is not None:
            raise fail
        if params.get("prop") == "imageinfo":
            if params["titles"] == "File:Asad gate.jpg":
                return ASAD_RESPONSE
            pages = {}
            for i, title in enumerate(params["titles"].split("|")):
                if title in files:
                    pages[str(i)] = {"title": title, "imageinfo": [files[title]]}
                else:
                    pages[f"-{i}"] = {"title": title, "missing": ""}
            return {"query": {"pages": pages}}
        if params.get("list") == "categorymembers":
            return {"query": {"categorymembers": [{"title": t} for t in (members or [])]}}
        if params.get("list") == "geosearch":
            return {"query": {"geosearch": geo or []}}
        if params.get("action") == "wbgetclaims":
            return {"claims": {"P18": claims or []}}
        if params.get("prop") == "pageimages":
            return {"query": {"pages": {"1": {"title": params["titles"], "pageimage": pageimage}} if pageimage else {"1": {"title": params["titles"]}}}}
        return {}

    return fake, calls


def _patch(mocker, fake) -> None:
    mocker.patch("src.geo.media.wikimedia._get_json", new=AsyncMock(side_effect=fake))


@pytest.fixture(autouse=True)
def _ua(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "WIKIMEDIA_USER_AGENT", "wandr-test/1.0 (test)")
    monkeypatch.setattr(settings, "NOMINATIM_USER_AGENT", "")


# 3.2 Commons tag: File title and Category title ───────────────────────────────


@pytest.mark.asyncio
async def test_file_tag_fetches_that_file_and_uses_real_record(mocker) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(tags={"wikimedia_commons": "Asad gate.jpg"}))
    assert result.status is ProviderStatus.HIT
    assert result.item.source == "wikimedia"
    assert result.item.url.startswith("https://upload.wikimedia.org/wikipedia/commons/f/f0/Asad_gate.jpg")
    assert result.item.attribution  # plain text from the real record
    assert "<" not in result.item.attribution
    imageinfo = [p for _, p in calls if p.get("prop") == "imageinfo"]
    assert imageinfo and imageinfo[0]["iiprop"] == "url|extmetadata|mime|size"
    assert "File:Asad gate.jpg" in imageinfo[0]["titles"]


@pytest.mark.asyncio
async def test_category_tag_takes_first_still_image_in_order(mocker) -> None:
    files = {
        "File:Gazette.pdf": _record(PDF, mime="application/pdf"),
        "File:Tiny.jpg": _record("https://upload.wikimedia.org/wikipedia/commons/a/ab/Tiny.jpg", width=200),
        "File:Good.jpg": _record(JPG),
        "File:Later.jpg": _record("https://upload.wikimedia.org/wikipedia/commons/a/ab/Later.jpg"),
    }
    fake, calls = _fake_commons(files=files, members=["File:Gazette.pdf", "File:Tiny.jpg", "File:Good.jpg", "File:Later.jpg"])
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(tags={"wikimedia_commons": "Category:SAARC Fountain"}))
    assert result.status is ProviderStatus.HIT
    assert result.item.url == JPG
    cat_calls = [p for _, p in calls if p.get("list") == "categorymembers"]
    assert cat_calls[0]["cmtitle"] == "Category:SAARC Fountain"
    assert cat_calls[0]["cmtype"] == "file"
    assert cat_calls[0]["cmlimit"] == "10"


@pytest.mark.asyncio
async def test_category_with_only_documents_is_a_miss(mocker) -> None:
    files = {"File:Gazette.pdf": _record(PDF, mime="application/pdf")}
    fake, _ = _fake_commons(files=files, members=["File:Gazette.pdf"])
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "Category:X"}))
    assert result.status is ProviderStatus.MISS


# 3.3 OSM image tag that points at Commons ─────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "https://commons.wikimedia.org/wiki/File:Sample_photo.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/Sample_photo.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Sample_photo.jpg/330px-Sample_photo.jpg",
    ],
)
async def test_osm_tag_commons_shapes_resolve_to_the_file(mocker, url) -> None:
    fake, calls = _fake_commons(files={"File:Sample_photo.jpg": _record(JPG)})
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"image": url}))
    imageinfo = [p["titles"] for _, p in calls if p.get("prop") == "imageinfo"]
    assert imageinfo == ["File:Sample_photo.jpg"]
    assert result.status is ProviderStatus.HIT


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/Sample_photo.jpg",
        "https://upload.wikimedia.org.evil.example/wikipedia/commons/a/ab/Sample_photo.jpg",
        "http://commons.wikimedia.org/wiki/File:Sample_photo.jpg",
        "https://en.wikipedia.org/wiki/Asad_Gate",
        "not a url",
    ],
)
async def test_osm_tag_other_hosts_make_no_commons_call(mocker, url) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    await resolve_wikimedia(_place(name=None, location=None, tags={"image": url}))
    assert [p for _, p in calls if p.get("prop") == "imageinfo"] == []


# 3.4 Wikidata P18 and Wikipedia lead image ────────────────────────────────────


@pytest.mark.asyncio
async def test_wikidata_p18_resolves_the_claimed_file(mocker) -> None:
    claim = {"mainsnak": {"datavalue": {"value": "Saarc Fowara1.JPG", "type": "string"}}}
    fake, calls = _fake_commons(files={"File:Saarc Fowara1.JPG": _record(JPG)}, claims=[claim])
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikidata": "Q7388426"}))
    assert result.status is ProviderStatus.HIT
    wd = [p for url, p in calls if p.get("action") == "wbgetclaims"]
    assert wd and wd[0]["entity"] == "Q7388426" and wd[0]["property"] == "P18"


@pytest.mark.asyncio
async def test_wikidata_without_claim_is_a_clean_miss(mocker) -> None:
    fake, _ = _fake_commons(claims=[])
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikidata": "Q1"}))
    assert result.status is ProviderStatus.MISS


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", ["7388426", "Q", "Qabc", "Q1; DROP", "https://www.wikidata.org/wiki/Q1"])
async def test_malformed_wikidata_makes_no_call(mocker, tag) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    await resolve_wikimedia(_place(name=None, location=None, tags={"wikidata": tag}))
    assert [p for _, p in calls if p.get("action") == "wbgetclaims"] == []


@pytest.mark.asyncio
async def test_wikipedia_lead_image_resolves(mocker) -> None:
    fake, calls = _fake_commons(files={"File:Tiger Hill view.jpg": _record(JPG)}, pageimage="Tiger Hill view.jpg")
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikipedia": "en:Tiger Hill, Darjeeling"}))
    assert result.status is ProviderStatus.HIT
    wp = [(u, p) for u, p in calls if p.get("prop") == "pageimages"]
    assert wp[0][0] == "https://en.wikipedia.org/w/api.php"
    assert wp[0][1]["titles"] == "Tiger Hill, Darjeeling"


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", ["Tiger Hill", "en:", "bad host/x:Title", "EN.evil.example:Title"])
async def test_malformed_wikipedia_makes_no_call(mocker, tag) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    await resolve_wikimedia(_place(name=None, location=None, tags={"wikipedia": tag}))
    assert [p for _, p in calls if p.get("prop") == "pageimages"] == []


# 3.5 and 3.6 nearby step, distinctive-word filter, no name-only search ────────


@pytest.mark.asyncio
async def test_nearby_unrelated_file_is_rejected_and_related_one_wins(mocker) -> None:
    geo = [
        {"title": "File:Mountain sunrise.jpg", "dist": 5},
        {"title": "File:Asad Gate evening.jpg", "dist": 40},
    ]
    files = {"File:Asad Gate evening.jpg": _record(JPG)}
    fake, calls = _fake_commons(files=files, geo=geo)
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name="Asad Gate", tags={}))
    assert result.status is ProviderStatus.HIT
    assert result.item.url == JPG
    titles = [p["titles"] for _, p in calls if p.get("prop") == "imageinfo"]
    assert titles == ["File:Asad Gate evening.jpg"]  # the unrelated nearest file was never fetched


@pytest.mark.asyncio
async def test_nearby_nearest_passing_file_wins_over_farther_one(mocker) -> None:
    geo = [
        {"title": "File:Asad Gate far.jpg", "dist": 150},
        {"title": "File:Asad Gate near.jpg", "dist": 10},
    ]
    files = {"File:Asad Gate near.jpg": _record(JPG), "File:Asad Gate far.jpg": _record(JPG)}
    fake, calls = _fake_commons(files=files, geo=geo)
    _patch(mocker, fake)
    await resolve_wikimedia(_place(name="Asad Gate", tags={}))
    titles = [p["titles"] for _, p in calls if p.get("prop") == "imageinfo"]
    assert titles[0].split("|")[0] == "File:Asad Gate near.jpg"


@pytest.mark.asyncio
async def test_nameless_place_skips_the_nearby_step(mocker) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, tags={}))
    assert result.status is ProviderStatus.MISS
    assert [p for _, p in calls if p.get("list") == "geosearch"] == []


@pytest.mark.asyncio
async def test_generic_only_name_skips_the_nearby_step(mocker) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    await resolve_wikimedia(_place(name="Street Food Stalls", tags={}))
    assert [p for _, p in calls if p.get("list") == "geosearch"] == []


@pytest.mark.asyncio
async def test_no_name_only_search_is_ever_made(mocker) -> None:
    geo: list[dict] = []
    fake, calls = _fake_commons(geo=geo)
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name="Asad Gate", tags={}))
    assert result.status is ProviderStatus.MISS
    assert all("gsrsearch" not in p and p.get("generator") != "search" for _, p in calls)


# 3.7 credits and 4.1 error reporting ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_markup_artist_is_cleaned_before_it_is_returned(mocker) -> None:
    artist = '<a href="//commons.wikimedia.org/wiki/User:NahidSultan" title="User:NahidSultan">Nahid &amp; Sons</a>'
    fake, _ = _fake_commons(files={"File:Sample photo.jpg": _record(JPG, artist=artist)}, members=["File:Sample photo.jpg"])
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "File:Sample photo.jpg"}))
    assert result.item.attribution == "Nahid & Sons"


@pytest.mark.asyncio
async def test_markup_only_artist_falls_back_to_commons(mocker) -> None:
    fake, _ = _fake_commons(files={"File:Sample photo.jpg": _record(JPG, artist=' href="x" class="y">')})
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "File:Sample photo.jpg"}))
    assert result.item.attribution == "Wikimedia Commons"


@pytest.mark.asyncio
async def test_timeout_is_an_error_not_a_miss(mocker) -> None:
    fake, _ = _fake_commons(fail=httpx.ReadTimeout("slow"))
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "File:X.jpg"}))
    assert result.status is ProviderStatus.ERROR


@pytest.mark.asyncio
async def test_rate_limit_is_an_error(mocker) -> None:
    request = httpx.Request("GET", wikimedia.COMMONS_API)
    response = httpx.Response(429, request=request)
    fake, _ = _fake_commons(fail=httpx.HTTPStatusError("429", request=request, response=response))
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "File:X.jpg"}))
    assert result.status is ProviderStatus.ERROR


@pytest.mark.asyncio
async def test_error_then_hit_returns_the_hit(mocker) -> None:
    """A failed tag step does not stop the ladder: a later step can still find a photo."""
    claim = {"mainsnak": {"datavalue": {"value": "Sample photo.jpg", "type": "string"}}}
    fake_ok, _ = _fake_commons(files={"File:Sample photo.jpg": _record(JPG)}, claims=[claim])

    async def flaky(url, params, user_agent):
        if params.get("prop") == "imageinfo" and "Broken" in params["titles"]:
            raise httpx.ReadTimeout("slow")
        return await fake_ok(url, params, user_agent)

    _patch(mocker, flaky)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={"wikimedia_commons": "File:Broken.jpg", "wikidata": "Q9"}))
    assert result.status is ProviderStatus.HIT


@pytest.mark.asyncio
async def test_empty_ladder_is_a_clean_miss_with_no_calls(mocker) -> None:
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(name=None, location=None, tags={}))
    assert result.status is ProviderStatus.MISS
    assert calls == []


@pytest.mark.asyncio
async def test_no_user_agent_is_skipped(monkeypatch, mocker) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "WIKIMEDIA_USER_AGENT", "")
    monkeypatch.setattr(settings, "NOMINATIM_USER_AGENT", "")
    fake, calls = _fake_commons()
    _patch(mocker, fake)
    result = await resolve_wikimedia(_place(tags={"wikimedia_commons": "File:X.jpg"}))
    assert result.status is ProviderStatus.SKIPPED
    assert calls == []


def test_429_is_not_retried_but_5xx_is() -> None:
    request = httpx.Request("GET", wikimedia.COMMONS_API)
    assert _is_retryable(httpx.HTTPStatusError("x", request=request, response=httpx.Response(429, request=request))) is False
    assert _is_retryable(httpx.HTTPStatusError("x", request=request, response=httpx.Response(503, request=request))) is True
    assert _is_retryable(httpx.ConnectError("x")) is True
