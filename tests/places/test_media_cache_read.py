"""Read-time cleaning of stored media rows (task 2.3). Pure: no database."""

from __future__ import annotations

from src.places.media_service import _items_from_cache

FETCHED = "2026-11-18T00:00:00Z"
GOOD_JPG = "https://upload.wikimedia.org/wikipedia/commons/f/f0/Asad_gate.jpg?utm_source=commons.wikimedia.org"


def _row(url: str = GOOD_JPG, source: str = "wikimedia", attribution: str | None = "Gary Todd") -> dict:
    return {"url": url, "source": source, "attribution": attribution, "fetched_at": FETCHED}


def test_clean_row_is_returned_unchanged() -> None:
    items = _items_from_cache([_row()])
    assert len(items) == 1
    assert items[0].attribution == "Gary Todd"


def test_markup_credit_is_shown_as_plain_text() -> None:
    raw = ' href="//commons.wikimedia.org/w/index.php?title=User:Newyork3&amp;action=edit" class="new" title="User:Newyork3">Mohammad Reza Domiri Ganji'
    items = _items_from_cache([_row(attribution=raw)])
    assert [i.attribution for i in items] == ["Mohammad Reza Domiri Ganji"]


def test_markup_only_wikimedia_credit_falls_back_to_commons() -> None:
    items = _items_from_cache([_row(attribution=' href="x" class="y">')])
    assert [i.attribution for i in items] == ["Wikimedia Commons"]


def test_markup_only_osm_credit_is_dropped() -> None:
    items = _items_from_cache([_row(source="osm", attribution=' href="x" class="y">')])
    assert items == []


def test_stored_pdf_is_not_shown() -> None:
    pdf = "https://upload.wikimedia.org/wikipedia/commons/0/0c/%E0%A6%AC%E0%A6%BE%E0%A6%82_gazette.pdf?utm_source=commons"
    assert _items_from_cache([_row(url=pdf)]) == []


def test_stored_row_mixed_with_bad_row_keeps_the_good_one() -> None:
    pdf = "https://upload.wikimedia.org/wikipedia/commons/0/0c/Gazette.pdf"
    items = _items_from_cache([_row(url=pdf), _row()])
    assert [i.url for i in items] == [GOOD_JPG]
