"""Encrypted backups of the database, made with PostgreSQL's own pg_dump and pg_restore.

The copy is encrypted before it reaches the disk. Without the key file nobody can
read it, also not its owner: keep a second copy of the key somewhere else.
Needs the packages in requirements-backup.txt.
"""

import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from app.db.engine import StorageUnavailable, database_url, make_engine, same_place
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

_NAME = "jeevanqr-*.dump.enc"
KEEP_AT_LEAST = 7


def _cipher(key_file: Path):
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise OSError("the package cryptography is missing: pip install -r requirements-backup.txt") from None
    try:
        return Fernet(key_file.read_bytes().strip())
    except FileNotFoundError:
        raise OSError(f"the key file {key_file} was not found. Make one with: python manage.py backup-key {key_file}") from None
    except ValueError:
        raise ValueError(f"{key_file} is not a key file") from None


def make_key(key_file: Path) -> None:
    from cryptography.fernet import Fernet

    key_file.parent.mkdir(parents=True, exist_ok=True)
    with key_file.open("xb") as file:  # Never replaces a key: old backups would be lost
        file.write(Fernet.generate_key())
    key_file.chmod(0o600)


def _decrypt(file: Path, key_file: Path) -> bytes:
    from cryptography.fernet import InvalidToken

    try:
        return _cipher(key_file).decrypt(file.read_bytes())
    except InvalidToken:
        raise ValueError("the backup is damaged, or this is not its key") from None


def _run(tool: str, address: str, tools: Path | None, *options: str, contents: bytes | None = None) -> bytes:
    program = shutil.which(tool, path=str(tools) if tools else None)
    if not program:
        raise OSError(f"{tool} was not found. Install PostgreSQL's tools, or give their folder with --tools")
    url = database_url(address)
    # Through the environment: a command line can be read by other programs
    given = {
        "PGHOST": url.host, "PGPORT": url.port, "PGUSER": url.username, "PGPASSWORD": url.password, "PGDATABASE": url.database,
        "PGSSLMODE": url.query.get("sslmode"), "PGSSLROOTCERT": url.query.get("sslrootcert"), "PGCHANNELBINDING": url.query.get("channel_binding"),
    }
    environment = {**os.environ, **{name: str(value) for name, value in given.items() if value}}
    result = subprocess.run([program, "--no-password", *options], env=environment, input=contents or b"", capture_output=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        # Only the reason: the rest can hold rows of the tables
        reason = (result.stderr.decode(errors="replace").strip().splitlines() or ["no reason given"])[0]
        raise OSError(f"{tool} failed: {reason[:200]}")
    return result.stdout


def make_backup(address: str, folder: Path, key_file: Path, keep_days: int | None = None, tools: Path | None = None) -> tuple[Path, int]:
    """Make one backup and read it back completely. Returns it, and how many old ones were deleted."""
    if keep_days is not None and keep_days < 1:
        raise ValueError("--keep-days must be 1 or more")
    cipher = _cipher(key_file)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"jeevanqr-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.dump.enc"
    unfinished = file.with_suffix(".part")
    try:
        unfinished.write_bytes(cipher.encrypt(_run("pg_dump", address, tools, "--format=custom", "--no-owner", "--no-acl", "--schema=public")))
        _run("pg_restore", address, tools, f"--file={os.devnull}", contents=_decrypt(unfinished, key_file))
        unfinished.replace(file)
    finally:
        unfinished.unlink(missing_ok=True)

    deleted = 0
    if keep_days is not None:  # Only now that a new and readable one exists
        for old in sorted(folder.glob(_NAME), key=lambda path: path.stat().st_mtime, reverse=True)[KEEP_AT_LEAST:]:
            if time.time() - old.stat().st_mtime > keep_days * 86400:
                old.unlink()
                deleted += 1
    return file, deleted


def restore_backup(file: Path, address: str, key_file: Path, in_use: list[str | None], tools: Path | None = None) -> dict[str, int]:
    """Restore into an empty database, never into one the app uses. Returns the rows per table."""
    if same_place(address) in [same_place(used) for used in in_use if used]:
        raise ValueError("RESTORE_DATABASE_URL is the database the app uses. Restore into a separate, empty one")
    contents = _decrypt(file, key_file)
    engine = make_engine(address)
    try:
        with engine.connect() as connection:
            if inspect(connection).get_table_names():
                raise ValueError("the database to restore into is not empty")
        _run("pg_restore", address, tools, "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl", "--clean", "--if-exists",
             f"--dbname={same_place(address)[2]}", contents=contents)
        with engine.connect() as connection:
            tables = inspect(connection).get_table_names()
            return {name: connection.scalar(text(f'SELECT count(*) FROM "{name}"')) for name in sorted(tables)}
    except SQLAlchemyError as err:
        raise StorageUnavailable(f"The database to restore into cannot be used ({type(err).__name__})") from None
    finally:
        engine.dispose()
