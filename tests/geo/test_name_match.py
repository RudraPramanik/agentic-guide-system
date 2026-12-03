"""Distinctive-word matching for the nearby step (tasks 3.5). Pure."""

from __future__ import annotations

import pytest

from src.geo.media.name_match import distinctive_words, shares_distinctive_word


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Tiger Hill", {"tiger"}),
        ("Baitul Aman Jame Masjid", {"baitul", "aman"}),
        ("Asad Gate", {"asad"}),
        ("Street Food Stalls", set()),
        ("The Old Fort", set()),
        ("Ox Bridge", set()),
        ("", set()),
        (None, set()),
    ],
)
def test_distinctive_words(name: str | None, expected: set[str]) -> None:
    assert set(distinctive_words(name)) == expected


def test_accents_fold_both_ways() -> None:
    assert distinctive_words("Café Rouge") == {"cafe", "rouge"}
    assert shares_distinctive_word("Café Rouge", "File:Cafe_Rouge_front.jpg")


def test_case_is_ignored() -> None:
    assert shares_distinctive_word("TIGER HILL", "File:tiger hill sunrise.jpg")


def test_unrelated_title_is_rejected() -> None:
    assert not shares_distinctive_word("Tiger Hill", "File:Mountain sunrise.jpg")


def test_title_without_prefix_and_extension_still_matches() -> None:
    assert shares_distinctive_word("Asad Gate", "Asad_gate.jpg")


def test_generic_word_alone_does_not_match() -> None:
    # "mosque" is generic, so a title that only says mosque is not evidence for "X Mosque"
    assert not shares_distinctive_word("Jame Mosque", "File:Any mosque in the world.jpg")


def test_bengali_name_token_matches_bengali_title() -> None:
    name = "বাইতুল আমান জামে মসজিদ"
    assert set(distinctive_words(name)) == {"বাইতুল", "আমান"}
    assert shares_distinctive_word(name, "File:বাইতুল আমান মসজিদ.jpg")


def test_bengali_vowel_signs_do_not_split_words() -> None:
    # A split at a combining vowel sign would produce fragments that never match.
    assert "সার্ক" in distinctive_words("সার্ক ফোয়ারা")


def test_latin_name_does_not_match_bengali_title() -> None:
    # Known limit (see design.md, spike findings): SAARC's nearby files are Bengali titles.
    assert not shares_distinctive_word("SAARC Fountain", "File:সার্ক ফোয়ারা.jpg")
