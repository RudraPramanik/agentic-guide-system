"""Wikimedia Commons photo for a place, tied to the place by evidence. Fail-soft.

The ladder runs in this order, and the first showable photo wins:
1. the place's `wikimedia_commons` tag (`File:` title, or `Category:` resolved to a file in it);
2. an OSM `image` tag that points at a Commons file page or a Commons upload URL;
3. the place's Wikidata image (`P18`);
4. the place's Wikipedia lead image;
5. a Commons coordinate search within GEOSEARCH_RADIUS_M whose title shares a distinctive word
   with the place name, nearest first.

A step with no input makes no call. There is no name-only search. A provider error (timeout,
connection error, HTTP 429 or 5xx) is reported as ERROR, so the caller does not cache it as a miss.
"""

from __future__ import annotations

import math
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.media.credit import plain_credit
from src.geo.media.name_match import distinctive_words, shares_distinctive_word
from src.geo.media.outcome import MediaProviderError, ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.geo.media.still_image import (
    commons_record_is_still_image,
    hero_dimensions_ok,
    lead_file_name_ok,
    url_is_still_image,
)
from src.geo.media.url_policy import check_provider_url

logger = get_logger(__name__)

_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=8.0, write=5.0, pool=5.0)
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
GEOSEARCH_RADIUS_M = 200
GEOSEARCH_LIMIT = 10
CATEGORY_MEMBER_LIMIT = 10
_IMAGEINFO_PROPS = "url|extmetadata|mime|size"
_CREDIT_FALLBACK = "Wikimedia Commons"
_QID = re.compile(r"^Q[1-9]\d{0,15}$")
_WIKI_LANG = re.compile(r"^[a-z]{2,3}(?:-[a-z]{2,8})?$")


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.is_server_error
    return False


def _user_agent() -> str | None:
    settings = get_settings()
    for value in (settings.WIKIMEDIA_USER_AGENT, settings.NOMINATIM_USER_AGENT):
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=1, max=4),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def _get_json(url: str, params: dict[str, str], user_agent: str) -> dict:
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        response = await client.get(
            url,
            params=params,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
        )
    # 429 and 5xx are "no answer" (raised). Other 4xx are a clean miss (empty).
    if response.status_code == 429 or response.status_code >= 500:
        response.raise_for_status()
    if 400 <= response.status_code < 500:
        return {}
    data = response.json()
    return data if isinstance(data, dict) else {}


async def _api(url: str, params: dict[str, str], user_agent: str) -> dict:
    try:
        return await _get_json(url, params, user_agent)
    except (httpx.HTTPError, ValueError) as exc:
        raise MediaProviderError(type(exc).__name__) from exc


async def _imageinfo(titles: list[str], user_agent: str) -> dict[str, dict]:
    """File record per title, one request for the whole batch. Aliases follow MediaWiki normalization."""
    if not titles:
        return {}
    data = await _api(
        COMMONS_API,
        {
            "action": "query",
            "format": "json",
            "prop": "imageinfo",
            "iiprop": _IMAGEINFO_PROPS,
            "titles": "|".join(titles[:50]),
        },
        user_agent,
    )
    query = data.get("query") or {}
    pages = query.get("pages") or {}
    records: dict[str, dict] = {}
    if isinstance(pages, dict):
        for page in pages.values():
            if not isinstance(page, dict):
                continue
            infos = page.get("imageinfo") or []
            title = page.get("title")
            if isinstance(title, str) and infos and isinstance(infos[0], dict):
                records[title] = infos[0]
    for alias in query.get("normalized") or []:
        if isinstance(alias, dict) and alias.get("to") in records:
            records[str(alias.get("from"))] = records[alias["to"]]
    return records


def _credit_value(block: object) -> str:
    if isinstance(block, dict):
        return str(block.get("value") or "")
    if isinstance(block, str):
        return block
    return ""


def _candidate(record: dict) -> PlaceMedia | None:
    """A file record as a showable item, or None when it fails a rule (the ladder moves on)."""
    if not commons_record_is_still_image(record.get("mime"), record.get("width")):
        return None
    url = record.get("url")
    if not isinstance(url, str) or not check_provider_url("wikimedia", url, logger):
        return None
    if not url_is_still_image(url):
        return None
    meta = record.get("extmetadata") or {}
    if not isinstance(meta, dict):
        meta = {}
    credit = (
        plain_credit(_credit_value(meta.get("Artist")))
        or plain_credit(_credit_value(meta.get("Credit")))
        or _CREDIT_FALLBACK
    )
    return PlaceMedia(
        url=url,
        source="wikimedia",
        attribution=credit,
        fetched_at=datetime.now(timezone.utc),
    )


# Extra rule on a file record, given its title: lets the area photo ask for a hero-shaped image.
RecordFilter = Callable[[str, dict], bool]


async def _first_showable(
    titles: list[str], user_agent: str, accept: RecordFilter | None = None
) -> PlaceMedia | None:
    """The first title, in the given order, whose file record is a showable still image
    (and passes `accept` when one is given)."""
    records = await _imageinfo(titles, user_agent)
    for title in titles:
        record = records.get(title)
        if record is None:
            continue
        if accept is not None and not accept(title, record):
            continue
        item = _candidate(record)
        if item is not None:
            return item
    return None


async def _category_files(category: str, user_agent: str) -> list[str]:
    data = await _api(
        COMMONS_API,
        {
            "action": "query",
            "format": "json",
            "list": "categorymembers",
            "cmtitle": category,
            "cmtype": "file",
            "cmlimit": str(CATEGORY_MEMBER_LIMIT),
        },
        user_agent,
    )
    members = (data.get("query") or {}).get("categorymembers") or []
    return [
        m["title"]
        for m in members
        if isinstance(m, dict) and isinstance(m.get("title"), str)
    ]


async def _from_commons_tag(raw: object, user_agent: str) -> PlaceMedia | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    value = raw.strip()
    if value.lower().startswith("category:"):
        titles = await _category_files(value, user_agent)
        return await _first_showable(titles, user_agent)
    title = value if value.lower().startswith("file:") else f"File:{value}"
    return await _first_showable([title], user_agent)


def _commons_title_from_url(value: object) -> str | None:
    """`File:` title for a Commons file page or Commons upload URL (thumbnail or original). Else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parts = urlsplit(value.strip())
    except ValueError:
        return None
    if parts.scheme.lower() != "https":
        return None
    host = (parts.hostname or "").lower()
    path = unquote(parts.path)
    if host == "commons.wikimedia.org" and path.startswith("/wiki/"):
        name = path[len("/wiki/"):]
        if name.lower().startswith("file:") and len(name) > len("file:"):
            return "File:" + name.split(":", 1)[1]
        return None
    if host == "upload.wikimedia.org" and path.startswith("/wikipedia/commons/"):
        segments = [s for s in path.split("/") if s]
        # /wikipedia/commons/<a>/<ab>/<File>
        # /wikipedia/commons/thumb/<a>/<ab>/<File>/<NNpx-File>
        index = 5 if len(segments) > 2 and segments[2] == "thumb" else 4
        if len(segments) > index and segments[index]:
            return f"File:{segments[index]}"
    return None


async def _from_osm_image_tag(raw: object, user_agent: str) -> PlaceMedia | None:
    title = _commons_title_from_url(raw)
    if title is None:
        return None
    return await _first_showable([title], user_agent)


async def _from_wikidata(raw: object, user_agent: str) -> PlaceMedia | None:
    if not isinstance(raw, str):
        return None
    qid = raw.strip().upper()
    if not _QID.match(qid):
        return None
    data = await _api(
        WIKIDATA_API,
        {"action": "wbgetclaims", "format": "json", "entity": qid, "property": "P18"},
        user_agent,
    )
    claims = (data.get("claims") or {}).get("P18") or []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, str) and value.strip():
            return await _first_showable([f"File:{value.strip()}"], user_agent)
    return None


async def _from_wikipedia(
    raw: object, user_agent: str, accept: RecordFilter | None = None
) -> PlaceMedia | None:
    if not isinstance(raw, str) or ":" not in raw:
        return None
    lang, _, title = raw.strip().partition(":")
    lang = lang.strip().lower()
    title = title.strip()
    if not title or not _WIKI_LANG.match(lang):
        return None
    data = await _api(
        f"https://{lang}.wikipedia.org/w/api.php",
        {
            "action": "query",
            "format": "json",
            "prop": "pageimages",
            "piprop": "name",
            "redirects": "1",
            "titles": title,
        },
        user_agent,
    )
    pages = (data.get("query") or {}).get("pages") or {}
    if not isinstance(pages, dict):
        return None
    for page in pages.values():
        if not isinstance(page, dict):
            continue
        image = page.get("pageimage")
        if isinstance(image, str) and image.strip():
            return await _first_showable([f"File:{image.strip()}"], user_agent, accept)
    return None


def _distance(hit: dict) -> float:
    value = hit.get("dist")
    return float(value) if isinstance(value, (int, float)) else math.inf


async def _from_nearby(name: str | None, point: tuple[float, float] | None, user_agent: str) -> PlaceMedia | None:
    if point is None or not distinctive_words(name):
        return None
    lat, lon = point
    data = await _api(
        COMMONS_API,
        {
            "action": "query",
            "format": "json",
            "list": "geosearch",
            "gscoord": f"{lat:.6f}|{lon:.6f}",
            "gsradius": str(GEOSEARCH_RADIUS_M),
            "gsnamespace": "6",
            "gslimit": str(GEOSEARCH_LIMIT),
        },
        user_agent,
    )
    hits = (data.get("query") or {}).get("geosearch") or []
    ordered = sorted(
        (h for h in hits if isinstance(h, dict) and isinstance(h.get("title"), str)),
        key=_distance,
    )
    titles = [h["title"] for h in ordered if shares_distinctive_word(name, h["title"])]
    return await _first_showable(titles, user_agent)


async def resolve_wikimedia(place: PlaceSnapshot) -> ProviderResult:
    user_agent = _user_agent()
    if user_agent is None:
        return ProviderResult.skipped()
    tags = place.tags
    point = place.point
    steps = (
        ("commons_tag", lambda: _from_commons_tag(tags.get("wikimedia_commons"), user_agent)),
        ("osm_image_tag", lambda: _from_osm_image_tag(tags.get("image"), user_agent)),
        ("wikidata", lambda: _from_wikidata(tags.get("wikidata"), user_agent)),
        ("wikipedia", lambda: _from_wikipedia(tags.get("wikipedia"), user_agent)),
        ("nearby", lambda: _from_nearby(place.name, point, user_agent)),
    )
    errored = False
    for step_name, step in steps:
        try:
            item = await step()
        except MediaProviderError as exc:
            errored = True
            logger.warning(
                "wikimedia_step_failed",
                place_id=str(place.id),
                step=step_name,
                error=str(exc),
            )
            continue
        if item is not None:
            return ProviderResult.hit(item)
    return ProviderResult.error() if errored else ProviderResult.miss()


# --- Destination area photo: one Wikidata entity -> one hero-shaped image ------------------------

MAX_MAIN_IMAGE_CLAIMS = 3


def _hero_main_ok(title: str, record: dict) -> bool:
    return hero_dimensions_ok(record.get("width"), record.get("height"))


def _hero_lead_ok(title: str, record: dict) -> bool:
    return lead_file_name_ok(title) and hero_dimensions_ok(record.get("width"), record.get("height"))


@dataclass(frozen=True)
class EntityPhoto:
    """A Wikidata entity's English label and the photo found for it (hit, miss, error, or skipped)."""

    label: str | None
    result: ProviderResult


def _entity_label(entity: dict) -> str | None:
    value = ((entity.get("labels") or {}).get("en") or {}).get("value")
    return value.strip() if isinstance(value, str) and value.strip() else None


def _main_image_titles(entity: dict) -> list[str]:
    """`File:` titles of the entity's main image (P18), best claim first, deprecated claims skipped."""
    claims = (entity.get("claims") or {}).get("P18") or []
    ranked = sorted(
        (c for c in claims if isinstance(c, dict) and c.get("rank") != "deprecated"),
        key=lambda c: 0 if c.get("rank") == "preferred" else 1,
    )
    titles: list[str] = []
    for claim in ranked:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, str) and value.strip():
            titles.append(f"File:{value.strip()}")
        if len(titles) >= MAX_MAIN_IMAGE_CLAIMS:
            break
    return titles


def _enwiki_title(entity: dict) -> str | None:
    value = ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title")
    return value.strip() if isinstance(value, str) and value.strip() else None


async def resolve_entity_photo(qid: str) -> EntityPhoto:
    """Hero photo for a Wikidata entity: main image (P18), then the English Wikipedia lead image.

    Each must be a still image, at least 1200 by 675 px, ratio 1.3 to 2.4; a lead image must also
    not be named like a map, flag, seal, or logo. The page banner (P948) is never used: it is about
    7:1 and 300 px tall. One Wikidata call, then Commons and Wikipedia calls only for what exists.
    """
    user_agent = _user_agent()
    if user_agent is None:
        return EntityPhoto(None, ProviderResult.skipped())
    entity_id = qid.strip().upper() if isinstance(qid, str) else ""
    if not _QID.match(entity_id):
        return EntityPhoto(None, ProviderResult.skipped())
    try:
        data = await _api(
            WIKIDATA_API,
            {
                "action": "wbgetentities",
                "format": "json",
                "ids": entity_id,
                "props": "claims|labels|sitelinks",
                "languages": "en",
                "sitefilter": "enwiki",
            },
            user_agent,
        )
    except MediaProviderError as exc:
        logger.warning("area_entity_failed", qid=entity_id, error=str(exc))
        return EntityPhoto(None, ProviderResult.error())
    entity = (data.get("entities") or {}).get(entity_id)
    if not isinstance(entity, dict) or "missing" in entity:
        return EntityPhoto(None, ProviderResult.miss())
    label = _entity_label(entity)

    steps: list[tuple[str, Callable[[], Awaitable[PlaceMedia | None]]]] = []
    main_titles = _main_image_titles(entity)
    if main_titles:
        steps.append(("main_image", lambda: _first_showable(main_titles, user_agent, _hero_main_ok)))
    lead_title = _enwiki_title(entity)
    if lead_title:
        steps.append(("lead_image", lambda: _from_wikipedia(f"en:{lead_title}", user_agent, _hero_lead_ok)))

    errored = False
    for step_name, step in steps:
        try:
            item = await step()
        except MediaProviderError as exc:
            errored = True
            logger.warning("area_entity_step_failed", qid=entity_id, step=step_name, error=str(exc))
            continue
        if item is not None:
            return EntityPhoto(label, ProviderResult.hit(item))
    return EntityPhoto(label, ProviderResult.error() if errored else ProviderResult.miss())
