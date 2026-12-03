"""Plain-text credits (tasks 2.1, 3.7). Inputs include strings copied from the stored rows."""

from __future__ import annotations

import pytest

from src.geo.media.credit import MAX_CREDIT_CHARS, plain_credit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            '<a href="//commons.wikimedia.org/wiki/User:NahidSultan" title="User:NahidSultan">Nahid Sultan</a>',
            "Nahid Sultan",
        ),
        (
            ' href="//commons.wikimedia.org/w/index.php?title=User:Newyork3&amp;action=edit&amp;redlink=1" '
            'class="new" title="User:Newyork3 (page does not exist)">Mohammad Reza Domiri Ganji',
            "Mohammad Reza Domiri Ganji",
        ),
        (
            'আলী হায়দার খান at  href="https://en.wikipedia.org/wiki/bn:" class="extiw" title="w:bn:">Bangla Wikipedia',
            "আলী হায়দার খান at Bangla Wikipedia",
        ),
        (
            ' rel="nofollow" class="external text" href="https://www.flickr.com/people/87296837@N00">Tony Webster',
            "Tony Webster",
        ),
        ("Tom &amp; Jerry", "Tom & Jerry"),
        ("It&#39;s &lt;fine&gt;", "It's fine"),
        ("Gary Todd", "Gary Todd"),
        ("  Gary \n   Todd  ", "Gary Todd"),
        ("a > b", "a b"),
    ],
)
def test_visible_text_only(raw: str, expected: str) -> None:
    assert plain_credit(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        ' href="x" class="y">',
        '<span></span>',
        "   ",
        "",
        None,
        12,
    ],
)
def test_markup_only_or_empty_becomes_empty(raw: object) -> None:
    assert plain_credit(raw) == ""


def test_result_is_capped() -> None:
    out = plain_credit("A" * (MAX_CREDIT_CHARS + 100))
    assert len(out) == MAX_CREDIT_CHARS


def test_no_markup_or_attribute_text_survives() -> None:
    raw = (
        '<a href="https://example.org/x" title="t">Name</a> '
        'and href="https://example.org/y" class="z">More'
    )
    out = plain_credit(raw)
    assert "href" not in out and "<" not in out and ">" not in out and "=" not in out
    assert out == "Name and More"
