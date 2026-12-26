"""Delete photos on Cloudinary. Needs the account's API secret, on the server only.

The browser uploads photos itself, so it has to tell this server which photo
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


def delete_photo(public_id: str, timeout: float = 4) -> bool:
    """Delete one photo, also from the delivery network. True only if it is gone."""
    if not is_configured():
        return False
    values = {"invalidate": "true", "public_id": public_id, "timestamp": int(time.time())}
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
