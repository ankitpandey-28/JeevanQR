"""Copy the JSON files into PostgreSQL. Safe to run again: known records are skipped.

Nothing is changed in the JSON files, and reports never contain personal data:
records are named by their place in the file.
"""

import json
import re
import shutil
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.db import repository
from app.db.engine import writing
from app.db.models import EmergencyPhoto, LocationReport, QRCode
from app.services.token_service import token_fingerprint
from app.services.validation import (
    clean_phone_number,
    is_valid_helpline_number,
    is_valid_indian_phone,
)
from sqlalchemy import Connection, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

FILES = {"revoked.json": dict, "users.json": dict, "accident_logs.json": list, "photos.json": dict}
BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"}


class _DryRun(Exception):
    """Leaves the transaction, so that nothing is kept."""


class Report:
    def __init__(self) -> None:
        self.counts = {name: Counter() for name in FILES}
        self.problems: list[str] = []

    def add(self, file: str, result: str, position: int = 0, reason: str = "") -> None:
        self.counts[file][result] += 1
        if reason:
            self.problems.append(f"{file} record {position}: {result}, {reason}")

    @property
    def failed(self) -> int:
        return sum(count["failed"] for count in self.counts.values())


def read_files(folder: Path) -> dict:
    """Read everything before changing anything. A damaged file stops the import."""
    data = {}
    for name, kind in FILES.items():
        path = folder / name
        try:
            content = json.loads(path.read_text(encoding="utf-8") or "null") if path.exists() else None
        except ValueError:
            raise ValueError(f"{name} is damaged. Nothing was imported.") from None
        if content is not None and not isinstance(content, kind):
            raise ValueError(f"{name} has unexpected contents. Nothing was imported.")
        data[name] = content or kind()
    return data


def back_up(folder: Path, target: Path) -> Path:
    """Copy the JSON files and check the copies."""
    copy = target / f"json-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}"
    copy.mkdir(parents=True)
    for path in folder.glob("*.json"):
        shutil.copy2(path, copy / path.name)
        if (copy / path.name).read_bytes() != path.read_bytes():
            raise OSError(f"The copy of {path.name} is not the same. Nothing was imported.")
    return copy


def _time(value: object) -> datetime:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _name(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80 or "\0" in value:
        raise ValueError(f"{what} is missing or too long")
    return value.strip()


def _checked_user(user: object) -> dict:
    if not isinstance(user, dict):
        raise ValueError("not a user record")
    contacts, helplines = user.get("emergencyContacts"), user.get("governmentHelplines") or []
    if not isinstance(contacts, list) or not contacts or not isinstance(helplines, list) or not helplines:
        raise ValueError("contacts or helplines are missing")
    if not all(isinstance(entry, dict) for entry in [*contacts, *helplines]):
        raise ValueError("contacts or helplines are damaged")
    if not all(is_valid_indian_phone(str(c.get("phone", ""))) for c in contacts):
        raise ValueError("a contact's phone number is not a valid Indian number")
    if not all(is_valid_helpline_number(str(h.get("number", ""))) for h in helplines):
        raise ValueError("a helpline number is not valid")
    blood_group = str(user.get("bloodGroup", "")).strip().upper()
    if blood_group not in BLOOD_GROUPS:
        raise ValueError("the blood group is unknown")
    return {
        "fullName": _name(user.get("fullName"), "the name"),
        "bloodGroup": blood_group,
        "emergencyContacts": [{"name": _name(c.get("name"), "a contact's name"), "phone": clean_phone_number(str(c["phone"]))} for c in contacts],
        "governmentHelplines": [{"name": _name(h.get("name"), "a helpline's name"), "number": clean_phone_number(str(h["number"]))} for h in helplines],
    }


def _qr(connection: Connection, token: object):
    if not isinstance(token, str):
        raise ValueError("the QR code is missing")
    return connection.execute(select(QRCode.__table__).where(QRCode.lookup_hash == token_fingerprint(token))).first()


def _import_revoked(connection: Connection, item: tuple) -> tuple[str, str]:
    fingerprint, moment = item
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("not a QR fingerprint")
    if repository.block_legacy(connection, fingerprint, _time(moment)):
        return "imported", ""
    qr = connection.execute(select(QRCode.__table__).where(QRCode.lookup_hash == fingerprint).with_for_update()).one()
    if qr.status == "revoked":
        return "skipped", ""
    repository.switch_off(connection, qr, "revoked")  # Deleted in the JSON files after an earlier import
    return "imported", ""


def _import_user(connection: Connection, item: tuple) -> tuple[str, str]:
    token, raw = item
    known = _qr(connection, token)
    if known:
        return "skipped", "" if known.status == "active" else "the owner has deleted it"
    user = _checked_user(raw)
    key_hash = raw.get("manageKeyHash")
    repository.add_user(
        connection, user, lookup_hash=token_fingerprint(token), kind="legacy", action="imported",
        delete_key_hash=key_hash if isinstance(key_hash, str) and re.fullmatch(r"[0-9a-f]{64}", key_hash) else None,
        created_at=_time(raw.get("createdAt")))
    return "imported", ""


def _import_location(connection: Connection, entry: object) -> tuple[str, str]:
    if not isinstance(entry, dict):
        raise ValueError("not a location record")
    qr = _qr(connection, entry.get("token"))
    if not qr or qr.status != "active":
        return "skipped", "its QR is unknown or deleted"
    # The same record always gets the same id, so that it is never added twice
    record_id = uuid.uuid5(qr.id, f"{entry.get('id')}|{entry.get('reportedAt')}|{entry.get('latitude')}|{entry.get('longitude')}")
    added = connection.execute(pg_insert(LocationReport).values(
        id=record_id, profile_id=qr.profile_id, latitude=entry.get("latitude"), longitude=entry.get("longitude"),
        created_at=_time(entry.get("reportedAt"))).on_conflict_do_nothing().returning(LocationReport.id)).first()
    return ("imported" if added else "skipped"), ""


def _import_photo(connection: Connection, item: tuple) -> tuple[str, str]:
    view_token, info = item
    if not isinstance(info, dict) or not isinstance(info.get("filename"), str):
        raise ValueError("not a photo record")
    qr = _qr(connection, info.get("token"))
    if not qr or qr.status != "active":
        return "skipped", "its QR is unknown or deleted"
    added = connection.execute(pg_insert(EmergencyPhoto).values(
        id=uuid.uuid4(), qr_code_id=qr.id, storage="server", reference=Path(info["filename"]).name,
        view_token_hash=repository.hash_text(view_token), created_at=_time(info.get("uploadedAt")),
        viewed_at=_time(info.get("viewedAt")) if info.get("viewed") else None).on_conflict_do_nothing().returning(EmergencyPhoto.id)).first()
    return ("imported" if added else "skipped"), ""


def keep_older(token: str, details: dict, manage_key: str) -> str:
    """Store the details of an older QR, so that it counts as known. Returns added, active or revoked."""
    user = _checked_user(details)
    with writing() as connection:
        known = _qr(connection, token)
        if known:
            return known.status
        repository.add_user(connection, user, lookup_hash=token_fingerprint(token), kind="legacy", action="imported",
                            delete_key_hash=repository.hash_text(manage_key), created_at=_time(details.get("createdAt")))
    return "added"


def import_json(folder: Path, *, apply: bool) -> Report:
    """Import everything in one transaction. Without apply, it is undone at the end."""
    data, report = read_files(folder), Report()
    steps = {"revoked.json": _import_revoked, "users.json": _import_user,
             "accident_logs.json": _import_location, "photos.json": _import_photo}
    try:
        with writing() as connection:
            # A large import may take longer than a web request
            connection.execute(text("SELECT set_config('statement_timeout', '0', true), pg_advisory_xact_lock(7461201)"))
            for name, step in steps.items():
                records = data[name].items() if isinstance(data[name], dict) else data[name]
                for position, record in enumerate(records, 1):
                    try:
                        with connection.begin_nested():  # One bad record must not stop the others
                            result, reason = step(connection, record)
                    except ValueError as err:
                        result, reason = "failed", str(err)
                    except SQLAlchemyError as err:
                        if connection.invalidated:
                            raise
                        result, reason = "failed", f"the database refused it ({type(err).__name__})"
                    report.add(name, result, position, reason)
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return report
