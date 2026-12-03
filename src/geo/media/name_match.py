"""Distinctive-word matching between a place name and a Commons file title. Pure: no I/O.

A nearby Commons file is accepted only if its title shares a distinctive word with the place name.
Distinctive means: not a stop word and not a generic place word ("mosque", "park", "road", ...),
and at least MIN_TOKEN_CHARS long. Accents are folded and case is ignored on both sides, so
"Café" matches "Cafe". Letters, combining marks, and digits form a word, so Bengali and Hindi
names tokenize correctly (a split at a combining vowel sign would break them).
"""

from __future__ import annotations

import unicodedata

MIN_TOKEN_CHARS = 3

_STOP_WORDS = {
    "the", "and", "for", "from", "with", "near", "old", "new",
    "of", "in", "at", "on", "to", "a", "an", "de", "la", "le", "da", "di", "du", "del", "el",
}
_GENERIC_PLACE_WORDS = {
    "gate", "mosque", "masjid", "jame", "jami", "mazar", "dargah", "church", "temple", "mandir",
    "museum", "fort", "park", "market", "bazar", "bazaar", "hall", "road", "street", "station",
    "bridge", "tower", "palace", "memorial", "monument", "statue", "garden", "gardens", "lake",
    "hill", "hills", "food", "stalls", "stall", "building", "house", "school", "college",
    "university", "hospital", "square", "chowk", "cinema", "theatre", "theater", "view",
    "point", "viewpoint", "shop", "shops", "restaurant", "hotel", "center", "centre",
    # Bengali forms of the same generic words
    "মসজিদ", "জামে", "মন্দির", "মাজার", "পার্ক", "বাজার", "সেতু", "জাদুঘর", "স্টেশন",
}


def _fold(text: str) -> str:
    """NFKD, then drop accents that sit on a Latin letter, then casefold.

    Only Latin accents are dropped. A combining mark after a Bengali (or other non-Latin) letter is
    part of the word (vowel signs, virama), so it is kept.
    """
    out: list[str] = []
    last_base_is_latin = False
    for ch in unicodedata.normalize("NFKD", text):
        if unicodedata.category(ch) == "Mn":
            if not last_base_is_latin:
                out.append(ch)
            continue
        out.append(ch)
        last_base_is_latin = ch.isalpha() and ord(ch) <= 0x024F
    return "".join(out).casefold()


_STOP_FOLDED = frozenset(_fold(w) for w in _STOP_WORDS)
_GENERIC_FOLDED = frozenset(_fold(w) for w in _GENERIC_PLACE_WORDS)


def _tokens(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for ch in _fold(text):
        if unicodedata.category(ch)[0] in "LMN":
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def distinctive_words(name: str | None) -> frozenset[str]:
    """Words of a place name that can identify it. Empty when none can (for example "Street Food Stalls")."""
    if not isinstance(name, str) or not name.strip():
        return frozenset()
    return frozenset(
        token
        for token in _tokens(name)
        if len(token) >= MIN_TOKEN_CHARS
        and token not in _STOP_FOLDED
        and token not in _GENERIC_FOLDED
    )


def _title_words(title: str) -> set[str]:
    base = title.split(":", 1)[1] if title.lower().startswith("file:") else title
    if "." in base:
        base = base.rsplit(".", 1)[0]
    return set(_tokens(base))


def text_shares_distinctive_word(name: str | None, text: object) -> bool:
    """True when free text (a photo description, not a file title) contains a distinctive word of the name."""
    words = distinctive_words(name)
    if not words or not isinstance(text, str) or not text.strip():
        return False
    return bool(words & set(_tokens(text)))


def shares_distinctive_word(name: str | None, title: str) -> bool:
    """True when the file title (without `File:` and extension) contains a distinctive word of the name."""
    words = distinctive_words(name)
    if not words or not isinstance(title, str):
        return False
    return bool(words & _title_words(title))
