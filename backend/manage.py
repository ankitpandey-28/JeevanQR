"""Commands for the person who runs the site. Run from the backend folder.

  python manage.py check                 Is PostgreSQL reachable, with the right tables?
  python manage.py import-json           Dry run: show what would be imported
  python manage.py import-json --apply   Back up the JSON files, then import them
  python manage.py revoke LINK           Switch off a QR without its delete code
  python manage.py keep LINK [--apply]   Put an older QR on the list of known ones, after checking its owner
  python manage.py delete-photos         Delete photos of deleted QR codes that failed or arrived late. Run it daily
  python manage.py check-cloudinary      Upload, protect and delete one test picture for real
  python manage.py forget-locations --days 90 [--apply]   Delete old accident locations
  python manage.py backup-key FILE       Make the key that encrypts backups. Keep a second copy of it elsewhere
  python manage.py backup --folder F --key-file K [--keep-days N] [--env-file FILE]
                                         Copy the database to an encrypted file, and check the file
  python manage.py restore FILE --key-file K
                                         Restore it into the empty database RESTORE_DATABASE_URL
"""

import argparse
import contextlib
import logging
import os
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.config import settings
from app.db import backup, json_import, repository
from app.db.engine import StorageUnavailable, get_engine
from app.services import token_service
from dotenv import dotenv_values
from sqlalchemy.exc import SQLAlchemyError


def check() -> int:
    wanted = ScriptDirectory.from_config(Config(Path(__file__).parent / "alembic.ini")).get_current_head()
    try:
        with get_engine().connect() as connection:
            found = MigrationContext.configure(connection).get_current_revision()
    except SQLAlchemyError as err:
        print(f"FAIL: PostgreSQL cannot be reached ({type(err).__name__}).")
        return 1
    if found != wanted:
        print(f"FAIL: the tables are at version {found}, but {wanted} is needed. Run: python -m alembic upgrade head")
        return 1
    print(f"PASS: PostgreSQL is reachable and the tables are at version {found}.")
    return 0


def import_json(folder: Path, backups: Path, apply: bool) -> int:
    if apply:
        print(f"Backup made: {json_import.back_up(folder, backups)}")
    report = json_import.import_json(folder, apply=apply)
    for name, counts in report.counts.items():
        print(f"{name:20} imported {counts['imported']}, skipped {counts['skipped']}, failed {counts['failed']}")
    for problem in report.problems:
        print(f"  {problem}")
    print("Done. The JSON files were not changed." if apply else "Dry run: nothing was saved. Add --apply to import.")
    return 1 if report.failed else 0


def _token(link: str) -> str:
    """The code in a link: /scan#CODE, or an older /scan/CODE or ?token=CODE. Or only the code."""
    link = link.strip()
    found = re.search(r"/scan/([^/?#]+)|[?&]token=([^&#]+)|#([^?&#/]+)", link)
    return next(part for part in found.groups() if part) if found else link


def revoke(link: str) -> int:
    from app import storage  # Not needed, and not loaded, for an import

    token = _token(link)
    opaque = storage.is_opaque(token)
    if not opaque and not token.startswith("eyJ") and len(token) != 32:
        print("FAIL: this is not a QR link.")
        return 1
    if repository.revoke_by_operator(storage.lookup_hash(token), legacy=not opaque) == "unknown":
        print("FAIL: this QR is not in the database.")
        return 1
    print("The QR is switched off and its stored details are deleted.")
    return delete_photos()


def keep(link: str, apply: bool) -> int:
    """For an owner who cannot replace an older sticker before unsigned ones are refused."""
    token = _token(link)
    user = None if token.startswith("v2.") else token_service.read_payload(token)
    if not user:
        raise ValueError("this is not an older QR link")
    print(f"Name in the QR: {user['fullName']}. Contacts: " + ", ".join(f"{c['name']} (...{c['phone'][-4:]})" for c in user["emergencyContacts"]))
    if not apply:
        print("Nothing was saved. Check that the person asking is the owner and knows these numbers, then add --apply.")
        return 0
    manage_key = secrets.token_urlsafe(12)
    result = json_import.keep_older(token, user, manage_key)
    if result != "added":
        print("FAIL: the owner has switched this QR off." if result == "revoked" else "This QR is already on the list.")
        return 1 if result == "revoked" else 0
    print(f"The QR stays valid. Give the owner this delete code, it is not shown again: {manage_key}")
    return 0


def delete_photos() -> int:
    from app import storage

    left = storage.delete_waiting_photos()
    print(f"Photos still waiting to be deleted: {left.failed}")
    if left.kept:
        print(f"Deleted, and to be checked once more after {repository.UPLOAD_OVER_HOURS} hours, in case an upload was still running: {left.kept}")
    return 1 if left.failed else 0


def check_cloudinary() -> int:
    from app.services import cloudinary_check, cloudinary_service

    if not cloudinary_service.is_configured():
        print("BLOCKED: set CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET in backend/.env first.")
        return 1
    results = cloudinary_check.run()
    for what, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}: {what}")
    return 0 if all(ok for _, ok in results) else 1


def forget_locations(days: int, apply: bool) -> int:
    if days < 1:
        raise ValueError("--days must be 1 or more")
    found = repository.forget_locations(days, apply=apply)
    print(f"Locations older than {days} days: {found}. " + ("Deleted." if apply else "Nothing was deleted. Add --apply to delete."))
    return 0


def make_backup(folder: Path, key_file: Path, keep_days: int | None, env_file: Path | None, tools: Path | None) -> int:
    if env_file and not env_file.is_file():
        raise ValueError(f"{env_file} was not found")
    values = dotenv_values(env_file) if env_file else {"DATABASE_URL_UNPOOLED": settings.DATABASE_URL_UNPOOLED, "DATABASE_URL": settings.DATABASE_URL}
    address = values.get("DATABASE_URL_UNPOOLED") or values.get("DATABASE_URL")
    if not address:
        raise ValueError("no database address was found")
    file, deleted = backup.make_backup(address, folder, key_file, keep_days, tools)
    print(f"PASS {datetime.now():%Y-%m-%d %H:%M}: {file} ({file.stat().st_size} bytes, encrypted) was made and can be read. Old backups deleted: {deleted}")
    return 0


def restore(file: Path, key_file: Path, tools: Path | None) -> int:
    address = os.environ.get("RESTORE_DATABASE_URL")
    if not address:
        raise ValueError("RESTORE_DATABASE_URL is not set")
    for table, rows in backup.restore_backup(file, address, key_file, [settings.DATABASE_URL, settings.DATABASE_URL_UNPOOLED], tools).items():
        print(f"{table:20} {rows}")
    print("PASS: restored. People who deleted their data after this backup are in it again: delete them before use.")
    return 0


def main() -> int:
    options = parse()
    log = getattr(options, "log", None)
    if not log:
        return run(options)
    with log.open("a", encoding="utf-8") as file, contextlib.redirect_stdout(file):
        print(f"{datetime.now():%Y-%m-%d %H:%M} backup started")
        return run(options)


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    importer = commands.add_parser("import-json")
    importer.add_argument("--apply", action="store_true")
    importer.add_argument("--folder", type=Path, default=settings.DATABASE_DIR)
    importer.add_argument("--backups", type=Path, default=settings.BASE_DIR / "backups")
    commands.add_parser("revoke").add_argument("link")
    commands.add_parser("check-cloudinary")
    keeper = commands.add_parser("keep")
    keeper.add_argument("link")
    keeper.add_argument("--apply", action="store_true")
    commands.add_parser("delete-photos")
    forget = commands.add_parser("forget-locations")
    forget.add_argument("--days", type=int, required=True)
    forget.add_argument("--apply", action="store_true")
    maker = commands.add_parser("backup")
    maker.add_argument("--folder", type=Path, required=True)
    maker.add_argument("--keep-days", type=int)
    maker.add_argument("--log", type=Path, help="Add the result to this file instead of showing it")
    maker.add_argument("--env-file", type=Path, help="Take the address from this file, for example ../.env.local")
    restorer = commands.add_parser("restore")
    restorer.add_argument("file", type=Path)
    commands.add_parser("backup-key").add_argument("file", type=Path)
    for command in (maker, restorer):
        command.add_argument("--key-file", type=Path, required=True)
        command.add_argument("--tools", type=Path, help="Folder that holds pg_dump and pg_restore")
    return parser.parse_args()


def run(options: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.ERROR)
    if not settings.uses_postgres:
        print("FAIL: DATABASE_URL is not set.")
        return 1
    try:
        if options.command == "check":
            return check()
        if options.command == "import-json":
            return import_json(options.folder, options.backups, options.apply)
        if options.command == "forget-locations":
            return forget_locations(options.days, options.apply)
        if options.command == "check-cloudinary":
            return check_cloudinary()
        if options.command == "backup-key":
            backup.make_key(options.file)
            print(f"{options.file} was made. Without it no backup can be read: keep a second copy elsewhere, for example in a password manager.")
            return 0
        if options.command == "keep":
            return keep(options.link, options.apply)
        if options.command == "backup":
            return make_backup(options.folder, options.key_file, options.keep_days, options.env_file, options.tools)
        if options.command == "restore":
            return restore(options.file, options.key_file, options.tools)
        return revoke(options.link) if options.command == "revoke" else delete_photos()
    except (StorageUnavailable, ValueError, OSError) as err:
        print(f"FAIL: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
