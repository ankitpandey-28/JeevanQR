"""QR Emergency Alert System - Token Encoding/Decoding Service

Self-contained tokens encode all user data into a base64url string so that
no database lookup is needed to display emergency information. This is critical
for serverless compatibility where the in-memory database is ephemeral.

Token format (compact JSON, base64url encoded, no padding):
{
  "n": fullName,
  "b": bloodGroup,
  "e": [{"n": contactName, "p": contactPhone}, ...],
  "g": [{"n": helplineName, "p": helplineNumber}, ...],
  "t": timestampMs
}

When TOKEN_SECRET is set, ".<signature>" (truncated HMAC-SHA256) is appended
and tokens without a valid signature are rejected.
"""

import base64
import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timezone

from app.config import settings

logger = logging.getLogger(__name__)

if not settings.TOKEN_SECRET:
    logger.warning("TOKEN_SECRET is not set: QR tokens are unsigned and can be forged")


def _sign(payload: str) -> str:
    """Return a 128-bit HMAC-SHA256 signature, short enough to keep QRs small."""
    digest = hmac.new(settings.TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:16]).decode().rstrip("=")


def encode_user_token(user: dict) -> str:
    """Encode user data into a self-contained base64url token.

    Args:
        user: User data dictionary with fullName, bloodGroup,
              emergencyContacts, governmentHelplines.

    Returns:
        Base64url encoded token string (no padding).
    """
    data = {
        "n": user["fullName"],
        "b": user["bloodGroup"],
        "e": [{"n": c["name"], "p": c["phone"]} for c in user["emergencyContacts"]],
        "g": [{"n": h["name"], "p": h["number"]} for h in user["governmentHelplines"]],
        "t": int(time.time() * 1000),
    }
    json_str = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    b64 = base64.urlsafe_b64encode(json_str.encode("utf-8")).decode("utf-8")
    payload = b64.rstrip("=")
    return f"{payload}.{_sign(payload)}" if settings.TOKEN_SECRET else payload


def decode_user_token(token: str) -> dict | None:
    """Decode user data from a self-contained base64url token.

    Args:
        token: Base64url encoded token string.

    Returns:
        User data dictionary or None if decoding fails.
    """
    try:
        token, _, signature = token.partition(".")
        if settings.TOKEN_SECRET:
            if signature:
                if not hmac.compare_digest(signature.encode(), _sign(token).encode()):
                    return None
            elif not settings.ALLOW_UNSIGNED_TOKENS:
                return None

        # Restore padding stripped during encoding
        padding_needed = 4 - (len(token) % 4)
        if padding_needed != 4:
            token += "=" * padding_needed

        json_str = base64.urlsafe_b64decode(token).decode("utf-8")
        data = json.loads(json_str)

        return {
            "fullName": data["n"],
            "bloodGroup": data["b"],
            "emergencyContacts": [
                {"name": c["n"], "phone": c["p"]} for c in data["e"]
            ],
            "governmentHelplines": [
                {"name": h["n"], "number": h["p"]} for h in data["g"]
            ],
            "createdAt": datetime.fromtimestamp(
                data["t"] / 1000, tz=timezone.utc
            ).isoformat(),
        }
    except Exception as err:
        logger.error("Failed to decode token: %s", err)
        return None
