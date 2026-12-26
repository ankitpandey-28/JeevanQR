"""
QR Emergency Alert System - Database Module

Simple JSON file-based storage for users, accident logs, and photos.
Uses in-memory storage with optional JSON file persistence.
In serverless environments (Vercel), file I/O is skipped and data
lives only in memory for the duration of the function invocation.
"""

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.services.token_service import token_fingerprint

logger = logging.getLogger(__name__)

# ============================================
# IN-MEMORY STORAGE
# ============================================

users: dict[str, dict] = {}          # token -> user object
accident_logs: list[dict] = []       # Array of accident location logs
photos: dict[str, dict] = {}         # viewToken -> photo info
revoked: dict[str, str] = {}         # token fingerprint -> time of deletion

# ============================================
# FILE PATHS
# ============================================

USERS_FILE = settings.DATABASE_DIR / "users.json"
ACCIDENT_LOGS_FILE = settings.DATABASE_DIR / "accident_logs.json"
PHOTOS_FILE = settings.DATABASE_DIR / "photos.json"
REVOKED_FILE = settings.DATABASE_DIR / "revoked.json"


# ============================================
# INITIALIZATION
# ============================================

def ensure_database_dir() -> None:
    """Ensure database directory exists.
    Skip directory creation in serverless environments.
    """
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - using in-memory storage")
        return
    settings.DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("[DB] Database directory ready: %s", settings.DATABASE_DIR)


def _keep_unreadable(path: Path) -> None:
    """Set a damaged file aside, so that the next save cannot overwrite it."""
    try:
        path.replace(path.with_name(f"{path.name}.damaged-{int(time.time())}"))
    except OSError as err:
        logger.error("[DB] Could not set aside %s: %s", path.name, err)


def _write_json(path: Path, data: dict | list) -> bool:
    """Write a file completely or not at all.

    Returns:
        True if the data is on disk.
    """
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
        return True
    except OSError as err:
        logger.error("[DB] Failed to save %s: %s", path.name, err)
        return False


# ============================================
# LOAD FUNCTIONS
# ============================================

def load_users() -> None:
    """Load users from users.json file.
    Skip if running in serverless environment.
    """
    global users
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - using in-memory users")
        return
    try:
        if USERS_FILE.exists():
            raw = USERS_FILE.read_text(encoding="utf-8")
            parsed = json.loads(raw or "{}")
            if not isinstance(parsed, dict):
                raise ValueError("unexpected contents")
            users = parsed
            logger.info("[DB] Loaded %d users from database", len(users))
    except (ValueError, OSError) as err:
        logger.error("[DB] Failed to load users.json: %s", err)
        _keep_unreadable(USERS_FILE)
        users = {}


def load_accident_logs() -> None:
    """Load accident logs from accident_logs.json file.
    Skip if running in serverless environment.
    """
    global accident_logs
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - using in-memory accident logs")
        return
    try:
        if ACCIDENT_LOGS_FILE.exists():
            raw = ACCIDENT_LOGS_FILE.read_text(encoding="utf-8")
            parsed = json.loads(raw or "[]")
            if not isinstance(parsed, list):
                raise ValueError("unexpected contents")
            accident_logs = parsed
            logger.info("[DB] Loaded %d accident logs", len(accident_logs))
    except (ValueError, OSError) as err:
        logger.error("[DB] Failed to load accident_logs.json: %s", err)
        _keep_unreadable(ACCIDENT_LOGS_FILE)
        accident_logs = []


def load_photos() -> None:
    """Load photos from photos.json file.
    Skip if running in serverless environment.
    """
    global photos
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - using in-memory photos")
        return
    try:
        if PHOTOS_FILE.exists():
            raw = PHOTOS_FILE.read_text(encoding="utf-8")
            parsed = json.loads(raw or "{}")
            if not isinstance(parsed, dict):
                raise ValueError("unexpected contents")
            photos = parsed
            logger.info("[DB] Loaded %d photos from database", len(photos))
    except (ValueError, OSError) as err:
        logger.error("[DB] Failed to load photos.json: %s", err)
        _keep_unreadable(PHOTOS_FILE)
        photos = {}


def load_revoked() -> None:
    """Load the list of deleted QR codes."""
    global revoked
    if settings.is_serverless or not REVOKED_FILE.exists():
        return
    try:
        parsed = json.loads(REVOKED_FILE.read_text(encoding="utf-8") or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("unexpected contents")
        revoked = parsed
    except (ValueError, OSError) as err:
        # Carrying on would quietly bring deleted QR codes back
        raise RuntimeError("revoked.json cannot be read. Restore it from a backup.") from err


# ============================================
# SAVE FUNCTIONS
# ============================================

def save_users() -> bool:
    """Save users to users.json file.
    Skip in serverless environments.

    Returns:
        True if the users are on disk.
    """
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - users stored in memory only")
        return False
    return _write_json(USERS_FILE, users)


def save_accident_logs() -> None:
    """Save accident logs to accident_logs.json file.
    Skip in serverless environments.
    """
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - accident logs stored in memory only")
        return
    _write_json(ACCIDENT_LOGS_FILE, accident_logs)


def save_photos() -> None:
    """Save photos to photos.json file.
    Skip in serverless environments.
    """
    if settings.is_serverless:
        logger.info("[DB] Running in serverless environment - photos stored in memory only")
        return
    _write_json(PHOTOS_FILE, photos)


# ============================================
# USER OPERATIONS
# ============================================

def save_user(token: str, user: dict) -> bool:
    """Save a new user.

    Args:
        token: Unique token identifying the user.
        user: User data dictionary.

    Returns:
        True if the user is on disk, False if only in memory.
    """
    users[token] = user
    return save_users()


def get_user(token: str) -> dict | None:
    """Get user by token.

    Args:
        token: User token.

    Returns:
        User data dict or None if not found.
    """
    return users.get(token)


def get_all_users() -> dict:
    """Get all users (for admin).

    Returns:
        Dict of all users keyed by token.
    """
    return users


def delete_user(token: str) -> bool:
    """Delete user by token.

    Args:
        token: User token.

    Returns:
        True if user was deleted, False if not found.
    """
    if token in users:
        del users[token]
        save_users()
        return True
    return False


# ============================================
# ACCIDENT LOG OPERATIONS
# ============================================

def log_accident_location(token: str, location_data: dict) -> None:
    """Log an accident location.

    Args:
        token: User token.
        location_data: Location information dict with userName, latitude, longitude, mapsUrl, reportedAt.
    """
    log_entry = {
        "id": int(time.time() * 1000),
        "token": token,
        **location_data,
    }
    accident_logs.append(log_entry)
    save_accident_logs()
    logger.info("[DB] Accident location logged")


def get_recent_accident_logs(limit: int = 10) -> list:
    """Get recent accident logs.

    Args:
        limit: Maximum number of logs to return.

    Returns:
        List of recent accident logs (most recent first).
    """
    return list(reversed(accident_logs[-limit:]))


# ============================================
# PHOTO OPERATIONS
# ============================================

def log_photo_upload(token: str, photo_info: dict) -> None:
    """Log photo upload.

    Args:
        token: User token.
        photo_info: Photo information dict with filename, originalName, size,
                    patientName, timestamp, uploadedAt, viewToken.
    """
    view_token = photo_info.get("viewToken")
    if not view_token:
        return
    photos[view_token] = {
        **photo_info,
        "token": token,
        "viewed": False,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    save_photos()
    logger.info("[DB] Photo uploaded")


def get_photo_by_view_token(view_token: str) -> dict | None:
    """Get photo by view token.

    Args:
        view_token: Photo view token.

    Returns:
        Photo info dict or None if not found.
    """
    return photos.get(view_token)


def mark_photo_as_viewed(view_token: str) -> None:
    """Mark photo as viewed (one-time access).

    Args:
        view_token: Photo view token.
    """
    if view_token in photos:
        photos[view_token]["viewed"] = True
        photos[view_token]["viewedAt"] = datetime.now(timezone.utc).isoformat()
        save_photos()
        logger.info("[DB] Photo marked as viewed")


# ============================================
# DELETION
# ============================================

def is_revoked(token: str) -> bool:
    """True if the owner deleted this QR code."""
    return bool(revoked) and token_fingerprint(token) in revoked


def delete_all_data(token: str) -> dict | None:
    """Delete everything stored for a QR code and stop the QR from working.

    The QR itself holds the owner's details, so deleting the record is not
    enough: the code is also put on the list of deleted ones.

    Returns:
        Counts of what was deleted, or None if any part of it failed.
    """
    fingerprint = token_fingerprint(token)
    revoked[fingerprint] = datetime.now(timezone.utc).isoformat()
    if not _write_json(REVOKED_FILE, revoked):
        del revoked[fingerprint]
        return None

    def is_same(other: str) -> bool:
        return token_fingerprint(other) == fingerprint

    complete = True
    photo_keys = [key for key, info in photos.items() if is_same(info.get("token", ""))]
    deleted_photos = 0
    for key in photo_keys:
        try:
            (settings.UPLOADS_DIR / Path(photos[key]["filename"]).name).unlink(missing_ok=True)
        except OSError as err:
            logger.error("[DB] Could not delete a photo file: %s", err)
            complete = False
            continue
        del photos[key]
        deleted_photos += 1

    log_count = len(accident_logs)
    accident_logs[:] = [entry for entry in accident_logs if not is_same(entry.get("token", ""))]
    log_count -= len(accident_logs)

    complete = _write_json(PHOTOS_FILE, photos) and complete
    complete = _write_json(ACCIDENT_LOGS_FILE, accident_logs) and complete
    if not complete:
        return None  # The user record stays, so the owner can try again

    removed = {key: users.pop(key) for key in [key for key in users if is_same(key)]}
    if not _write_json(USERS_FILE, users):
        users.update(removed)
        return None
    logger.info("[DB] Deleted all data of one QR code")
    return {"photos": deleted_photos, "locations": log_count}


# ============================================
# STATISTICS
# ============================================

def get_stats() -> dict:
    """Get database statistics.

    Returns:
        Stats dictionary.
    """
    return {
        "totalUsers": len(users),
        "totalAccidentLogs": len(accident_logs),
        "totalPhotos": len(photos),
        "lastUpdated": datetime.now(timezone.utc).isoformat(),
    }


# ============================================
# INITIALIZE ON MODULE LOAD
# ============================================

if not settings.uses_postgres:
    ensure_database_dir()
    load_users()
    load_accident_logs()
    load_photos()
# Always: a QR that was deleted before PostgreSQL was turned on must stay off
load_revoked()
