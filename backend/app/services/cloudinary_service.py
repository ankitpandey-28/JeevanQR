"""Photos on Cloudinary. Needs the account's API secret, on the server only.

Protected photos: this server signs each upload and chooses the name. Cloudinary
gives such a photo to nobody without a signature, so it is shown only through
this site, which can stop the link and delete the photo.

Public photos are used only if that fails and the helper agrees: a photo in an accident must
not depend on it. The browser then has to tell this server which photo
belongs to which QR. Anyone could claim somebody else's photo and then delete
it with their own QR. Cloudinary signs its upload answers with the API secret,
so a claim is accepted only with that signature.
"""

import hashlib
import hmac
import json
import logging
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import settings

logger = logging.getLogger(__name__)
MAX_DELIVERY_BYTES = 4 * 1024 * 1024  # Vercel refuses answers over 4.5 MB
_PUBLIC_ID = re.compile(r"[\w\-./ ]{1,255}")


def is_configured() -> bool:
    return bool(settings.CLOUDINARY_CLOUD_NAME and settings.CLOUDINARY_API_KEY and settings.CLOUDINARY_API_SECRET)


def _sign(values: dict, algorithm: str = "sha1") -> str:
    to_sign = "&".join(f"{name}={values[name]}" for name in sorted(values))
    return hashlib.new(algorithm, (to_sign + settings.CLOUDINARY_API_SECRET).encode()).hexdigest()


def is_genuine_upload(public_id: str, version: int, signature: str) -> bool:
    """True if Cloudinary itself gave out this answer for an upload to our account."""
    if not is_configured() or not _PUBLIC_ID.fullmatch(public_id):
        return False
    algorithm = "sha256" if len(signature) == 64 else "sha1"  # An account setting
    return hmac.compare_digest(signature.encode(), _sign({"public_id": public_id, "version": version}, algorithm).encode())


def sign_upload(public_id: str) -> dict:
    """Allow one upload of one JPEG under this name, for the next hour."""
    values = {
        "allowed_formats": "jpg",
        "overwrite": "false",  # The same permission cannot replace the photo later
        "public_id": public_id,
        "timestamp": int(time.time()),
        "type": "authenticated",
    }
    return {
        "url": f"https://api.cloudinary.com/v1_1/{settings.CLOUDINARY_CLOUD_NAME}/image/upload",
        "fields": {**values, "api_key": settings.CLOUDINARY_API_KEY, "signature": _sign(values)},
    }


def download_url(public_id: str) -> str:
    """An address of a protected photo that ends after a minute. Never give it to a browser.

    Not the usual signed address on res.cloudinary.com: the delivery network keeps copies of that
    for up to 30 days, and Cloudinary does not promise to remove them when the photo is deleted.
    It says that this one is answered by Cloudinary itself each time, and never copied there.
    """
    now = int(time.time())
    values = {"expires_at": now + 60, "format": "jpg", "public_id": public_id, "timestamp": now, "type": "authenticated"}
    query = urlencode({**values, "api_key": settings.CLOUDINARY_API_KEY, "signature": _sign(values)})
    return f"https://api.cloudinary.com/v1_1/{settings.CLOUDINARY_CLOUD_NAME}/image/download?{query}"


def fetch_protected(public_id: str) -> bytes | None:
    """Read a protected photo. None if it is not there."""
    if not is_configured():
        return None
    try:
        with urlopen(download_url(public_id), timeout=8) as response:
            contents = response.read(MAX_DELIVERY_BYTES + 1)
    except OSError as err:  # Includes HTTP errors
        logger.error("[Cloudinary] Photo could not be read: %s", getattr(err, "code", type(err).__name__))
        return None
    return contents if contents.startswith(b"\xff\xd8\xff") and len(contents) <= MAX_DELIVERY_BYTES else None


def delete_photo(public_id: str, *, protected: bool = False, timeout: float = 4) -> bool:
    """Delete one photo. True only if it is gone from Cloudinary's storage.

    Copies in the delivery network, of a public photo for example, go some seconds or minutes later.
    """
    if not is_configured():
        return False
    values = {"invalidate": "true", "public_id": public_id, "timestamp": int(time.time())}
    if protected:
        values["type"] = "authenticated"
    body = urlencode({**values, "api_key": settings.CLOUDINARY_API_KEY, "signature": _sign(values)}).encode()
    url = f"https://api.cloudinary.com/v1_1/{settings.CLOUDINARY_CLOUD_NAME}/image/destroy"
    try:
        with urlopen(Request(url, data=body), timeout=timeout) as response:
            result = json.load(response).get("result")
    except HTTPError as err:
        logger.error("[Cloudinary] Deletion refused: HTTP %s", err.code)
        return False
    except (OSError, ValueError, AttributeError) as err:
        logger.error("[Cloudinary] Deletion failed: %s", type(err).__name__)
        return False
    return result in ("ok", "not found")
