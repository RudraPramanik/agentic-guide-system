"""Media URL policy. Pure string checks: no I/O, no HTTP.

Applied when a provider result is accepted (so a rejected URL falls through to the
next provider) and again on read (so a row stored before a rule change is not shown).
A rejection is logged with the provider and reason only, never the URL, because the
query string can carry provider keys or search terms.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from src.config import get_settings

REJECT_MALFORMED = "malformed"
REJECT_NOT_HTTPS = "not_https"
REJECT_USERINFO = "userinfo"
REJECT_HOST = "host_not_allowed"


def parse_allowed_hosts(raw: str) -> frozenset[str]:
    """Comma list to a normalized host set. Empty input means nothing is allowed."""
    return frozenset(
        part.strip().lower().strip(".") for part in raw.split(",") if part.strip()
    )


def allowed_media_hosts() -> frozenset[str]:
    return parse_allowed_hosts(get_settings().MEDIA_ALLOWED_HOSTS or "")


def scheme_userinfo_rejection(url: object) -> str | None:
    """Scheme and credential checks only. The DTOs use this; the host list is separate."""
    if not isinstance(url, str) or not url.strip():
        return REJECT_MALFORMED
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return REJECT_MALFORMED
    if parts.scheme.lower() != "https":
        return REJECT_NOT_HTTPS
    if "@" in parts.netloc:
        return REJECT_USERINFO
    if not parts.hostname:
        return REJECT_MALFORMED
    return None


def media_url_rejection(url: object, allowed_hosts: Iterable[str]) -> str | None:
    """The first rule the URL breaks, or None when it is acceptable."""
    reason = scheme_userinfo_rejection(url)
    if reason is not None:
        return reason
    host = urlsplit(str(url).strip()).hostname or ""
    for allowed in allowed_hosts:
        # Dot-bounded: "img.upload.wikimedia.org" matches, "evil-upload.wikimedia.org" and
        # "upload.wikimedia.org.attacker.example" do not.
        if host == allowed or host.endswith("." + allowed):
            return None
    return REJECT_HOST


def check_provider_url(provider: str, url: object, logger) -> bool:
    """True when the URL may be stored or shown. A rejection is logged, without the URL."""
    reason = media_url_rejection(url, allowed_media_hosts())
    if reason is None:
        return True
    logger.info("media_url_rejected", provider=provider, reason=reason)
    return False
