"""Still-image rules (tasks 2.2). Documents, scans, vector art, audio and video are not showable."""

from __future__ import annotations

import pytest

from src.geo.media.still_image import (
    MIN_STILL_WIDTH_PX,
    commons_record_is_still_image,
    url_is_still_image,
)


@pytest.mark.parametrize("mime", ["image/jpeg", "image/png", "image/webp", "image/gif", "IMAGE/JPEG"])
def test_raster_types_at_size_are_showable(mime: str) -> None:
    assert commons_record_is_still_image(mime, 1200) is True


@pytest.mark.parametrize(
    "mime",
    [
        "application/pdf",
        "image/tiff",
        "image/svg+xml",
        "image/vnd.djvu",
        "audio/ogg",
        "video/webm",
        "",
        None,
    ],
)
def test_non_still_types_are_rejected(mime: object) -> None:
    assert commons_record_is_still_image(mime, 2000) is False


def test_width_boundary() -> None:
    assert MIN_STILL_WIDTH_PX == 400
    assert commons_record_is_still_image("image/png", 400) is True
    assert commons_record_is_still_image("image/png", 399) is False


def test_tiny_image_is_rejected() -> None:
    assert commons_record_is_still_image("image/jpeg", 200) is False


@pytest.mark.parametrize("width", [None, "1200", True, 12.5])
def test_non_integer_width_is_rejected(width: object) -> None:
    assert commons_record_is_still_image("image/jpeg", width) is False


@pytest.mark.parametrize(
    "url",
    [
        "https://upload.wikimedia.org/wikipedia/commons/f/f0/Asad_gate.jpg?utm_source=commons.wikimedia.org",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/Map.svg.png",
        "https://upload.wikimedia.org/wikipedia/commons/6/68/New_Market_Baitul_Aman_Jame_Mosque_4.JPG",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/pdf_icon.png",
        "https://example.org/photo",
    ],
)
def test_image_urls_pass(url: str) -> None:
    assert url_is_still_image(url) is True


@pytest.mark.parametrize(
    "url",
    [
        # Real stored shapes: a Bengali gazette PDF, a percent-encoded name, and a TIFF
        "https://upload.wikimedia.org/wikipedia/commons/0/0c/%E0%A6%AC%E0%A6%BE%E0%A6%82_gazette.pdf?utm_source=commons",
        "https://upload.wikimedia.org/wikipedia/commons/0/0c/Gazette.PDF",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/scan.tif",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/scan.tiff",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/diagram.svg",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/talk.ogg",
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/clip.webm",
    ],
)
def test_non_image_file_names_are_rejected(url: str) -> None:
    assert url_is_still_image(url) is False


@pytest.mark.parametrize("url", ["", "   ", None, 7])
def test_blank_or_non_string_urls_are_rejected(url: object) -> None:
    assert url_is_still_image(url) is False
