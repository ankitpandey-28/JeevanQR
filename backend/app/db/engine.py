"""PostgreSQL connection, made for serverless hosts and Neon.

Neon's pooled address runs PgBouncer in transaction mode, so nothing here may
depend on session state: limits are set with SET LOCAL inside a transaction.
"""

import hashlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from app.config import settings
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {None, "", "localhost", "127.0.0.1", "::1"}
_SAFE_SSL_MODES = {"require", "verify-ca", "verify-full"}


class StorageUnavailable(Exception):
    """The database cannot be used right now. Never contains personal data."""


def database_url(raw: str) -> URL:
    """Accept the address as Neon and other hosts give it, and insist on SSL."""
    try:
        url = make_url(raw.strip())
    except (ArgumentError, ValueError):
        # The address holds a password, so it must not reach the log
        raise StorageUnavailable("DATABASE_URL is not a valid address") from None
    if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
        raise StorageUnavailable("DATABASE_URL must start with postgresql://")
    url = url.set(drivername="postgresql+psycopg")
    if url.host not in _LOCAL_HOSTS and url.query.get("sslmode") not in _SAFE_SSL_MODES:
        url = url.update_query_dict({"sslmode": "require"})
    return url


def same_place(raw: str) -> tuple[str, int, str | None]:
    """Where a database is. Neon's pooled and direct addresses are the same one."""
    url = database_url(raw)
    host = "localhost" if url.host in _LOCAL_HOSTS else url.host.replace("-pooler.", ".", 1).lower()
    return host, url.port or 5432, url.database


def database_mark() -> str:
    """Tells databases apart without showing their address."""
    return hashlib.sha256(repr(same_place(settings.DATABASE_URL or "")).encode()).hexdigest()[:12]


def make_engine(raw: str) -> Engine:
    return create_engine(
        database_url(raw),
        pool_size=5,
        max_overflow=5,
        pool_timeout=4,
        pool_pre_ping=True,  # Neon closes connections when it goes to sleep
        pool_recycle=240,
        # Each message to a distant database takes long, so a new connection sends few:
        # no BEGIN around single reads, and no search for a data type we do not use.
        isolation_level="AUTOCOMMIT",
        use_native_hstore=False,
        hide_parameters=True,  # Keeps names and numbers out of error messages
        connect_args={
            "connect_timeout": 5,
            "tcp_user_timeout": 8000,
            "prepare_threshold": None,
            "application_name": "jeevanqr",
        },
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """One small pool per process, opened at the first use."""
    return make_engine(settings.DATABASE_URL or "")


@contextmanager
def _reported() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as err:
        code = getattr(getattr(err, "orig", None), "sqlstate", None)
        logger.error("[DB] PostgreSQL error: %s (%s)", type(err).__name__, code or "no code")
        raise StorageUnavailable("The database is not available") from None


@contextmanager
def reading() -> Iterator[Connection]:
    """One query without a transaction, to keep scans fast."""
    with _reported(), get_engine().connect() as connection:
        yield connection


@contextmanager
def writing() -> Iterator[Connection]:
    """A transaction: everything inside is saved, or nothing is."""
    with _reported(), get_engine().connect() as connection, connection.execution_options(isolation_level="READ COMMITTED").begin():
        connection.execute(text("SELECT set_config('statement_timeout', '5s', true), set_config('lock_timeout', '4s', true)"))
        yield connection
