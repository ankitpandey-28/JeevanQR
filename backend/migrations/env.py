"""Runs schema changes over the direct address: Neon's pooled one is not made for them."""

import sys
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.db.engine import database_url
from app.db.models import Base


def run() -> None:
    address = settings.DATABASE_URL_UNPOOLED or settings.DATABASE_URL
    if not address:
        raise SystemExit("Set DATABASE_URL (and DATABASE_URL_UNPOOLED on Neon) first.")
    engine = create_engine(database_url(address), poolclass=pool.NullPool, hide_parameters=True, connect_args={"connect_timeout": 15})
    with engine.begin() as connection:
        # Give up instead of making emergency scans wait behind a schema change
        connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        context.configure(connection=connection, target_metadata=Base.metadata)
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported.")
run()
