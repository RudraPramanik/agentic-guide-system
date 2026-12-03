"""Plain-text credits for provider attributions.

Providers can return markup in an attribution. The old Wikimedia cleaner removed only a few
exact tags, so stored values often start with leftover attributes (`href="..." title="...">Name`)
because the opening `<a` was already cut. Passes, in order:

1. complete tags (`<a ...>`, `</a>`) are removed;
2. attribute runs that end in `>` are removed (this covers the fragments left behind);
3. entities are decoded once with `html.unescape`;
4. any stray angle bracket becomes a space, and whitespace is collapsed.

Attribute values are never emitted. The result is plain text for React, never HTML.

Pass 1 must run before pass 2 and before decoding. An HTML parser was tried first and rejected:
a leftover `<a` with no closing `>` made it swallow the author's name.
"""

from __future__ import annotations

import html
import re

MAX_CREDIT_CHARS = 500

_COMPLETE_TAG = re.compile(r"<[/!]?[A-Za-z][^<>]*>")
# One or more `name="value"` (or 'value') pairs followed by `>`: what is left of an opening tag.
_ATTRIBUTE_RUN = re.compile(
    r"""(?:[A-Za-z][\w:-]*\s*=\s*(?:"[^"]*"|'[^']*')\s*)+>"""
)
_ANGLE_BRACKET = re.compile(r"[<>]")
_WHITESPACE = re.compile(r"\s+")


def plain_credit(raw: object) -> str:
    """Visible text of an attribution, trimmed to MAX_CREDIT_CHARS. Empty when nothing is left."""
    if not isinstance(raw, str) or not raw:
        return ""
    text = _COMPLETE_TAG.sub(" ", raw)
    text = _ATTRIBUTE_RUN.sub(" ", text)
    text = html.unescape(text)
    text = _ANGLE_BRACKET.sub(" ", text)
    text = _WHITESPACE.sub(" ", text).strip()
    return text[:MAX_CREDIT_CHARS].rstrip()
