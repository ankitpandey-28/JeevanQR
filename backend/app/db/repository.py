"""PostgreSQL queries. Every function raises StorageUnavailable on failure."""

import hashlib
import hmac
import uuid
from datetime import datetime, timezone

from app.db.engine import reading, writing
from app.db.models import (
    AuditLog,
    EmergencyContact,
    EmergencyPhoto,
    Helpline,
    LocationReport,
    Profile,
    QRCode,
)
from sqlalchemy import Connection, Row, delete, func, insert, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

MAX_PHOTOS_PER_QR = 100
PHOTO_LINK_DAYS = 7
# Permission for a protected upload lasts one hour. The second hour is for a slow upload and clocks that differ
UPLOAD_OVER_HOURS = 2

_LOOKUP = text("""
    SELECT q.status, p.full_name, p.blood_group, p.created_at,
        (SELECT json_agg(json_build_object('name', c.name, 'phone', c.phone) ORDER BY c.position)
           FROM emergency_contacts c WHERE c.profile_id = p.id) AS contacts,
        (SELECT json_agg(json_build_object('name', h.name, 'number', h.number) ORDER BY h.position)
           FROM helplines h WHERE h.profile_id = p.id) AS helplines
    FROM qr_codes q LEFT JOIN profiles p ON p.id = q.profile_id
    WHERE q.lookup_hash = :lookup_hash
""")


def hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(connection: Connection, qr_id: uuid.UUID, action: str) -> None:
    connection.execute(insert(AuditLog).values(qr_code_id=qr_id, action=action))


def _lock_qr(connection: Connection, lookup_hash: str, *, shared: bool = False) -> Row | None:
    """Find a QR and hold it, so that a deletion cannot run at the same time."""
    return connection.execute(select(QRCode.__table__).where(QRCode.lookup_hash == lookup_hash).with_for_update(read=shared)).first()


# ---- Create and look up ----

def add_user(connection: Connection, user: dict, *, lookup_hash: str, delete_key_hash: str | None,
             kind: str, action: str, created_at: datetime) -> uuid.UUID:
    """Store one person with contacts, helplines and QR code."""
    profile_id, qr_id = uuid.uuid4(), uuid.uuid4()
    connection.execute(insert(Profile).values(
        id=profile_id, full_name=user["fullName"], blood_group=user["bloodGroup"],
        notice_version=user.get("noticeVersion") or None, created_at=created_at))
    connection.execute(insert(EmergencyContact), [
        {"profile_id": profile_id, "position": i, "name": c["name"], "phone": c["phone"]}
        for i, c in enumerate(user["emergencyContacts"])])
    connection.execute(insert(Helpline), [
        {"profile_id": profile_id, "position": i, "name": h["name"], "number": h["number"]}
        for i, h in enumerate(user["governmentHelplines"])])
    connection.execute(insert(QRCode).values(
        id=qr_id, profile_id=profile_id, lookup_hash=lookup_hash, delete_key_hash=delete_key_hash,
        kind=kind, created_at=created_at))
    _audit(connection, qr_id, action)
    return qr_id


def create_user(user: dict, lookup_hash: str, delete_key_hash: str) -> None:
    with writing() as connection:
        add_user(connection, user, lookup_hash=lookup_hash, delete_key_hash=delete_key_hash,
                 kind="opaque", action="created", created_at=_now())


def find_qr(lookup_hash: str) -> tuple[str, dict | None]:
    """Return "active" with the details, or "revoked" or "unknown" without."""
    with reading() as connection:
        row = connection.execute(_LOOKUP, {"lookup_hash": lookup_hash}).first()
    if row is None:
        return "unknown", None
    if row.status != "active":
        return "revoked", None
    return "active", {
        "fullName": row.full_name,
        "bloodGroup": row.blood_group,
        "emergencyContacts": row.contacts or [],
        "governmentHelplines": row.helplines or [],
        "createdAt": row.created_at.isoformat(),
    }


# ---- Delete ----

def switch_off(connection: Connection, qr: Row, action: str) -> dict:
    """Delete everything of one QR inside the caller's transaction."""
    now = _now()
    locations = connection.scalar(select(func.count()).select_from(LocationReport).where(LocationReport.profile_id == qr.profile_id))
    photos = connection.execute(update(EmergencyPhoto).where(
        EmergencyPhoto.qr_code_id == qr.id, EmergencyPhoto.delete_requested_at.is_(None),
    ).values(delete_requested_at=now)).rowcount
    connection.execute(update(QRCode).where(QRCode.id == qr.id).values(status="revoked", revoked_at=now, profile_id=None))
    # Contacts, helplines and locations go with the profile
    connection.execute(delete(Profile).where(Profile.id == qr.profile_id))
    _audit(connection, qr.id, action)
    return {"photos": photos, "locations": locations}


def delete_by_owner(lookup_hash: str, delete_key_hash: str) -> tuple[uuid.UUID, dict] | None:
    """Delete one person's data. None if the QR or the delete code is wrong.

    A repeated request with the right code is answered as done, so a lost
    answer or a double tap never looks like a failure.
    """
    with writing() as connection:
        qr = _lock_qr(connection, lookup_hash)
        if qr is None or not qr.delete_key_hash or not hmac.compare_digest(qr.delete_key_hash, delete_key_hash):
            return None
        if qr.status == "revoked":
            return qr.id, {"photos": 0, "locations": 0}
        return qr.id, switch_off(connection, qr, "deleted")


def revoke_by_operator(lookup_hash: str, *, legacy: bool) -> str:
    """Switch off a QR without its delete code. Old ones may be unknown here."""
    with writing() as connection:
        if legacy:
            block_legacy(connection, lookup_hash, _now())
        qr = _lock_qr(connection, lookup_hash)
        if qr is None:
            return "unknown"
        if qr.status == "active":
            switch_off(connection, qr, "revoked")
        return "revoked"


def block_legacy(connection: Connection, lookup_hash: str, revoked_at: datetime) -> bool:
    """Remember that an old QR is switched off. True if it was not known before."""
    qr_id = connection.scalar(pg_insert(QRCode).values(
        id=uuid.uuid4(), lookup_hash=lookup_hash, kind="legacy", status="revoked", revoked_at=revoked_at,
    ).on_conflict_do_nothing(index_elements=["lookup_hash"]).returning(QRCode.id))
    if qr_id:
        _audit(connection, qr_id, "revoked")
    return qr_id is not None


# ---- Photos ----

def add_photo(lookup_hash: str, storage: str, reference: str, view_token_hash: str | None = None) -> bool:
    """Remember a photo so that it can be deleted. False if the QR is unknown or full."""
    with writing() as connection:
        qr = _lock_qr(connection, lookup_hash, shared=True)
        if qr is None:
            return False
        count = connection.scalar(select(func.count()).select_from(EmergencyPhoto).where(EmergencyPhoto.qr_code_id == qr.id))
        if count >= MAX_PHOTOS_PER_QR:
            return False
        connection.execute(pg_insert(EmergencyPhoto).values(
            id=uuid.uuid4(), qr_code_id=qr.id, storage=storage, reference=reference, view_token_hash=view_token_hash,
            # Uploaded while the owner was deleting: it has to go as well
            delete_requested_at=_now() if qr.status == "revoked" else None,
        ).on_conflict_do_nothing())
        return True


_VIEWABLE = f"""
    SELECT f.storage, f.reference, f.viewed_at, f.created_at, p.full_name FROM emergency_photos f
    JOIN qr_codes q ON q.id = f.qr_code_id JOIN profiles p ON p.id = q.profile_id
    WHERE f.view_token_hash = :hash AND f.delete_requested_at IS NULL
      AND (f.storage = 'server' OR f.created_at > now() - interval '{PHOTO_LINK_DAYS} days')
"""


def _photo_info(row: Row | None) -> dict | None:
    return row and {
        "storage": row.storage, "filename": row.reference, "viewed": row.viewed_at is not None, "patientName": row.full_name,
        "timestamp": row.created_at.isoformat(), "uploadedAt": row.created_at.isoformat(),
    }


def get_photo(view_token_hash: str) -> dict | None:
    with reading() as connection:
        return _photo_info(connection.execute(text(_VIEWABLE), {"hash": view_token_hash}).first())


def open_photo(view_token_hash: str) -> dict | None:
    """Use up a one-time link. Of two people opening it at once, one gets it.

    Links to protected photos are for several helpers and end after some days.
    """
    with writing() as connection:
        info = _photo_info(connection.execute(text(_VIEWABLE + " FOR UPDATE OF f"), {"hash": view_token_hash}).first())
        if info and info["storage"] == "server" and not info["viewed"]:
            connection.execute(update(EmergencyPhoto).where(EmergencyPhoto.view_token_hash == view_token_hash).values(viewed_at=_now()))
        return info


def photos_to_delete(qr_id: uuid.UUID | None = None, limit: int | None = 50) -> list[Row]:
    """Photos whose owner asked for it. `final` is False while a protected one can still be uploaded.

    The database's clock decides, before Cloudinary is asked: an answer counts only if the time was over by then.
    """
    final = or_(EmergencyPhoto.storage != "protected",
                EmergencyPhoto.created_at < func.now() - text(f"interval '{UPLOAD_OVER_HOURS} hours'"))
    query = select(EmergencyPhoto.id, EmergencyPhoto.qr_code_id, EmergencyPhoto.storage, EmergencyPhoto.reference, final.label("final")).where(
        EmergencyPhoto.delete_requested_at.is_not(None)).order_by(EmergencyPhoto.delete_requested_at).limit(limit)
    if qr_id:
        query = query.where(EmergencyPhoto.qr_code_id == qr_id)
    with reading() as connection:
        return list(connection.execute(query))


def forget_photos(photos: list[Row]) -> None:
    """Remove the records of photos that are really gone."""
    if not photos:
        return
    with writing() as connection:
        # Only what this run removed: another one may have been faster
        removed = connection.scalars(delete(EmergencyPhoto).where(
            EmergencyPhoto.id.in_([photo.id for photo in photos])).returning(EmergencyPhoto.qr_code_id))
        for qr_id in set(removed):
            _audit(connection, qr_id, "photos_deleted")


# ---- Locations, statistics and limits ----

def add_location(lookup_hash: str, latitude: float | None, longitude: float | None) -> bool:
    with writing() as connection:
        qr = _lock_qr(connection, lookup_hash, shared=True)
        if qr is None or qr.status != "active":
            return False
        connection.execute(insert(LocationReport).values(
            id=uuid.uuid4(), profile_id=qr.profile_id, latitude=latitude, longitude=longitude))
        return True


def get_stats() -> dict:
    with reading() as connection:
        row = connection.execute(text(
            "SELECT (SELECT count(*) FROM profiles) AS users, (SELECT count(*) FROM location_reports) AS logs,"
            " (SELECT count(*) FROM emergency_photos WHERE delete_requested_at IS NULL) AS photos")).one()
    return {"totalUsers": row.users, "totalAccidentLogs": row.logs, "totalPhotos": row.photos, "lastUpdated": _now().isoformat()}


def forget_locations(days: int, *, apply: bool) -> int:
    """Delete accident locations older than this. Returns how many there are."""
    old = "FROM location_reports WHERE created_at < now() - make_interval(days => :days)"
    with writing() as connection:
        if apply:
            return connection.execute(text(f"DELETE {old}"), {"days": days}).rowcount
        return connection.execute(text(f"SELECT count(*) {old}"), {"days": days}).scalar_one()


def ping() -> None:
    """Fail if the database or its tables cannot be used."""
    with reading() as connection:
        connection.execute(text("SELECT notice_version FROM profiles LIMIT 1"))


def count_write(key: str, seconds: int) -> int:
    """Count one request, together with all other server processes."""
    with writing() as connection:
        hits = connection.execute(text(
            "INSERT INTO rate_limits (key, hits, expires_at) VALUES (:key, 1, now() + make_interval(secs => :seconds))"
            " ON CONFLICT (key) DO UPDATE SET hits = rate_limits.hits + 1 RETURNING hits"), {"key": key, "seconds": seconds}).scalar_one()
        if hits == 1:  # SKIP LOCKED: cleaning up must never make anyone wait
            connection.execute(text(
                "DELETE FROM rate_limits WHERE key IN (SELECT key FROM rate_limits WHERE expires_at < now() LIMIT 500 FOR UPDATE SKIP LOCKED)"))
        return hits
