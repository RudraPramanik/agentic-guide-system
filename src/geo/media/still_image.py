"""Still-image rules for showable media. Pure checks: no I/O.

Two checks, used at different points:
- `commons_record_is_still_image`: decided from Commons' own `mime` and `width` on the file record,
  before a candidate is accepted. This is the storage rule.
- `url_is_still_image`: a filename check on a URL. It runs on read so a row stored before a rule
  change is not shown as a PDF or a TIFF. It is a denylist of known non-image extensions, so an
  unusual image URL with no extension is still allowed.
"""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

MIN_STILL_WIDTH_PX = 400

STILL_IMAGE_MIME_TYPES = frozenset(
    {"image/jpeg", "image/png", "image/webp", "image/gif"}
)

# Documents, scans, vector art, audio, and video. An <img> cannot show these.
NON_STILL_EXTENSIONS = frozenset(
    {
        "pdf", "djvu", "djv", "tif", "tiff", "svg", "svgz", "xcf",
        "ogg", "oga", "ogv", "opus", "flac", "wav", "mp3", "mp4", "webm", "mkv",
        "stl", "ps", "eps",
    }
)


def commons_record_is_still_image(mime: object, width: object) -> bool:
    """A Commons file record is a showable still image: a raster mime type and a usable width."""
    if not isinstance(mime, str) or mime.strip().lower() not in STILL_IMAGE_MIME_TYPES:
        return False
    if isinstance(width, bool) or not isinstance(width, int):
        return False
    return width >= MIN_STILL_WIDTH_PX


# Hero rule for the destination area photo. The frontend hero is 16:9 (21:9 on wide screens) and
# fills its height, so the image must be sharp across it and shaped like a photograph: not a thin
# page banner or panorama (about 7:1, 300 px tall), not a portrait or a near-square.
MIN_HERO_WIDTH_PX = 1200
MIN_HERO_HEIGHT_PX = 675
MIN_HERO_RATIO = 1.3  # keeps 4:3 (1.33), the shape of many ordinary photos
MAX_HERO_RATIO = 2.4

# Words in a Wikipedia lead image file name that mark a map, flag, seal, or logo. Whole words only,
# so "Flagstaff" and "Mapleton" are not rejected.
_NON_PHOTO_WORDS = frozenset(
    {"map", "maps", "locator", "flag", "flags", "seal", "logo", "emblem", "arms", "coa"}
)


def hero_dimensions_ok(width: object, height: object) -> bool:
    """Size and shape rule for a hero photo: at least 1200 by 675 px, ratio 1.3 to 2.4."""
    if isinstance(width, bool) or not isinstance(width, int):
        return False
    if isinstance(height, bool) or not isinstance(height, int):
        return False
    if width <= 0 or height <= 0:
        return False
    if width < MIN_HERO_WIDTH_PX or height < MIN_HERO_HEIGHT_PX:
        return False
    return MIN_HERO_RATIO <= width / height <= MAX_HERO_RATIO


def lead_file_name_ok(file_title: object) -> bool:
    """False when a lead image's file name marks it as a map, locator, flag, seal, or logo."""
    if not isinstance(file_title, str) or not file_title.strip():
        return False
    name = file_title.split(":", 1)[1] if file_title.lower().startswith("file:") else file_title
    words = {w for w in re.split(r"[^0-9a-z]+", name.lower()) if w}
    return not (words & _NON_PHOTO_WORDS)


def url_is_still_image(url: object) -> bool:
    """False when the URL's file name ends in a known non-image extension."""
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        path = unquote(urlsplit(url.strip()).path)
    except ValueError:
        return False
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return True
    extension = name.rsplit(".", 1)[-1].lower()
    return extension not in NON_STILL_EXTENSIONS
