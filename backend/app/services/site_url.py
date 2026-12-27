"""Public site address used in QR codes.

A printed QR code cannot be changed, so it must hold the permanent address of
the site. Vercel also gives every deployment its own temporary address
(VERCEL_URL), which may ask for a Vercel login and never receives updates.
That address must not end up in a QR code, except on a preview: its codes are
only for tests, and must open the preview itself and not the live site.
"""

import re
from urllib.parse import urlsplit

from app.config import settings

# Vercel names temporary addresses <project>-<9 characters>-<account>.vercel.app
# and <project>-git-<branch>-<account>.vercel.app
_TEMPORARY_HOST = re.compile(r".+-(?:[a-z0-9]{9}|git-.+)-.+\.vercel\.app")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


class SiteUrlError(Exception):
    """SITE_URL is missing or cannot be used in a QR code."""


def _is_temporary(host: str) -> bool:
    if host == (settings.VERCEL_PROJECT_PRODUCTION_URL or "").lower():
        return False
    return host == (settings.VERCEL_URL or "").lower() or bool(_TEMPORARY_HOST.fullmatch(host))


def get_site_url(request_url: str) -> str:
    """Return the site address without a trailing slash.

    Args:
        request_url: Address of the current request. Used only in local
            development, when SITE_URL is not set.

    Raises:
        SiteUrlError: If SITE_URL is unusable, or missing on a public site
            that has no permanent Vercel address either.
    """
    value = (settings.SITE_URL or "").strip()
    if not value and settings.VERCEL is not None and settings.is_public_site:
        if settings.is_preview:
            value = (settings.VERCEL_BRANCH_URL or settings.VERCEL_URL or "").strip()
        else:
            value = (settings.VERCEL_PROJECT_PRODUCTION_URL or "").strip()
    if not value:
        if settings.is_public_site:
            raise SiteUrlError("SITE_URL is not set. Set it to the permanent address of this site.")
        value = request_url

    if "://" not in value:
        value = f"https://{value}"
    try:
        parts = urlsplit(value)
        host, _ = (parts.hostname or "").lower(), parts.port
    except ValueError:
        raise SiteUrlError("SITE_URL is not a valid address.") from None

    if parts.scheme not in ("http", "https") or not host or "@" in parts.netloc or re.search(r"\s", value):
        raise SiteUrlError("SITE_URL is not a valid address.")
    if parts.path.strip("/") or parts.query or parts.fragment:
        raise SiteUrlError("SITE_URL must be only the site address, such as https://example.com")
    if settings.is_public_site:
        if parts.scheme != "https" or host in _LOCAL_HOSTS:
            raise SiteUrlError("SITE_URL must be a public https:// address.")
        if _is_temporary(host) and not settings.is_preview:
            raise SiteUrlError("SITE_URL is a temporary Vercel deployment address. Use the permanent address.")

    return f"{parts.scheme}://{parts.netloc}"


def scan_path(token: str) -> str:
    """The code stands behind #: browsers do not send that part, so no access log shows it."""
    return f"/scan#{token}"


def build_scan_url(token: str, request_url: str) -> str:
    """Return the address to put in a QR code."""
    return get_site_url(request_url) + scan_path(token)
