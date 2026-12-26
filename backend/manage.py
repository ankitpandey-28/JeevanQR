"""Commands for the person who runs the site. Run from the backend folder.

  python manage.py check                 Is PostgreSQL reachable, with the right tables?
  python manage.py import-json           Dry run: show what would be imported
  python manage.py import-json --apply   Back up the JSON files, then import them
  python manage.py revoke LINK           Switch off a QR without its delete code
  python manage.py delete-photos         Try again to delete photos that are still waiting
  python manage.py forget-locations --days 90 [--apply]   Delete old accident locations
"""

import argparse
import logging
import sys
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.config import settings
from app.db import json_import, repository
from app.db.engine import StorageUnavailable, get_engine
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


def revoke(link: str) -> int:
    from app import storage  # Not needed, and not loaded, for an import

    token = link.strip().split("/scan/")[-1].split("token=")[-1].split("?")[0].split("#")[0]
    opaque = storage.is_opaque(token)
    if not opaque and not token.startswith("eyJ") and len(token) != 32:
        print("FAIL: this is not a QR link.")
        return 1
    if repository.revoke_by_operator(storage.lookup_hash(token), legacy=not opaque) == "unknown":
        print("FAIL: this QR is not in the database.")
        return 1
    print("The QR is switched off and its stored details are deleted.")
    return delete_photos()


def delete_photos() -> int:
    from app import storage

    left = storage.delete_waiting_photos()
    print(f"Photos still waiting to be deleted: {left}")
    return 1 if left else 0


def forget_locations(days: int, apply: bool) -> int:
    if days < 1:
        raise ValueError("--days must be 1 or more")
    found = repository.forget_locations(days, apply=apply)
    print(f"Locations older than {days} days: {found}. " + ("Deleted." if apply else "Nothing was deleted. Add --apply to delete."))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    importer = commands.add_parser("import-json")
    importer.add_argument("--apply", action="store_true")
    importer.add_argument("--folder", type=Path, default=settings.DATABASE_DIR)
    importer.add_argument("--backups", type=Path, default=settings.BASE_DIR / "backups")
    commands.add_parser("revoke").add_argument("link")
    commands.add_parser("delete-photos")
    forget = commands.add_parser("forget-locations")
    forget.add_argument("--days", type=int, required=True)
    forget.add_argument("--apply", action="store_true")
    options = parser.parse_args()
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
        return revoke(options.link) if options.command == "revoke" else delete_photos()
    except (StorageUnavailable, ValueError, OSError) as err:
        print(f"FAIL: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
