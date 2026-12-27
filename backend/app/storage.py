"""Where the app keeps its data: PostgreSQL if DATABASE_URL is set, else JSON files.

With PostgreSQL a new QR holds only a random code. Older QR codes hold the
details themselves; they keep opening, unless they are switched off here.
"""

import logging
import re
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple, TypeVar

from anyio import fail_after, to_thread
from app import database
from app.config import settings
from app.db import repository
from app.db.engine import StorageUnavailable
from app.db.repository import hash_text as sha256
from app.services import cloudinary_service
from app.services.token_service import decode_user_token, is_signed, token_fingerprint
from app.services.user_lookup import find_user

logger = logging.getLogger(__name__)
Result = TypeVar("Result")

_READ_SECONDS = 6
_PHOTO_DELETE_SECONDS = 8
_CLEAN_UP_SECONDS = 600
_OPAQUE_TOKEN = re.compile(r"v2\.[A-Za-z0-9_-]{22}")


class PhotosLeft(NamedTuple):
    failed: int  # Not confirmed as deleted
    kept: int  # Not there now, but an upload may still arrive: to be deleted once more later


class Found(NamedTuple):
    status: str  # active, revoked or unknown
    user: dict | None = None
    # False for an older QR that anybody could have made: nothing here proves who did
    verified: bool = True


def is_opaque(token: str) -> bool:
    return token.startswith("v2.")


def lookup_hash(token: str) -> str:
    return sha256(token) if is_opaque(token) else token_fingerprint(token)


async def _read(func: Callable[..., Result], *args) -> Result:
    """Run a query without blocking other requests, and give up in good time."""
    try:
        with fail_after(_READ_SECONDS):
            return await to_thread.run_sync(lambda: func(*args), abandon_on_cancel=True)
    except TimeoutError:
        logger.error("[DB] PostgreSQL did not answer in %d seconds", _READ_SECONDS)
        raise StorageUnavailable("The database did not answer") from None


async def _write(func: Callable[..., Result], *args) -> Result:
    """Not cut short: the database's own limits decide, so the outcome is known."""
    return await to_thread.run_sync(lambda: func(*args))


async def create(user: dict) -> tuple[str, str]:
    """Store a new person. Returns the code for the QR and the owner's delete code."""
    token, manage_key = f"v2.{secrets.token_urlsafe(16)}", secrets.token_urlsafe(12)
    await _write(repository.create_user, user, sha256(token), sha256(manage_key))
    return token, manage_key


async def find(token: str) -> Found:
    """Find the person behind a QR code."""
    if database.is_revoked(token):  # Deleted while JSON files were in use
        return Found("revoked")
    if not settings.uses_postgres:
        user = find_user(token)
        known = is_signed(token) or database.get_user(token) is not None
        return Found("active", user, known) if user else Found("unknown")
    if is_opaque(token) and not _OPAQUE_TOKEN.fullmatch(token):
        return Found("unknown")

    old_user = None if is_opaque(token) else decode_user_token(token)
    try:
        status, user = await _read(repository.find_qr, lookup_hash(token))
    except StorageUnavailable:
        if not old_user:
            raise
        # An old QR holds the details itself. Showing them in an accident matters
        # more than checking whether it was switched off: they can be read from
        # the QR without this site anyway.
        logger.error("[DB] Showed an old QR code without checking whether it was deleted")
        return Found("active", old_user, is_signed(token))
    if status == "unknown" and old_user:
        return Found("active", old_user, is_signed(token))
    return Found(status, user)


async def delete(token: str, manage_key: str) -> dict | None:
    """Delete everything of one QR. None if the QR or the delete code is wrong."""
    deleted = await _write(repository.delete_by_owner, lookup_hash(token), sha256(manage_key))
    if deleted is None:
        return None
    qr_id, counts = deleted
    # The QR is off and the details are gone, whatever happens to the photos
    try:
        pending = (await _write(delete_waiting_photos, qr_id)).failed
    except StorageUnavailable:
        pending = max(counts["photos"], 1)
    return {**counts, "photosPending": pending}


def delete_waiting_photos(qr_id=None) -> PhotosLeft:
    """Delete photos whose owner asked for it, each by its exact name. Safe to repeat.

    With a QR somebody is waiting for the answer. Without one it is the daily clean-up of all of them.
    A protected upload allowed before the deletion can finish after it. So its name is kept, and deleted
    again, until no upload can arrive any more: before that, "not found" proves nothing.
    """
    end = time.monotonic() + (_PHOTO_DELETE_SECONDS if qr_id else _CLEAN_UP_SECONDS)
    waiting = repository.photos_to_delete(qr_id, limit=repository.MAX_PHOTOS_PER_QR if qr_id else None)
    gone = [photo for photo in waiting if time.monotonic() < end and _delete_photo_file(photo.storage, photo.reference)]
    final = [photo for photo in gone if photo.final]
    repository.forget_photos(final)
    return PhotosLeft(failed=len(waiting) - len(gone), kept=len(gone) - len(final))


def _delete_photo_file(storage: str, reference: str) -> bool:
    if storage in ("cloudinary", "protected"):
        return cloudinary_service.delete_photo(reference, protected=storage == "protected")
    try:
        (settings.UPLOADS_DIR / Path(reference).name).unlink(missing_ok=True)
        return True
    except OSError as err:
        logger.error("[DB] Could not delete a photo file: %s", type(err).__name__)
        return False


async def add_cloudinary_photo(token: str, public_id: str) -> bool:
    return await _write(repository.add_photo, lookup_hash(token), "cloudinary", public_id)


async def start_protected_photo(token: str) -> tuple[str, dict] | None:
    """Allow one protected upload. Returns the link's code and the signed form.

    The photo is recorded before it is uploaded, so none can exist unnoticed. If the QR was
    deleted a moment ago, it is recorded as one to delete.
    """
    public_id, view_token = f"jeevanqr/{secrets.token_hex(16)}", secrets.token_urlsafe(16)
    if not await _write(repository.add_photo, lookup_hash(token), "protected", public_id, sha256(view_token)):
        return None
    return view_token, cloudinary_service.sign_upload(public_id)


async def read_protected_photo(view_token: str) -> bytes | None:
    if not settings.uses_postgres:
        return None
    info = await _read(repository.get_photo, sha256(view_token))
    if not info or info["storage"] != "protected":
        return None
    contents = await to_thread.run_sync(cloudinary_service.fetch_protected, info["filename"])
    # Fetching takes a moment. If the owner deleted it in the meantime, it is not shown any more
    return contents if contents and await _read(repository.get_photo, sha256(view_token)) else None


async def add_server_photo(token: str, info: dict) -> bool:
    if settings.uses_postgres:
        return await _write(repository.add_photo, lookup_hash(token), "server", info["filename"], sha256(info["viewToken"]))
    database.log_photo_upload(token, info)
    return True


async def get_photo(view_token: str) -> dict | None:
    if settings.uses_postgres:
        return await _read(repository.get_photo, sha256(view_token))
    return database.get_photo_by_view_token(view_token)


async def open_photo(view_token: str) -> dict | None:
    """Use up a one-time link. The answer says whether it was used before."""
    if settings.uses_postgres:
        return await _write(repository.open_photo, sha256(view_token))
    info = database.get_photo_by_view_token(view_token)
    if info and not info.get("viewed"):
        info = dict(info)
        database.mark_photo_as_viewed(view_token)
    return info


async def add_location(token: str, location: dict) -> bool:
    if settings.uses_postgres:
        return await _write(repository.add_location, lookup_hash(token), location["latitude"], location["longitude"])
    database.log_accident_location(token, location)
    return True


async def get_stats() -> dict:
    return await _read(repository.get_stats) if settings.uses_postgres else database.get_stats()


async def check() -> str:
    """Return which storage is in use. Raises StorageUnavailable if it does not work."""
    if settings.uses_postgres:
        await _read(repository.ping)
        return "postgresql"
    return "none" if settings.is_serverless else "json"


async def warm_up() -> None:
    """Connect before the first scan, so that it does not have to wait for that."""
    try:
        await _read(repository.ping)
    except StorageUnavailable:
        pass  # Already in the log. The first request tries again.


async def count_write(key: str, seconds: int) -> int:
    return await _write(repository.count_write, key, seconds)
