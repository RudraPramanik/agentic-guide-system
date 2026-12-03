"""`GET /destinations/{id}/media`: contract, cache semantics, and bounds.

The ladder is faked, so these tests cover the route and the service: what is stored, what is
returned, and when the providers are called.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.config import get_settings
from src.destinations import media_service
from src.destinations.media_service import DestinationMediaService
from src.destinations.models import Destination
from src.destinations.schemas import DestinationOut
from src.geo.media.area import AreaResolution
from src.geo.media.schemas import PlaceMedia
from src.places.schemas import PlaceOut

_LADDER = "src.destinations.media_service.resolve_area_media"


def _item(source: str = "wikimedia") -> PlaceMedia:
    return PlaceMedia(
        url=f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{uuid.uuid4().hex}.jpg",
        source=source,
        attribution="Jane Doe",
        fetched_at=datetime.now(UTC),
    )


def _found(name: str = "Darjeeling", qid: str = "Q169997", clean: bool = True) -> AreaResolution:
    return AreaResolution(items=[_item()], area_name=name, area_wikidata=qid, clean=clean)


EMPTY_CLEAN = AreaResolution(items=[], area_name=None, area_wikidata=None, clean=True)
EMPTY_ERROR = AreaResolution(items=[], area_name=None, area_wikidata=None, clean=False)


class _Fake:
    """A fake ladder that counts its calls."""

    def __init__(self, result: AreaResolution, delay: float = 0.0) -> None:
        self.result = result
        self.delay = delay
        self.calls = 0

    async def __call__(self, area):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.result


@pytest.fixture(autouse=True)
def _fresh_state():
    media_service._reset_state_for_tests()
    yield
    media_service._reset_state_for_tests()


@pytest.fixture
def media_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDIA_ENRICH_ENABLED", True)
    monkeypatch.setattr(settings, "MEDIA_AREA_BUDGET_SECONDS", 10.0)
    return settings


async def _destination(db_session, name: str = "Darjeeling") -> Destination:
    dest = Destination(
        name=name,
        country="IN",
        display_name=f"{name}, India",
        osm_place_id=f"node/area-{uuid.uuid4().hex[:8]}",
        lat=27.04,
        lng=88.26,
    )
    db_session.add(dest)
    await db_session.commit()
    return dest


def _patch_ladder(monkeypatch, fake) -> None:
    monkeypatch.setattr(_LADDER, fake)


# ── Contract ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_destination_with_a_photo(client, db_session, monkeypatch, media_on) -> None:
    fake = _Fake(_found())
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    response = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["area_name"] == "Darjeeling"
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert set(item) == {"url", "source", "attribution", "fetched_at"}
    assert item["source"] == "wikimedia"
    await db_session.refresh(dest)
    assert dest.media and dest.area_name == "Darjeeling" and dest.area_wikidata == "Q169997"


@pytest.mark.asyncio
async def test_unknown_destination_is_404(client, media_on) -> None:
    response = await client.get(f"/api/v1/destinations/{uuid.uuid4()}/media")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False and body["code"] and body["message"]


@pytest.mark.asyncio
async def test_no_authentication_is_needed(client, db_session, monkeypatch, media_on) -> None:
    _patch_ladder(monkeypatch, _Fake(_found()))
    dest = await _destination(db_session)
    assert "authorization" not in client.headers and not client.cookies
    response = await client.get(f"/api/v1/destinations/{dest.id}/media")
    assert response.status_code == 200


def test_existing_outputs_have_no_media_field() -> None:
    assert "media" not in DestinationOut.model_fields
    assert "media" not in PlaceOut.model_fields


# ── Cache semantics ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_stored_photo_is_served_without_a_provider_call(client, db_session, monkeypatch, media_on) -> None:
    fake = _Fake(_found())
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    first = await client.get(f"/api/v1/destinations/{dest.id}/media")
    second = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert first.json()["data"] == second.json()["data"]
    assert fake.calls == 1


@pytest.mark.asyncio
async def test_a_clean_miss_is_remembered(client, db_session, monkeypatch, media_on) -> None:
    fake = _Fake(EMPTY_CLEAN)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    first = await client.get(f"/api/v1/destinations/{dest.id}/media")
    second = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert first.json()["data"] == {"area_name": None, "items": []} == second.json()["data"]
    assert fake.calls == 1
    await db_session.refresh(dest)
    assert dest.media == []


@pytest.mark.asyncio
async def test_an_error_is_not_remembered_and_the_next_read_retries(
    client, db_session, monkeypatch, media_on
) -> None:
    fake = _Fake(EMPTY_ERROR)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    first = await client.get(f"/api/v1/destinations/{dest.id}/media")
    assert first.status_code == 200 and first.json()["data"]["items"] == []
    await db_session.refresh(dest)
    assert dest.media is None  # unresolved, not "no photo"

    media_service._reset_state_for_tests()  # the cooldown has passed
    fake.result = _found()
    second = await client.get(f"/api/v1/destinations/{dest.id}/media")
    assert fake.calls == 2
    assert len(second.json()["data"]["items"]) == 1


@pytest.mark.asyncio
async def test_a_found_photo_is_kept_even_if_the_answer_is_not_clean(
    client, db_session, monkeypatch, media_on
) -> None:
    _patch_ladder(monkeypatch, _Fake(_found(clean=False)))
    dest = await _destination(db_session)
    response = await client.get(f"/api/v1/destinations/{dest.id}/media")
    assert len(response.json()["data"]["items"]) == 1
    await db_session.refresh(dest)
    assert dest.media


@pytest.mark.asyncio
async def test_old_rows_are_checked_again_on_read(client, db_session, monkeypatch, media_on) -> None:
    fake = _Fake(_found())
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)
    dest.area_name = "Darjeeling"
    dest.media = [
        {
            "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Gazette.pdf",
            "source": "wikimedia",
            "attribution": "Jane",
            "fetched_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Ok.jpg",
            "source": "wikimedia",
            "attribution": '<a href="x">Jane</a> Doe',
            "fetched_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Stop.jpg",
            "source": "opentripmap",  # not a source the area read may show
            "attribution": "Jane",
            "fetched_at": "2026-11-28T00:00:00+00:00",
        },
    ]
    await db_session.commit()

    response = await client.get(f"/api/v1/destinations/{dest.id}/media")

    items = response.json()["data"]["items"]
    assert [i["attribution"] for i in items] == ["Jane Doe"]
    assert fake.calls == 0


@pytest.mark.asyncio
async def test_a_stored_row_that_no_longer_passes_shows_no_area_name(
    client, db_session, monkeypatch, media_on
) -> None:
    _patch_ladder(monkeypatch, _Fake(_found()))
    dest = await _destination(db_session)
    dest.area_name = "Darjeeling"
    dest.media = [{"url": "http://insecure.example/a.jpg", "source": "wikimedia", "attribution": "x", "fetched_at": "2026-11-28T00:00:00+00:00"}]
    await db_session.commit()
    data = (await client.get(f"/api/v1/destinations/{dest.id}/media")).json()["data"]
    assert data == {"area_name": None, "items": []}


# ── Bounds ────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_media_disabled_makes_no_call(client, db_session, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_ENRICH_ENABLED", False)
    fake = _Fake(_found())
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    response = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert response.status_code == 200
    assert response.json()["data"] == {"area_name": None, "items": []}
    assert fake.calls == 0
    await db_session.refresh(dest)
    assert dest.media is None


@pytest.mark.asyncio
async def test_budget_expiry_returns_empty_and_stores_nothing(
    client, db_session, monkeypatch, media_on
) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_AREA_BUDGET_SECONDS", 0.05)
    fake = _Fake(_found(), delay=1.0)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    response = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert response.status_code == 200
    assert response.json()["data"] == {"area_name": None, "items": []}
    await db_session.refresh(dest)
    assert dest.media is None


@pytest.mark.asyncio
async def test_cooldown_after_a_failure_skips_the_providers(
    client, db_session, monkeypatch, media_on
) -> None:
    fake = _Fake(EMPTY_ERROR)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)

    await client.get(f"/api/v1/destinations/{dest.id}/media")
    again = await client.get(f"/api/v1/destinations/{dest.id}/media")

    assert fake.calls == 1
    assert again.status_code == 200 and again.json()["data"]["items"] == []


@pytest.mark.asyncio
async def test_a_crashing_ladder_is_a_200_with_no_items(client, db_session, monkeypatch, media_on) -> None:
    async def boom(area):
        raise RuntimeError("provider bug")

    _patch_ladder(monkeypatch, boom)
    dest = await _destination(db_session)
    response = await client.get(f"/api/v1/destinations/{dest.id}/media")
    assert response.status_code == 200
    assert response.json()["data"]["items"] == []
    await db_session.refresh(dest)
    assert dest.media is None


@pytest.mark.asyncio
async def test_concurrent_reads_cause_one_resolution(
    db_session, test_engine, monkeypatch, media_on
) -> None:
    fake = _Fake(_found(), delay=0.2)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)
    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def read():
        async with factory() as session:
            return await DestinationMediaService(session).get(dest.id)

    first, second = await asyncio.gather(read(), read())

    assert fake.calls == 1
    assert len(first.items) == 1 and first == second
    assert media_service._locks == {}  # the per-destination lock table does not grow


@pytest.mark.asyncio
async def test_concurrent_reads_after_a_failure_do_not_both_resolve(
    db_session, test_engine, monkeypatch, media_on
) -> None:
    fake = _Fake(EMPTY_ERROR, delay=0.2)
    _patch_ladder(monkeypatch, fake)
    dest = await _destination(db_session)
    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def read():
        async with factory() as session:
            return await DestinationMediaService(session).get(dest.id)

    first, second = await asyncio.gather(read(), read())

    assert fake.calls == 1  # the waiting read saw the cooldown, not a second resolution
    assert first.items == [] and second.items == []
