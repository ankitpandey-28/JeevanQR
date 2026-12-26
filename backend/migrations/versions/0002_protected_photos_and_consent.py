"""Photos that only this site can open, and which privacy notice was accepted."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_emergency_photos_storage", "emergency_photos", type_="check")
    op.create_check_constraint("ck_emergency_photos_storage", "emergency_photos", "storage IN ('cloudinary','protected','server')")
    op.add_column("profiles", sa.Column("notice_version", sa.String(20), nullable=True))


def downgrade() -> None:
    """Refuses while protected photos exist: the old version could not delete them."""
    op.drop_column("profiles", "notice_version")
    op.drop_constraint("ck_emergency_photos_storage", "emergency_photos", type_="check")
    op.create_check_constraint("ck_emergency_photos_storage", "emergency_photos", "storage IN ('cloudinary','server')")
