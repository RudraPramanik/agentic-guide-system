"""Destination area photo: hero rules, entity ladder, area identity, area ladder, stock fallback.

Network is faked. Wikidata, Commons, Wikipedia, and Nominatim answers are recorded responses in
tests/fixtures/media (2026-11-28) wherever a real shape matters.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from src.config import get_settings
from src.core.exceptions import ExternalServiceError
from src.geo import area as area_mod
from src.geo.area import (
    AreaCandidate,
    AreaLookupError,
    lookup_entity,
    osm_lookup_id,
    reverse_city,
)
from src.geo.media import area as ladder
from src.geo.media import pexels as pexels_mod
from src.geo.media import wikimedia
from src.geo.media.area import AreaInput, resolve_area_media
from src.geo.media.cache_read import items_from_cache
from src.geo.media.outcome import ProviderResult, ProviderStatus
from src.geo.media.pexels import resolve_pexels
from src.geo.media.schemas import PlaceMedia
from src.geo.media.still_image import hero_dimensions_ok, lead_file_name_ok
from src.geo.media.wikimedia import EntityPhoto, resolve_entity_photo

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["response"]


GANGTOK = _fixture("wikidata_wbgetentities_gangtok.json")
DELHI = _fixture("wikidata_wbgetentities_delhi.json")
HERO_FILES = _fixture("commons_imageinfo_hero_candidates.json")
DELHI_LEAD = _fixture("wikipedia_pageimage_delhi.json")
DARJEELING_LOOKUP = _fixture("nominatim_lookup_darjeeling.json")
DHAKA_REVERSE = _fixture("nominatim_reverse_dhaka_venue.json")


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "WIKIMEDIA_USER_AGENT", "wandr-test/1.0 (test)")
    monkeypatch.setattr(settings, "NOMINATIM_USER_AGENT", "")
    monkeypatch.setattr(settings, "MEDIA_SOURCES", "osm,wikimedia,opentripmap")
    monkeypatch.setattr(settings, "PEXELS_API_KEY", "")
    return settings


# ── Hero size and shape rule ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("width", "height", "ok"),
    [
        (3456, 2304, True),  # 3:2 main image from the Gangtok record
        (4096, 3072, True),  # 4:3 (1.33): the shape of many ordinary photos
        (1884, 1080, True),  # Dhaka lead image
        (1200, 675, True),  # the smallest allowed
        (2100, 299, False),  # page banner (7:1)
        (5587, 1716, False),  # panorama (3.26:1)
        (3252, 3856, False),  # portrait (Delhi lead)
        (1199, 700, False),  # one pixel narrow
        (1600, 674, False),  # one pixel short
        (900, 600, False),
        (1200, 1200, False),  # square
        (None, 800, False),
        (True, True, False),
    ],
)
def test_hero_dimensions(width, height, ok) -> None:
    assert hero_dimensions_ok(width, height) is ok


@pytest.mark.parametrize(
    ("title", "ok"),
    [
        ("File:Dhaka skyline.jpg", True),
        ("File:Flagstaff view.jpg", True),  # whole words only
        ("File:Mapleton market.jpg", True),
        ("File:Map of Delhi.png", False),
        ("File:Flag_of_India.svg", False),
        ("File:Coat_of_arms_of_Goa.png", False),
        ("File:City logo.png", False),
        ("File:Locator map Dhaka.png", False),
        ("File:Seal of Dhaka.png", False),
        ("", False),
    ],
)
def test_lead_file_name(title, ok) -> None:
    assert lead_file_name_ok(title) is ok


# ── Entity ladder (Wikidata, Commons, Wikipedia faked) ────────────────────────────


def _record(title_url: str, width: int, height: int, mime: str = "image/jpeg") -> dict:
    return {
        "url": title_url,
        "mime": mime,
        "width": width,
        "height": height,
        "extmetadata": {"Artist": {"value": "Jane Doe"}},
    }


def _commons_url(name: str) -> str:
    return f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{name}"


def _fake_wiki(*, entities: dict | None = None, files: dict[str, dict] | None = None,
               pageimage: str | None = None, fail: dict[str, Exception] | None = None):
    """A fake `_get_json` that answers Wikidata, Commons imageinfo, and Wikipedia pageimages."""
    calls: list[tuple[str, dict]] = []
    recorded = {
        p["title"]: p["imageinfo"][0] for p in HERO_FILES["query"]["pages"].values()
    }

    async def fake(url: str, params: dict, user_agent: str) -> dict:
        calls.append((url, dict(params)))
        fail_map = fail or {}
        if params.get("action") == "wbgetentities":
            if "wikidata" in fail_map:
                raise fail_map["wikidata"]
            ids = params["ids"]
            source = entities if entities is not None else {**GANGTOK["entities"], **DELHI["entities"]}
            return {"entities": {ids: source[ids]}} if ids in source else {"entities": {ids: {"id": ids, "missing": ""}}}
        if params.get("prop") == "imageinfo":
            if "commons" in fail_map:
                raise fail_map["commons"]
            pages = {}
            for i, raw_title in enumerate(params["titles"].split("|")):
                title = raw_title.replace("_", " ")
                record = (files or {}).get(title) or recorded.get(title)
                if record:
                    pages[str(i)] = {"title": title, "imageinfo": [record]}
                else:
                    pages[f"-{i}"] = {"title": title, "missing": ""}
            query: dict = {"pages": pages}
            query["normalized"] = [
                {"from": t, "to": t.replace("_", " ")}
                for t in params["titles"].split("|")
                if "_" in t
            ]
            return {"query": query}
        if params.get("prop") == "pageimages":
            if "wikipedia" in fail_map:
                raise fail_map["wikipedia"]
            if pageimage is None:
                return DELHI_LEAD
            return {"query": {"pages": {"1": {"title": params["titles"], "pageimage": pageimage}}}}
        return {}

    return fake, calls


def _patch_wiki(mocker, fake) -> None:
    mocker.patch("src.geo.media.wikimedia._get_json", new=AsyncMock(side_effect=fake))


def _kinds(calls) -> list[str]:
    out = []
    for _, params in calls:
        if params.get("action") == "wbgetentities":
            out.append("entity")
        elif params.get("prop") == "imageinfo":
            out.append("imageinfo")
        elif params.get("prop") == "pageimages":
            out.append("pageimage")
    return out


@pytest.mark.asyncio
async def test_main_image_wins_and_lead_is_not_requested(mocker) -> None:
    fake, calls = _fake_wiki()
    _patch_wiki(mocker, fake)
    result = await resolve_entity_photo("Q186141")
    assert result.label == "Gangtok"
    assert result.result.status is ProviderStatus.HIT
    assert result.result.item.source == "wikimedia"
    assert "Sikkim_Gangtok.jpg" in result.result.item.url
    assert result.result.item.attribution
    assert "pageimage" not in _kinds(calls)  # the lead image step never ran


@pytest.mark.asyncio
async def test_lead_image_used_when_there_is_no_main_image(mocker) -> None:
    entities = {"Q9": {**DELHI["entities"]["Q9357528"], "id": "Q9"}}
    gangtok_record = next(
        p["imageinfo"][0] for p in HERO_FILES["query"]["pages"].values() if "Gangtok" in p["title"]
    )
    files = {"File:Sikkim Gangtok.jpg": gangtok_record}
    fake, calls = _fake_wiki(entities=entities, files=files, pageimage="Sikkim_Gangtok.jpg")
    _patch_wiki(mocker, fake)
    result = await resolve_entity_photo("Q9")
    assert result.result.status is ProviderStatus.HIT
    assert _kinds(calls) == ["entity", "pageimage", "imageinfo"]


@pytest.mark.asyncio
async def test_banner_and_portrait_are_rejected_and_the_answer_is_a_clean_miss(mocker) -> None:
    # Entity with a thin banner as its main image and a portrait lead image: nothing passes.
    entity = json.loads(json.dumps(GANGTOK["entities"]["Q186141"]))
    entity["claims"]["P18"][0]["mainsnak"]["datavalue"]["value"] = "Darjeeling banner Tea gardens valley.jpg"
    fake, _ = _fake_wiki(entities={"Q186141": entity}, pageimage="Jama_Masjid_2011.jpg")
    _patch_wiki(mocker, fake)
    result = await resolve_entity_photo("Q186141")
    assert result.result.status is ProviderStatus.MISS
    assert result.label == "Gangtok"


@pytest.mark.asyncio
async def test_portrait_lead_is_rejected(mocker) -> None:
    fake, _ = _fake_wiki(entities=DELHI["entities"], pageimage=None)  # fixture lead is the portrait
    _patch_wiki(mocker, fake)
    result = await resolve_entity_photo("Q9357528")
    assert result.result.status is ProviderStatus.MISS
    assert result.label == "National Capital Territory of Delhi"


@pytest.mark.asyncio
async def test_map_lead_is_rejected_even_when_it_passes_the_size_rule(mocker) -> None:
    entities = {"Q9": {**DELHI["entities"]["Q9357528"], "id": "Q9"}}
    files = {"File:Map of Dhaka.jpg": _record(_commons_url("Map_of_Dhaka.jpg"), 3000, 2000)}
    fake, _ = _fake_wiki(entities=entities, files=files, pageimage="Map_of_Dhaka.jpg")
    _patch_wiki(mocker, fake)
    assert (await resolve_entity_photo("Q9")).result.status is ProviderStatus.MISS


@pytest.mark.asyncio
async def test_a_4_by_3_lead_image_passes(mocker) -> None:
    entities = {"Q9": {**DELHI["entities"]["Q9357528"], "id": "Q9"}}
    files = {"File:Jamburi park.jpg": _record(_commons_url("Jamburi_park.jpg"), 4096, 3072)}
    fake, _ = _fake_wiki(entities=entities, files=files, pageimage="Jamburi_park.jpg")
    _patch_wiki(mocker, fake)
    assert (await resolve_entity_photo("Q9")).result.status is ProviderStatus.HIT


@pytest.mark.asyncio
async def test_non_still_and_small_files_are_rejected(mocker) -> None:
    entities = {"Q9": {**DELHI["entities"]["Q9357528"], "id": "Q9"}}
    files = {
        "File:Doc.pdf": _record(_commons_url("Doc.pdf"), 3000, 2000, mime="application/pdf"),
        "File:Small.jpg": _record(_commons_url("Small.jpg"), 900, 600),
    }
    for name in ("Doc.pdf", "Small.jpg"):
        fake, _ = _fake_wiki(entities=entities, files=files, pageimage=name)
        _patch_wiki(mocker, fake)
        assert (await resolve_entity_photo("Q9")).result.status is ProviderStatus.MISS


@pytest.mark.asyncio
async def test_wikidata_failure_is_an_error_not_a_miss(mocker) -> None:
    fake, _ = _fake_wiki(fail={"wikidata": wikimedia.MediaProviderError("HTTPStatusError")})
    _patch_wiki(mocker, fake)
    result = await resolve_entity_photo("Q186141")
    assert result.result.status is ProviderStatus.ERROR


@pytest.mark.asyncio
async def test_commons_failure_with_no_other_photo_is_an_error(mocker) -> None:
    fake, _ = _fake_wiki(fail={"commons": wikimedia.MediaProviderError("HTTPStatusError")}, pageimage="Jama_Masjid_2011.jpg")
    _patch_wiki(mocker, fake)
    assert (await resolve_entity_photo("Q186141")).result.status is ProviderStatus.ERROR


@pytest.mark.asyncio
async def test_missing_entity_is_a_miss_and_bad_input_makes_no_call(mocker) -> None:
    fake, calls = _fake_wiki(entities={})
    _patch_wiki(mocker, fake)
    assert (await resolve_entity_photo("Q5")).result.status is ProviderStatus.MISS
    calls.clear()
    assert (await resolve_entity_photo("not-a-qid")).result.status is ProviderStatus.SKIPPED
    assert calls == []


@pytest.mark.asyncio
async def test_no_user_agent_is_skipped(monkeypatch, mocker) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "WIKIMEDIA_USER_AGENT", "")
    monkeypatch.setattr(settings, "NOMINATIM_USER_AGENT", "")
    fake, calls = _fake_wiki()
    _patch_wiki(mocker, fake)
    assert (await resolve_entity_photo("Q186141")).result.status is ProviderStatus.SKIPPED
    assert calls == []


# ── Area identity (Nominatim faked with recorded answers) ──────────────────────────


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("node/3411073296", "N3411073296"),
        ("way/42", "W42"),
        ("relation/62422", "R62422"),
        ("RELATION/7", "R7"),
        ("place/9", None),
        ("node/abc", None),
        ("3411073296", None),
        (None, None),
        ("", None),
    ],
)
def test_osm_lookup_id(raw, expected) -> None:
    assert osm_lookup_id(raw) == expected


@pytest.mark.asyncio
async def test_lookup_returns_the_own_entity(mocker) -> None:
    get = mocker.patch.object(area_mod, "nominatim_get", new=AsyncMock(return_value=DARJEELING_LOOKUP))
    candidate = await lookup_entity("node/3411073296")
    assert candidate == AreaCandidate(wikidata="Q169997", name="Darjeeling")
    endpoint, params = get.call_args.args
    assert endpoint == "lookup"
    assert params["osm_ids"] == "N3411073296" and params["extratags"] == 1


@pytest.mark.asyncio
async def test_lookup_without_an_entity_or_an_osm_id(mocker) -> None:
    get = mocker.patch.object(area_mod, "nominatim_get", new=AsyncMock(return_value=[{"name": "Mall Road", "extratags": {}}]))
    assert await lookup_entity("node/1") is None
    get.reset_mock()
    assert await lookup_entity(None) is None
    get.assert_not_called()


@pytest.mark.asyncio
async def test_reverse_returns_the_containing_city_at_city_scale(mocker) -> None:
    get = mocker.patch.object(area_mod, "nominatim_get", new=AsyncMock(return_value=DHAKA_REVERSE))
    candidate = await reverse_city(23.7355665, 90.3843559)
    assert candidate is not None and candidate.wikidata == "Q1354"
    endpoint, params = get.call_args.args
    assert endpoint == "reverse" and params["zoom"] == 10 and params["extratags"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [
        httpx.ConnectError("down"),
        httpx.ReadTimeout("slow"),
        ExternalServiceError(service="nominatim", message="rejected", details={"status_code": 429}),
    ],
)
async def test_nominatim_failure_is_an_area_lookup_error(mocker, exc) -> None:
    mocker.patch.object(area_mod, "nominatim_get", new=AsyncMock(side_effect=exc))
    with pytest.raises(AreaLookupError):
        await lookup_entity("node/1")
    with pytest.raises(AreaLookupError):
        await reverse_city(1.0, 2.0)


# ── Area ladder ─────────────────────────────────────────────────────────────────


def _media(source: str = "wikimedia", name: str = "a.jpg") -> PlaceMedia:
    return PlaceMedia(
        url=f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{name}",
        source=source,
        attribution="Jane Doe" if source == "wikimedia" else "Photo by Jane Doe on Pexels",
        fetched_at=datetime.now(UTC),
    )


def _hit(label: str | None, name: str = "a.jpg") -> EntityPhoto:
    return EntityPhoto(label, ProviderResult.hit(_media(name=name)))


def _miss(label: str | None) -> EntityPhoto:
    return EntityPhoto(label, ProviderResult.miss())


def _err(label: str | None = None) -> EntityPhoto:
    return EntityPhoto(label, ProviderResult.error())


def _dest(name: str = "Darjeeling", osm: str | None = "node/1") -> AreaInput:
    return AreaInput(name=name, osm_place_id=osm, lat=27.03, lng=88.26)


class _Ladder:
    """Patches the four collaborators of the ladder and exposes the mocks."""

    def __init__(self, mocker, *, own=None, city=None, photos=None, stock=None) -> None:
        self.lookup = mocker.patch.object(ladder, "lookup_entity", new=AsyncMock(side_effect=_as_effect(own)))
        self.reverse = mocker.patch.object(ladder, "reverse_city", new=AsyncMock(side_effect=_as_effect(city)))
        by_qid = photos or {}
        self.entity = mocker.patch.object(
            ladder, "resolve_entity_photo", new=AsyncMock(side_effect=lambda qid: by_qid[qid])
        )
        self.stock = mocker.patch.object(
            ladder, "resolve_pexels", new=AsyncMock(return_value=stock or ProviderResult.skipped())
        )


def _as_effect(value):
    if isinstance(value, Exception):
        return value
    return lambda *args, **kwargs: value


def _cand(qid: str, name: str | None = None) -> AreaCandidate:
    return AreaCandidate(wikidata=qid, name=name)


@pytest.mark.asyncio
async def test_a_city_destination_uses_its_own_entity(mocker) -> None:
    mocks = _Ladder(mocker, own=_cand("Q1", "Darjeeling"), photos={"Q1": _hit("Darjeeling")})
    result = await resolve_area_media(_dest())
    assert [i.source for i in result.items] == ["wikimedia"]
    assert (result.area_name, result.area_wikidata, result.clean) == ("Darjeeling", "Q1", True)
    mocks.reverse.assert_not_called()


@pytest.mark.asyncio
async def test_a_venue_destination_falls_back_to_its_city(mocker) -> None:
    mocks = _Ladder(mocker, own=None, city=_cand("Q1354", "ঢাকা"), photos={"Q1354": _hit("Dhaka")})
    result = await resolve_area_media(_dest("Uttora Bank Ltd"))
    assert result.area_name == "Dhaka"  # the English label, not the venue name or the local script
    assert result.area_wikidata == "Q1354"
    mocks.entity.assert_awaited_once_with("Q1354")


@pytest.mark.asyncio
async def test_an_entity_with_no_usable_image_falls_back_to_its_city(mocker) -> None:
    mocks = _Ladder(
        mocker,
        own=_cand("Q2"),
        city=_cand("Q1354"),
        photos={"Q2": _miss("Embassy of France, Dhaka"), "Q1354": _hit("Dhaka")},
    )
    result = await resolve_area_media(_dest("Embassy"))
    assert result.area_name == "Dhaka"
    assert [c.args[0] for c in mocks.entity.await_args_list] == ["Q2", "Q1354"]


@pytest.mark.asyncio
async def test_the_same_entity_is_not_tried_twice(mocker) -> None:
    mocks = _Ladder(mocker, own=_cand("Q1"), city=_cand("Q1"), photos={"Q1": _miss("Mumbai")})
    result = await resolve_area_media(_dest("Mumbai"))
    assert result.items == [] and result.clean is True
    mocks.entity.assert_awaited_once_with("Q1")


@pytest.mark.asyncio
async def test_no_entity_and_no_city_means_no_wikimedia_photo_and_no_name_search(mocker) -> None:
    mocks = _Ladder(mocker, own=None, city=None)
    name_search = mocker.patch.object(wikimedia, "resolve_wikimedia", new=AsyncMock())
    result = await resolve_area_media(_dest("Dooars Taste"))
    assert result.items == [] and result.area_name is None and result.clean is True
    mocks.entity.assert_not_called()
    name_search.assert_not_called()


@pytest.mark.asyncio
async def test_a_lookup_error_makes_an_empty_answer_unclean(mocker) -> None:
    _Ladder(mocker, own=AreaLookupError("ConnectError"), city=None)
    result = await resolve_area_media(_dest())
    assert result.items == [] and result.clean is False


@pytest.mark.asyncio
async def test_an_error_on_the_first_step_does_not_hide_a_later_photo(mocker) -> None:
    _Ladder(mocker, own=AreaLookupError("ConnectError"), city=_cand("Q1354"), photos={"Q1354": _hit("Dhaka")})
    result = await resolve_area_media(_dest())
    assert len(result.items) == 1 and result.clean is True


@pytest.mark.asyncio
async def test_an_entity_photo_error_makes_the_answer_unclean(mocker) -> None:
    _Ladder(mocker, own=_cand("Q1"), city=None, photos={"Q1": _err("Darjeeling")})
    result = await resolve_area_media(_dest())
    assert result.items == [] and result.clean is False


@pytest.mark.asyncio
async def test_a_crashing_provider_is_an_error_not_an_exception(mocker) -> None:
    mocks = _Ladder(mocker, own=_cand("Q1"), city=None, photos={})
    mocks.entity.side_effect = RuntimeError("bug")
    result = await resolve_area_media(_dest())
    assert result.items == [] and result.clean is False


@pytest.mark.asyncio
async def test_stock_is_used_only_after_every_real_photo_fails(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm,wikimedia,opentripmap,pexels")
    stock_item = _media("pexels", "stock.jpg")
    mocks = _Ladder(
        mocker,
        own=_cand("Q2"),
        city=_cand("Q1354"),
        photos={"Q2": _miss("Embassy of France, Dhaka"), "Q1354": _miss("Dhaka")},
        stock=ProviderResult.hit(stock_item),
    )
    result = await resolve_area_media(_dest("Embassy"))
    assert [i.source for i in result.items] == ["pexels"]
    # The city's label is the stock query, not the venue's own.
    mocks.stock.assert_awaited_once_with("Dhaka")
    assert (result.area_name, result.area_wikidata) == ("Dhaka", None)


@pytest.mark.asyncio
async def test_stock_does_not_outrank_a_real_photo(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm,wikimedia,opentripmap,pexels")
    mocks = _Ladder(mocker, own=_cand("Q1"), photos={"Q1": _hit("Darjeeling")}, stock=ProviderResult.hit(_media("pexels")))
    result = await resolve_area_media(_dest())
    assert result.items[0].source == "wikimedia"
    mocks.stock.assert_not_called()


@pytest.mark.asyncio
async def test_stock_is_not_called_without_the_source_token(mocker) -> None:
    mocks = _Ladder(mocker, own=_cand("Q1"), photos={"Q1": _miss("Darjeeling")}, stock=ProviderResult.hit(_media("pexels")))
    result = await resolve_area_media(_dest())
    assert result.items == []
    mocks.stock.assert_not_called()


@pytest.mark.asyncio
async def test_stock_falls_back_to_the_destination_name_without_an_entity(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "pexels")
    mocks = _Ladder(mocker, own=None, city=None, stock=ProviderResult.miss())
    result = await resolve_area_media(_dest("Dooars Taste"))
    assert result.items == [] and result.clean is True
    mocks.stock.assert_awaited_once_with("Dooars Taste")
    mocks.lookup.assert_not_called()  # `wikimedia` is not enabled: no Nominatim calls at all


@pytest.mark.asyncio
async def test_a_stock_error_makes_the_answer_unclean(mocker, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "wikimedia,pexels")
    _Ladder(mocker, own=None, city=None, stock=ProviderResult.error())
    result = await resolve_area_media(_dest())
    assert result.items == [] and result.clean is False


# ── Stock adapter ──────────────────────────────────────────────────────────────


def _photo(*, alt="Aerial view of Dhaka city skyline", width=4000, height=2500,
           photographer="Jane Doe", url="https://images.pexels.com/photos/1/p.jpeg?w=1200&h=627") -> dict:
    return {
        "width": width,
        "height": height,
        "alt": alt,
        "photographer": photographer,
        "src": {"landscape": url, "large": url + "&x=1"},
    }


@pytest.fixture
def pexels_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "PEXELS_API_KEY", "test-key")
    monkeypatch.setattr(settings, "MEDIA_ALLOWED_HOSTS", "upload.wikimedia.org,images.pexels.com")
    return settings


def _patch_search(mocker, photos=None, exc: Exception | None = None):
    effect = exc if exc is not None else None
    return mocker.patch.object(
        pexels_mod, "_search", new=AsyncMock(return_value={"photos": photos or []}, side_effect=effect)
    )


@pytest.mark.asyncio
async def test_pexels_hit_has_a_plain_text_stock_credit(mocker, pexels_on) -> None:
    search = _patch_search(mocker, [_photo()])
    result = await resolve_pexels("Dhaka")
    assert result.status is ProviderStatus.HIT
    assert result.item.source == "pexels"
    assert result.item.attribution == "Photo by Jane Doe on Pexels"
    assert result.item.url.startswith("https://images.pexels.com/")
    assert search.await_args.args[0] == "Dhaka"


@pytest.mark.asyncio
async def test_pexels_description_must_name_the_area(mocker, pexels_on) -> None:
    _patch_search(mocker, [_photo(alt="Sunset over a beach in Goa"), _photo(alt="Mountain lake")])
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.MISS


@pytest.mark.asyncio
async def test_pexels_skips_to_the_first_photo_that_matches(mocker, pexels_on) -> None:
    _patch_search(mocker, [_photo(alt="Beach in Goa"), _photo(alt="Dhaka rooftops", photographer="Ana <b>Lee</b>")])
    result = await resolve_pexels("Dhaka")
    assert result.status is ProviderStatus.HIT
    assert result.item.attribution == "Photo by Ana Lee on Pexels"  # markup removed


@pytest.mark.asyncio
async def test_pexels_size_and_shape_rule_applies(mocker, pexels_on) -> None:
    _patch_search(mocker, [_photo(width=900, height=600), _photo(width=2000, height=3000)])
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.MISS


@pytest.mark.asyncio
async def test_pexels_host_must_be_allowed(mocker, pexels_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_ALLOWED_HOSTS", "upload.wikimedia.org")
    _patch_search(mocker, [_photo()])
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.MISS


@pytest.mark.asyncio
async def test_pexels_without_a_photographer(mocker, pexels_on) -> None:
    _patch_search(mocker, [_photo(photographer="")])
    assert (await resolve_pexels("Dhaka")).item.attribution == "Photo on Pexels"


@pytest.mark.asyncio
async def test_pexels_is_inert_without_a_key_or_a_distinctive_name(mocker, monkeypatch) -> None:
    search = _patch_search(mocker, [_photo()])
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.SKIPPED  # no key
    monkeypatch.setattr(get_settings(), "PEXELS_API_KEY", "test-key")
    # Only generic place words: nothing could identify the area, so no query is sent.
    assert (await resolve_pexels("Road")).status is ProviderStatus.SKIPPED
    assert (await resolve_pexels("Street Food Stalls")).status is ProviderStatus.SKIPPED
    assert (await resolve_pexels(None)).status is ProviderStatus.SKIPPED
    search.assert_not_called()


@pytest.mark.asyncio
async def test_pexels_failure_is_an_error(mocker, pexels_on) -> None:
    _patch_search(mocker, exc=httpx.ConnectError("down"))
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.ERROR


def _http_response(status: int) -> httpx.Response:
    return httpx.Response(status, request=httpx.Request("GET", pexels_mod.PEXELS_SEARCH_URL), json={})


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403, 429])
async def test_pexels_rejected_key_and_rate_limit_are_errors_not_misses(mocker, pexels_on, status) -> None:
    mocker.patch("httpx.AsyncClient.get", new=AsyncMock(return_value=_http_response(status)))
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.ERROR


@pytest.mark.asyncio
async def test_pexels_other_client_errors_are_a_clean_miss(mocker, pexels_on) -> None:
    mocker.patch("httpx.AsyncClient.get", new=AsyncMock(return_value=_http_response(404)))
    assert (await resolve_pexels("Dhaka")).status is ProviderStatus.MISS


# ── Read-time check (shared) ─────────────────────────────────────────────────────


def _row(**over) -> dict:
    row = {
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/a.jpg",
        "source": "wikimedia",
        "attribution": "Jane Doe",
        "fetched_at": "2026-11-28T00:00:00+00:00",
    }
    row.update(over)
    return row


def test_stock_rows_show_only_where_the_caller_allows_the_source(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_ALLOWED_HOSTS", "upload.wikimedia.org,images.pexels.com")
    stock = _row(url="https://images.pexels.com/photos/1/p.jpeg", source="pexels", attribution="Photo by Jo on Pexels")
    assert [i.source for i in items_from_cache([stock], {"wikimedia", "pexels"})] == ["pexels"]
    # The stop read never lists pexels.
    assert items_from_cache([stock], {"osm", "wikimedia", "opentripmap"}) == []


def test_old_rows_are_checked_again_on_read() -> None:
    marked_up = _row(attribution='<a href="x">Jane</a> Doe')
    pdf = _row(url="https://upload.wikimedia.org/wikipedia/commons/a/ab/Gazette.pdf")
    bad_host = _row(url="https://evil.example/a.jpg")
    items = items_from_cache([marked_up, pdf, bad_host], {"wikimedia"})
    assert [i.attribution for i in items] == ["Jane Doe"]
