"""PostgreSQL tables. Changes need a new file in backend/migrations/versions.

Only what the app uses is stored: it has no accounts, and never asks for the
owner's own phone number, medical history or how a contact is related.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

PHONE_CHECK = r"phone ~ '^([0-9]{3}|(91|0)?[1-9][0-9]{9})$'"
BLOOD_CHECK = "blood_group IN ('A+','A-','B+','B-','O+','O-','AB+','AB-')"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
    })
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Profile(Base):
    """What a rescuer sees. Deleted for good when the owner deletes the QR."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("btrim(full_name) <> ''", name="name_not_empty"),
        CheckConstraint(BLOOD_CHECK, name="blood_group"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(80))
    blood_group: Mapped[str] = mapped_column(String(3))
    notice_version: Mapped[str | None] = mapped_column(String(20))  # The privacy notice that was accepted
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"
    __table_args__ = (CheckConstraint(PHONE_CHECK, name="indian_phone"),)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(12))


class Helpline(Base):
    __tablename__ = "helplines"
    __table_args__ = (CheckConstraint("number ~ '^[0-9]{3,13}$'", name="number"),)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(80))
    number: Mapped[str] = mapped_column(String(13))


class QRCode(Base):
    """One printed QR. The row stays after deletion, so that the QR stays off.

    It then holds no personal data. The database never holds the QR's own
    code, only its hash, so a leaked database does not give working QR links.
    """

    __tablename__ = "qr_codes"
    __table_args__ = (
        CheckConstraint("kind IN ('opaque','legacy')", name="kind"),
        CheckConstraint("status IN ('active','revoked')", name="status"),
        # Also stops a profile from being deleted without switching off its QR
        CheckConstraint("(status = 'active') = (profile_id IS NOT NULL)", name="active_has_profile"),
        CheckConstraint("(status = 'revoked') = (revoked_at IS NOT NULL)", name="revoked_has_time"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("profiles.id"), unique=True)
    lookup_hash: Mapped[str] = mapped_column(String(64), unique=True)
    delete_key_hash: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), server_default="active")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]


class EmergencyPhoto(Base):
    """What is needed to delete a photo. Kept until the deletion is confirmed."""

    __tablename__ = "emergency_photos"
    __table_args__ = (
        CheckConstraint("storage IN ('cloudinary','protected','server')", name="storage"),
        UniqueConstraint("storage", "reference"),
        Index("ix_emergency_photos_to_delete", "delete_requested_at", postgresql_where=text("delete_requested_at IS NOT NULL")),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    qr_code_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("qr_codes.id"), index=True)
    storage: Mapped[str] = mapped_column(String(10))
    reference: Mapped[str] = mapped_column(String(255))  # Cloudinary public id, or file name
    view_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    viewed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    delete_requested_at: Mapped[datetime | None]


class LocationReport(Base):
    __tablename__ = "location_reports"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLog(Base):
    """What happened to a QR, without names, numbers or addresses."""

    __tablename__ = "audit_logs"
    __table_args__ = (CheckConstraint("action IN ('created','imported','deleted','revoked','photos_deleted')", name="action"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    qr_code_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("qr_codes.id"), index=True)
    action: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RateLimit(Base):
    """Writes per address and minute, counted together for all server processes."""

    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(index=True)
