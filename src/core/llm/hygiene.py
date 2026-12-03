"""Delimits retrieved and provider text before it enters an LLM prompt.

Pure string work. Call sites pass only the untrusted span. The user's own
request stays outside this helper.
"""

from __future__ import annotations

import unicodedata
from typing import Any

from src.config import get_settings


def _settings(settings: Any | None) -> Any:
    return settings if settings is not None else get_settings()


def _strip_controls(text: str) -> str:
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cc")


def _break_token(token: str) -> str:
    """A string that no longer equals ``token``, so it cannot open or close the block."""
    if len(token) < 2:
        return token + " "
    mid = len(token) // 2
    return token[:mid] + " " + token[mid:]


def _neutralize(text: str, *tokens: str) -> str:
    out = text
    for token in tokens:
        if token:
            out = out.replace(token, _break_token(token))
    return out


def wrap_untrusted(text: str, settings: Any | None = None) -> str:
    """Instruction sentence plus exactly one data block.

    Control characters are removed. Delimiter strings inside the text are broken
    so they cannot close the block early. Text past the settings limit is cut and
    marked.
    """
    cfg = _settings(settings)
    open_tok = str(cfg.UNTRUSTED_TEXT_OPEN)
    close_tok = str(cfg.UNTRUSTED_TEXT_CLOSE)
    instruction = str(cfg.UNTRUSTED_TEXT_INSTRUCTION)
    marker = str(cfg.UNTRUSTED_TEXT_TRUNCATION_MARKER)
    limit = int(cfg.UNTRUSTED_TEXT_MAX_CHARS)

    body = _neutralize(_strip_controls(text), open_tok, close_tok, marker)
    if len(body) > limit:
        body = body[:limit] + marker
    return f"{instruction}\n{open_tok}\n{body}\n{close_tok}"
