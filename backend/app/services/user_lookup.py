"""Find the person behind a QR code."""

from app.database import get_user, is_revoked
from app.services.token_service import decode_user_token


def find_user(token: str) -> dict | None:
    """Return the user, or None if the QR code is unknown, forged or deleted."""
    if is_revoked(token):
        return None
    # The token itself holds the details; the database is only for older ones
    return decode_user_token(token) or get_user(token)
