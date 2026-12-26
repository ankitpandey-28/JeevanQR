"""First tables."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TIME = sa.DateTime(timezone=True)
NOW = sa.func.now()


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(80), nullable=False),
        sa.Column("blood_group", sa.String(3), nullable=False),
        sa.Column("created_at", TIME, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_profiles"),
        sa.CheckConstraint("btrim(full_name) <> ''", name="ck_profiles_name_not_empty"),
        sa.CheckConstraint("blood_group IN ('A+','A-','B+','B-','O+','O-','AB+','AB-')", name="ck_profiles_blood_group"),
    )
    op.create_table(
        "emergency_contacts",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("phone", sa.String(12), nullable=False),
        sa.PrimaryKeyConstraint("profile_id", "position", name="pk_emergency_contacts"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE", name="fk_emergency_contacts_profile_id"),
        sa.CheckConstraint("phone ~ '^([0-9]{3}|(91|0)?[1-9][0-9]{9})$'", name="ck_emergency_contacts_indian_phone"),
    )
    op.create_table(
        "helplines",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("number", sa.String(13), nullable=False),
        sa.PrimaryKeyConstraint("profile_id", "position", name="pk_helplines"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE", name="fk_helplines_profile_id"),
        sa.CheckConstraint("number ~ '^[0-9]{3,13}$'", name="ck_helplines_number"),
    )
    op.create_table(
        "qr_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=True),
        sa.Column("lookup_hash", sa.String(64), nullable=False),
        sa.Column("delete_key_hash", sa.String(64), nullable=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), server_default="active", nullable=False),
        sa.Column("created_at", TIME, server_default=NOW, nullable=False),
        sa.Column("revoked_at", TIME, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_qr_codes"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], name="fk_qr_codes_profile_id"),
        sa.UniqueConstraint("profile_id", name="uq_qr_codes_profile_id"),
        sa.UniqueConstraint("lookup_hash", name="uq_qr_codes_lookup_hash"),
        sa.CheckConstraint("kind IN ('opaque','legacy')", name="ck_qr_codes_kind"),
        sa.CheckConstraint("status IN ('active','revoked')", name="ck_qr_codes_status"),
        sa.CheckConstraint("(status = 'active') = (profile_id IS NOT NULL)", name="ck_qr_codes_active_has_profile"),
        sa.CheckConstraint("(status = 'revoked') = (revoked_at IS NOT NULL)", name="ck_qr_codes_revoked_has_time"),
    )
    op.create_table(
        "emergency_photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("qr_code_id", sa.Uuid(), nullable=False),
        sa.Column("storage", sa.String(10), nullable=False),
        sa.Column("reference", sa.String(255), nullable=False),
        sa.Column("view_token_hash", sa.String(64), nullable=True),
        sa.Column("viewed_at", TIME, nullable=True),
        sa.Column("created_at", TIME, server_default=NOW, nullable=False),
        sa.Column("delete_requested_at", TIME, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_emergency_photos"),
        sa.ForeignKeyConstraint(["qr_code_id"], ["qr_codes.id"], name="fk_emergency_photos_qr_code_id"),
        sa.UniqueConstraint("storage", "reference", name="uq_emergency_photos_storage_reference"),
        sa.UniqueConstraint("view_token_hash", name="uq_emergency_photos_view_token_hash"),
        sa.CheckConstraint("storage IN ('cloudinary','server')", name="ck_emergency_photos_storage"),
    )
    op.create_index("ix_emergency_photos_qr_code_id", "emergency_photos", ["qr_code_id"])
    op.create_index("ix_emergency_photos_to_delete", "emergency_photos", ["delete_requested_at"],
                    postgresql_where=sa.text("delete_requested_at IS NOT NULL"))
    op.create_table(
        "location_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("created_at", TIME, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_location_reports"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE", name="fk_location_reports_profile_id"),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_location_reports_latitude"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_location_reports_longitude"),
    )
    op.create_index("ix_location_reports_profile_id", "location_reports", ["profile_id"])
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("qr_code_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("created_at", TIME, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(["qr_code_id"], ["qr_codes.id"], name="fk_audit_logs_qr_code_id"),
        sa.CheckConstraint("action IN ('created','imported','deleted','revoked','photos_deleted')", name="ck_audit_logs_action"),
    )
    op.create_index("ix_audit_logs_qr_code_id", "audit_logs", ["qr_code_id"])
    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", TIME, nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_rate_limits"),
    )
    op.create_index("ix_rate_limits_expires_at", "rate_limits", ["expires_at"])


def downgrade() -> None:
    """Deletes every table with everything in it. Make a backup first."""
    for table in ("rate_limits", "audit_logs", "location_reports", "emergency_photos",
                  "qr_codes", "helplines", "emergency_contacts", "profiles"):
        op.drop_table(table)
