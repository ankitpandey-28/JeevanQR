"""PostgreSQL tests. They need an empty database that is only for tests:

    TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/jeevanqr_test python -m pytest -q test_postgres.py

Without TEST_DATABASE_URL they are skipped. All tables in that database are
deleted, so its name has to end in _test.
"""

import base64
import hashlib
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from urllib.error import URLError
from urllib.parse import parse_qsl

import anyio
import manage
import pytest
from alembic import command
from alembic.config import Config
from app import database, storage
from app.config import settings
from app.db import engine as db_engine
from app.db import backup, json_import, repository
from app.db.engine import StorageUnavailable, database_url, make_engine
from app.main import app
from app.middleware import security
from app.services import cloudinary_service
from app.services.token_service import encode_user_token, token_fingerprint
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.exc import IntegrityError

ADDRESS = os.environ.get("TEST_DATABASE_URL", "")
if not ADDRESS:
    pytest.skip("TEST_DATABASE_URL is not set", allow_module_level=True)
if not (make_url(ADDRESS).database or "").endswith("_test"):
    pytest.exit("TEST_DATABASE_URL must name a database that ends in _test", returncode=1)

HERE = Path(__file__).parent
TABLES = "profiles, emergency_contacts, helplines, qr_codes, emergency_photos, location_reports, audit_logs, rate_limits"
UNREACHABLE = "postgresql://nobody@127.0.0.1:1/none_test"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
PERSON = {
    "fullName": "Ravi Kumar",
    "bloodGroup": "B+",
    "emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}, {"name": "अमित", "phone": "+91 9123456789"}],
    "governmentHelplines": [{"name": "Police", "number": "100"}],
}
client = TestClient(app, raise_server_exceptions=False)


def alembic(action, revision):
    getattr(command, action)(Config(HERE / "alembic.ini"), revision)


def use(monkeypatch, address):
    monkeypatch.setattr(settings, "DATABASE_URL", address)
    db_engine.get_engine.cache_clear()


@pytest.fixture(scope="module", autouse=True)
def tables():
    settings.DATABASE_URL = ADDRESS
    try:
        alembic("downgrade", "base")
        alembic("upgrade", "head")
        yield
        sql(f"TRUNCATE {TABLES}")  # The next run starts with the first tables, which cannot hold protected photos
    finally:  # Also if the database is not there: other tests must not use it
        db_engine.get_engine().dispose()
        db_engine.get_engine.cache_clear()
        settings.DATABASE_URL = None


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    use(monkeypatch, ADDRESS)
    monkeypatch.setattr(settings, "TOKEN_SECRET", None)
    monkeypatch.setattr(database, "revoked", {})
    sql(f"TRUNCATE {TABLES}")
    yield
    db_engine.get_engine().dispose()
    db_engine.get_engine.cache_clear()


@pytest.fixture
def cloudinary(monkeypatch):
    """A stand-in for Cloudinary's deletion. Records what was asked for."""
    for name in ("CLOUD_NAME", "API_KEY", "API_SECRET"):
        monkeypatch.setattr(settings, f"CLOUDINARY_{name}", f"test-{name}")
    state = type("State", (), {"asked": [], "protected": [], "works": True})()
    monkeypatch.setattr(cloudinary_service, "delete_photo", lambda public_id, protected=False: state.asked.append(public_id) or state.protected.append(protected) or state.works)
    return state


def sql(query, **values):
    with db_engine.get_engine().begin() as connection:
        result = connection.execute(text(query), values)
        return list(result) if result.returns_rows else None


def count(table):
    return sql(f"SELECT count(*) FROM {table}")[0][0]


def register(**changes):
    return client.post("/api/register", json={**PERSON, **changes}).json()


def scan(token):
    return client.get(f"/api/users/{token}/public")


def remove(user, key=None):
    return client.delete(f"/api/users/{user['token']}", headers={"X-Manage-Key": key or user["manageKey"]})


def slowly(monkeypatch, name):
    """Leave time between reading and writing, so that requests really overlap."""
    original = getattr(repository, name)
    monkeypatch.setattr(repository, name, lambda *args: time.sleep(0.15) or original(*args))


def old_qr(**changes):
    """A QR as printed before PostgreSQL: it holds the details itself."""
    return encode_user_token({**PERSON, "emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}], **changes})


def photo_record(public_id="jeevanqr/abc", version=1798317525):
    signature = hashlib.sha1(f"public_id={public_id}&version={version}test-API_SECRET".encode()).hexdigest()
    return {"publicId": public_id, "version": version, "signature": signature}


class TestCreateAndScan:
    def test_details_are_stored_and_shown(self):
        user = register()
        assert set(user) == {"token", "publicUrl", "qrImageUrl", "manageKey"}
        details = scan(user["token"]).json()
        assert details["fullName"] == "Ravi Kumar" and details["bloodGroup"] == "B+"
        assert [c["name"] for c in details["emergencyContacts"]] == ["Sunita", "अमित"]
        assert base64.b64decode(details["emergencyContacts"][1]["phoneEncoded"]) == b"919123456789"
        assert details["governmentHelplines"] == PERSON["governmentHelplines"]
        assert (count("profiles"), count("emergency_contacts"), count("helplines"), count("qr_codes")) == (1, 2, 1, 1)
        assert client.get("/api/stats").json()["totalUsers"] == 1

    def test_qr_holds_no_personal_data(self):
        token = register()["token"]
        assert storage._OPAQUE_TOKEN.fullmatch(token)
        assert token != register()["token"]
        assert client.get(f"/api/qr/{token}").content.startswith(b"\x89PNG")

    def test_database_holds_neither_the_qr_code_nor_the_delete_code(self):
        user = register()
        everything = str([sql(f"SELECT * FROM {table}") for table in TABLES.split(", ")])
        assert user["token"] not in everything and user["manageKey"] not in everything

    def test_twenty_contacts_fit(self):
        contacts = [{"name": "अ" * 80, "phone": f"98765432{i:02}"} for i in range(20)]
        user = register(emergencyContacts=contacts)
        assert len(scan(user["token"]).json()["emergencyContacts"]) == 20

    @pytest.mark.parametrize("token", ["v2.short", "v2." + "A" * 22, "v2." + "A" * 23, "v2.", "nonsense", "v2.%00"])
    def test_unknown_codes(self, token):
        assert scan(token).status_code == 404
        assert client.get(f"/api/qr/{token}").status_code == 404
        assert client.post(f"/api/users/{token}/location", json={}).status_code == 404

    def test_the_same_registration_twice_makes_two_independent_qrs(self):
        first, second = register(), register()
        remove(first)
        assert (scan(first["token"]).status_code, scan(second["token"]).status_code) == (410, 200)

    def test_invalid_details_are_not_stored(self):
        for changes in ({"bloodGroup": "Z"}, {"emergencyContacts": [{"name": "A", "phone": "+14155550123"}]}):
            assert client.post("/api/register", json={**PERSON, **changes}).status_code == 400
        assert count("profiles") == 0


class TestDeletion:
    def test_everything_of_one_person_is_gone(self):
        mine, other = register(), register(fullName="Other")
        for user in (mine, other):
            assert client.post(f"/api/users/{user['token']}/location", json={"latitude": 28.6, "longitude": 77.2}).json() == {"ok": True}
        assert remove(mine).json() == {"deleted": True, "photos": 0, "locations": 1, "photosPending": 0}
        gone = scan(mine["token"])
        assert gone.status_code == 410 and "Ravi" not in gone.text
        assert client.get(f"/api/qr/{mine['token']}").status_code == 404
        assert client.post(f"/api/users/{mine['token']}/location", json={}).status_code == 404
        assert scan(other["token"]).json()["fullName"] == "Other"
        assert [count(t) for t in ("profiles", "emergency_contacts", "helplines", "location_reports")] == [1, 2, 1, 1]
        assert [row[0] for row in sql("SELECT action FROM audit_logs ORDER BY id")] == ["created", "created", "deleted"]

    def test_wrong_code_or_unknown_qr(self):
        mine, other = register(), register()
        for key in ("", "wrong", other["manageKey"]):
            assert client.delete(f"/api/users/{mine['token']}", headers={"X-Manage-Key": key}).status_code == 403
        assert remove({"token": "v2." + "A" * 22}, "x").status_code == 403
        assert scan(mine["token"]).status_code == 200

    def test_a_repeated_request_is_answered_as_done(self):
        user = register()
        assert remove(user).status_code == 200
        assert remove(user).json()["deleted"] is True
        assert remove(user, "wrong").status_code == 403
        assert sql("SELECT count(*) FROM audit_logs WHERE action = 'deleted'")[0][0] == 1

    def test_many_deletions_at_the_same_moment(self, monkeypatch):
        slowly(monkeypatch, "switch_off")
        user = register()
        client.post(f"/api/users/{user['token']}/location", json={"latitude": 1, "longitude": 1})
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: remove(user), range(8)))
        assert [a.status_code for a in answers] == [200] * 8
        assert sum(a.json()["locations"] for a in answers) == 1  # deleted exactly once
        assert sql("SELECT count(*) FROM audit_logs WHERE action = 'deleted'")[0][0] == 1

    def test_locations_sent_during_a_deletion_do_not_stay(self):
        user = register()
        path = f"/api/users/{user['token']}/location"
        with ThreadPoolExecutor(8) as pool:
            jobs = [pool.submit(client.post, path, json={"latitude": 1, "longitude": 1}) for _ in range(12)]
            deletion = pool.submit(remove, user)
            jobs += [pool.submit(client.post, path, json={"latitude": 1, "longitude": 1}) for _ in range(12)]
        assert deletion.result().status_code == 200
        assert {job.result().status_code for job in jobs} <= {200, 404}
        assert count("location_reports") == 0

    def test_a_failure_in_the_middle_undoes_everything(self, monkeypatch):
        user = register()
        monkeypatch.setattr(repository, "_audit", lambda connection, *_: connection.execute(text("SELECT 1/0")))
        assert remove(user).status_code == 503
        assert scan(user["token"]).status_code == 200
        assert count("emergency_contacts") == 2
        monkeypatch.undo()

    def test_a_failed_registration_leaves_nothing_behind(self, monkeypatch):
        monkeypatch.setattr(repository, "_audit", lambda connection, *_: connection.execute(text("SELECT 1/0")))
        assert client.post("/api/register", json=PERSON).status_code == 503
        assert count("profiles") == count("emergency_contacts") == count("qr_codes") == 0

    def test_a_profile_cannot_be_deleted_while_its_qr_is_on(self):
        register()
        with pytest.raises(IntegrityError):
            sql("DELETE FROM profiles")

    def test_works_on_vercel(self, monkeypatch):
        monkeypatch.setattr(settings, "VERCEL", "1")
        user = register()
        assert user["manageKey"]
        assert remove(user).status_code == 200
        assert scan(user["token"]).status_code == 410


class TestPhotos:
    def test_photo_is_deleted_with_the_qr(self, cloudinary):
        user = register()
        path = f"/api/users/{user['token']}/photos"
        assert client.post(path, json=photo_record()).json() == {"recorded": True}
        assert client.post(path, json=photo_record()).json() == {"recorded": True}  # sent twice, stored once
        assert remove(user).json() == {"deleted": True, "photos": 1, "locations": 0, "photosPending": 0}
        assert cloudinary.asked == ["jeevanqr/abc"]
        assert count("emergency_photos") == 0

    def test_a_photo_that_stays_is_reported_and_tried_again(self, cloudinary):
        user = register()
        client.post(f"/api/users/{user['token']}/photos", json=photo_record())
        cloudinary.works = False
        assert remove(user).json()["photosPending"] == 1
        assert scan(user["token"]).status_code == 410  # the QR is off in any case
        assert remove(user).json()["photosPending"] == 1
        cloudinary.works = True
        assert remove(user).json()["photosPending"] == 0
        assert count("emergency_photos") == 0

    def test_nobody_can_claim_a_photo_without_cloudinarys_signature(self, cloudinary):
        user = register()
        for change in ({"signature": "0" * 40}, {"publicId": "someone/else"}, {"version": 1}):
            assert client.post(f"/api/users/{user['token']}/photos", json={**photo_record(), **change}).status_code == 400
        assert count("emergency_photos") == 0

    def test_a_photo_belongs_to_the_first_qr_only(self, cloudinary):
        owner, thief = register(), register()
        for user in (owner, thief):
            client.post(f"/api/users/{user['token']}/photos", json=photo_record())
        assert remove(thief).json()["photos"] == 0
        assert cloudinary.asked == []

    def test_a_photo_sent_after_the_deletion_is_deleted_too(self, cloudinary):
        user = register()
        remove(user)
        client.post(f"/api/users/{user['token']}/photos", json=photo_record())
        assert remove(user).json()["photosPending"] == 0
        assert cloudinary.asked == ["jeevanqr/abc"]

    def test_without_the_api_secret_nothing_is_claimed(self):
        user = register()
        assert client.post(f"/api/users/{user['token']}/photos", json=photo_record()).json() == {"recorded": False}

    def test_photo_on_this_server_opens_once_and_is_deleted(self, monkeypatch):
        slowly(monkeypatch, "_photo_info")
        user = register()
        for _ in range(2):
            sent = client.post("/api/upload-photo", files={"photo": ("a.png", PNG, "image/png")}, data={"token": user["token"]}).json()
        file = settings.UPLOADS_DIR / Path(sent["photoUrl"]).name
        path = f"/api/photos/{sent['viewToken']}/view"
        with ThreadPoolExecutor(6) as pool:
            answers = list(pool.map(lambda _: client.post(path), range(6)))
        assert sorted(a.status_code for a in answers) == [200] + [410] * 5
        assert next(a for a in answers if a.status_code == 200).json()["patientName"] == "Ravi Kumar"
        assert client.get(f"/photo/{sent['viewToken']}").status_code == 410
        assert file.exists()
        assert remove(user).json() == {"deleted": True, "photos": 2, "locations": 0, "photosPending": 0}
        assert not file.exists()
        assert client.get(f"/photo/{sent['viewToken']}").status_code == 404


class TestOldQRCodes:
    def test_unsigned_ones_keep_opening(self):
        assert scan(old_qr()).json()["fullName"] == "Ravi Kumar"

    def test_signed_ones_are_checked(self, monkeypatch):
        unsigned = old_qr(fullName="Unsigned")
        monkeypatch.setattr(settings, "TOKEN_SECRET", "secret")
        monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", False)
        signed = old_qr()
        assert scan(signed).status_code == 200
        assert scan(signed[:-2] + ("AA" if signed[-2:] != "AA" else "BB")).status_code == 404
        assert scan(unsigned).status_code == 404
        monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", True)
        assert scan(unsigned).status_code == 200

    def test_new_qrs_do_not_depend_on_the_signing_secret(self, monkeypatch):
        """Changing or losing TOKEN_SECRET must not break them."""
        monkeypatch.setattr(settings, "TOKEN_SECRET", "one")
        user = register()
        monkeypatch.setattr(settings, "TOKEN_SECRET", "two")
        assert scan(user["token"]).status_code == 200

    def test_operator_can_switch_one_off(self, capsys):
        token = old_qr()
        assert manage.revoke(f"https://jeevanqr.vercel.app/scan/{token}") == 0
        assert scan(token).status_code == 410
        assert scan(token + "=").status_code == 410  # the same QR written differently
        assert scan(old_qr(fullName="Someone Else")).status_code == 200
        assert manage.revoke(f"https://jeevanqr.vercel.app/scan/{token}") == 0
        assert manage.revoke("https://example.com/") == 1

    def test_operator_can_switch_off_a_new_one(self):
        user = register()
        assert manage.revoke(user["publicUrl"]) == 0
        assert scan(user["token"]).status_code == 410
        assert count("profiles") == 0
        assert manage.revoke("/scan/v2." + "A" * 22) == 1

    def test_one_deleted_in_the_json_files_stays_off(self, monkeypatch):
        token = old_qr()
        monkeypatch.setattr(database, "revoked", {token_fingerprint(token): "time"})
        assert scan(token).status_code == 410


class TestOutage:
    def test_scanning_during_an_outage(self, monkeypatch):
        user, old = register(), old_qr()
        use(monkeypatch, UNREACHABLE)
        answer = scan(user["token"])
        assert answer.status_code == 503
        assert "112" in answer.json()["error"] and answer.headers["retry-after"]
        assert client.get(f"/scan/{user['token']}").status_code == 200  # the page with the 112 button
        assert scan(old).json()["fullName"] == "Ravi Kumar"  # holds the details itself
        use(monkeypatch, ADDRESS)
        assert scan(user["token"]).status_code == 200

    def test_nothing_is_reported_as_done(self, monkeypatch):
        user = register()
        use(monkeypatch, UNREACHABLE)
        assert remove(user).status_code == 503
        assert client.post("/api/register", json=PERSON).status_code == 503
        assert client.get("/api/stats").status_code == 503

    def test_a_database_that_never_answers(self, monkeypatch):
        import threading
        release = threading.Event()
        monkeypatch.setattr(storage, "_READ_SECONDS", 0.2)
        monkeypatch.setattr(repository, "find_qr", lambda _: release.wait(20))
        assert scan("v2." + "A" * 22).status_code == 503
        release.set()

    def test_missing_tables_are_an_outage_not_a_crash(self):
        alembic("downgrade", "base")
        try:
            assert scan("v2." + "A" * 22).status_code == 503
            assert scan(old_qr()).status_code == 200
            assert manage.check() == 1
        finally:
            alembic("upgrade", "head")

    def test_dropped_connections_are_replaced(self):
        user = register()
        admin = db_engine.make_engine(ADDRESS)
        with admin.begin() as connection:
            connection.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"))
        admin.dispose()
        assert scan(user["token"]).status_code == 200

    def test_no_personal_data_in_the_log(self, monkeypatch, caplog):
        with caplog.at_level(logging.DEBUG):
            user = register()
            sql("ALTER TABLE profiles ADD CONSTRAINT temporary CHECK (full_name <> 'Secret Name')")
            try:
                assert client.post("/api/register", json={**PERSON, "fullName": "Secret Name"}).status_code == 503
            finally:
                sql("ALTER TABLE profiles DROP CONSTRAINT temporary")
            use(monkeypatch, "postgresql://someone:hunter2@127.0.0.1:1/none_test")
            scan(user["token"])
        messages = " ".join(record.getMessage() for record in caplog.records if not record.name.startswith("httpx"))
        assert "PostgreSQL error" in messages
        for private in ("Secret Name", "Ravi", "9876543210", "hunter2", user["manageKey"]):
            assert private not in messages


OTHER_SERVER = """
import json, sys
from app.main import app
from fastapi.testclient import TestClient
client = TestClient(app)
job, token, key = sys.argv[1:]
if job == "scan":
    print(client.get(f"/api/users/{token}/public").status_code)
else:
    print(client.delete(f"/api/users/{token}", headers={"X-Manage-Key": key}).status_code)
"""


def on_another_server(job, user):
    """A new process with its own memory and an empty disk, like a new Vercel instance."""
    environment = {**os.environ, "DATABASE_URL": ADDRESS, "VERCEL": "1", "SITE_URL": "https://jeevan.example.com"}
    result = subprocess.run([sys.executable, "-c", OTHER_SERVER, job, user["token"], user["manageKey"]],
                            cwd=HERE, env=environment, capture_output=True, text=True, timeout=60, check=True)
    return int(result.stdout.strip().splitlines()[-1])


def test_servers_share_the_data_and_restarts_keep_it():
    user = register()
    assert on_another_server("scan", user) == 200
    assert on_another_server("delete", user) == 200
    assert scan(user["token"]).status_code == 410
    assert on_another_server("scan", user) == 410


class TestRateLimit:
    def test_servers_count_together(self, monkeypatch):
        monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
        monkeypatch.setattr(security.time, "time", lambda: 1_800_000_000.0)  # stay inside one minute
        codes = []
        for _ in range(5):
            monkeypatch.setattr(security, "_recent", {})  # as if each request reached a new server
            codes.append(client.post("/api/register", json=PERSON).status_code)
        assert codes == [200, 200, 200, 429, 429]
        token = register()  # refused
        assert "token" not in token
        assert "testclient" not in str(sql("SELECT key FROM rate_limits"))

    def test_old_counts_are_removed(self):
        sql("INSERT INTO rate_limits VALUES ('old', 5, now() - interval '1 minute')")
        assert repository.count_write("new", 60) == 1
        assert [row[0] for row in sql("SELECT key FROM rate_limits")] == ["new"]


class TestAddress:
    @pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
    def test_neon_address(self, scheme):
        url = database_url(f"{scheme}://me:pw@ep-x-pooler.ap-southeast-1.aws.neon.tech/db?sslmode=require&channel_binding=require")
        assert url.drivername == "postgresql+psycopg"
        assert dict(url.query) == {"sslmode": "require", "channel_binding": "require"}

    @pytest.mark.parametrize("mode,used", [("", "require"), ("?sslmode=disable", "require"), ("?sslmode=prefer", "require"), ("?sslmode=verify-full", "verify-full")])
    def test_ssl_cannot_be_turned_off(self, mode, used):
        assert database_url(f"postgresql://me:pw@db.example.com/db{mode}").query["sslmode"] == used

    @pytest.mark.parametrize("address", ["mysql://me:hunter2@host/db", "hunter2", "postgresql://me:hunter2@host:port/db"])
    def test_a_wrong_address_does_not_show_the_password(self, address):
        with pytest.raises(StorageUnavailable) as error:
            database_url(address)
        assert "hunter2" not in str(error.value)


class TestMigrations:
    def test_down_and_up_again(self):
        register()
        alembic("downgrade", "base")
        assert sql("SELECT to_regclass('profiles'), to_regclass('qr_codes')")[0] == (None, None)
        alembic("upgrade", "head")
        assert manage.check() == 0
        assert scan(register()["token"]).status_code == 200

    def test_tables_match_the_models(self):
        command.check(Config(HERE / "alembic.ini"))


QR = {}  # the codes used in the files below


@pytest.fixture
def folder(tmp_path):
    """JSON files as the old version writes them, for invented people."""
    good, deleted = old_qr(), old_qr(fullName="Deleted Person")
    raw = {**PERSON, "createdAt": "2026-01-02T03:04:05+00:00"}
    files = {
        "users.json": {
            good: {**raw, "manageKeyHash": hashlib.sha256(b"old-code").hexdigest()},
            "a" * 32: {**raw, "fullName": "Oldest Kind"},
            deleted: raw,
            old_qr(fullName="Foreign"): {**raw, "emergencyContacts": [{"name": "Secret", "phone": "+14155550123"}]},
            old_qr(fullName="Damaged"): "text",
        },
        "revoked.json": {token_fingerprint(deleted): "2026-02-02T00:00:00+00:00"},
        "accident_logs.json": [
            {"id": 1, "token": good, "latitude": 28.6, "longitude": 77.2, "reportedAt": "2026-03-03T00:00:00+00:00"},
            {"id": 2, "token": good, "latitude": 999, "longitude": 77.2, "reportedAt": "2026-03-03T00:00:00+00:00"},
            {"id": 3, "token": "unknown", "latitude": 1, "longitude": 1},
        ],
        "photos.json": {"view1": {"filename": "a.jpg", "token": good, "viewed": True, "viewedAt": "2026-03-03T00:00:00Z"}},
    }
    for name, content in files.items():
        (tmp_path / name).write_text(json.dumps(content), encoding="utf-8")
    QR.update(good=good, deleted=deleted)
    return tmp_path


def results(report):
    return {name: (c["imported"], c["skipped"], c["failed"]) for name, c in report.counts.items()}


class TestImport:
    EXPECTED = {"revoked.json": (1, 0, 0), "users.json": (2, 1, 2), "accident_logs.json": (1, 1, 1), "photos.json": (1, 0, 0)}

    def test_dry_run_saves_nothing(self, folder):
        assert results(json_import.import_json(folder, apply=False)) == self.EXPECTED
        assert [count(t) for t in ("profiles", "qr_codes", "audit_logs")] == [0, 0, 0]

    def test_import_twice(self, folder):
        before = {p.name: p.read_bytes() for p in folder.glob("*.json")}
        assert results(json_import.import_json(folder, apply=True)) == self.EXPECTED
        assert scan(QR["good"]).json()["fullName"] == "Ravi Kumar"
        assert scan("a" * 32).json()["fullName"] == "Oldest Kind"
        assert scan(QR["deleted"]).status_code == 410
        assert sql("SELECT count(*) FROM profiles WHERE created_at = '2026-01-02T03:04:05Z'")[0][0] == 2
        again = json_import.import_json(folder, apply=True)
        assert all(counts["imported"] == 0 for counts in again.counts.values())
        assert [count(t) for t in ("profiles", "location_reports", "emergency_photos")] == [2, 1, 1]
        assert {p.name: p.read_bytes() for p in folder.glob("*.json")} == before

    def test_old_delete_code_still_works(self, folder):
        json_import.import_json(folder, apply=True)
        assert remove({"token": QR["good"]}, "old-code").json()["locations"] == 1
        assert scan(QR["good"]).status_code == 410
        json_import.import_json(folder, apply=True)  # must not bring it back
        assert scan(QR["good"]).status_code == 410

    def test_deleted_in_json_after_an_earlier_import(self, folder):
        json_import.import_json(folder, apply=True)
        (folder / "revoked.json").write_text(json.dumps({token_fingerprint(QR["good"]): "2026-04-04T00:00:00+00:00"}))
        json_import.import_json(folder, apply=True)
        assert scan(QR["good"]).status_code == 410

    def test_an_imported_unsigned_qr_is_trusted_without_accepting_forged_ones(self, folder, monkeypatch):
        json_import.import_json(folder, apply=True)
        monkeypatch.setattr(settings, "TOKEN_SECRET", "secret")
        monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", False)
        forged = base64.urlsafe_b64encode(json.dumps({"n": "Forged", "b": "B+", "e": [], "g": [], "t": 1}).encode()).decode()
        assert (scan(QR["good"]).status_code, scan(forged).status_code) == (200, 404)

    def test_command_backs_up_and_shows_no_personal_data(self, folder, tmp_path_factory, monkeypatch, capsys):
        backups = tmp_path_factory.mktemp("backups")
        monkeypatch.setattr(sys, "argv", ["manage.py", "import-json", "--apply", "--folder", str(folder), "--backups", str(backups)])
        assert manage.main() == 1  # some records failed
        copy, = backups.iterdir()
        assert {p.name: p.read_bytes() for p in copy.iterdir()} == {p.name: p.read_bytes() for p in folder.glob("*.json")}
        shown = capsys.readouterr().out
        assert "users.json           imported 2, skipped 1, failed 2" in shown
        for private in ("Ravi", "Foreign", "Secret", "4155550123", QR["good"]):
            assert private not in shown

    def test_a_damaged_file_stops_everything(self, folder):
        (folder / "photos.json").write_text("{", encoding="utf-8")
        with pytest.raises(ValueError, match="photos.json"):
            json_import.import_json(folder, apply=True)
        assert count("profiles") == 0


class TestProtectedPhotos:
    JPEG = b"\xff\xd8\xff" + b"\x00" * 50

    def sign(self, token):
        return client.post(f"/api/users/{token}/photos/sign").json()

    def test_shown_only_through_this_site(self, cloudinary, monkeypatch):
        user = register()
        ticket = self.sign(user["token"])
        fields = ticket["fields"]
        assert ticket["protected"] and fields["type"] == "authenticated" and fields["allowed_formats"] == "jpg"
        assert "test-API_SECRET" not in json.dumps(ticket)
        monkeypatch.setattr(cloudinary_service, "fetch_protected", lambda public_id: self.JPEG if public_id == fields["public_id"] else None)
        code = ticket["viewPath"].rsplit("/", 1)[1]
        for _ in range(2):  # several helpers and relatives may open it
            info = client.post(f"/api/photos/{code}/view").json()
            assert info["photoUrl"] == f"/api/photos/{code}/image" and info["oneTime"] is False
            assert "cloudinary" not in json.dumps(info) and fields["public_id"] not in json.dumps(info)
            picture = client.get(info["photoUrl"])
            assert picture.content == self.JPEG and picture.headers["cache-control"] == "no-store"
        assert client.get("/api/photos/wrong/image").status_code == 404

    def test_the_link_ends(self, cloudinary, monkeypatch):
        monkeypatch.setattr(cloudinary_service, "fetch_protected", lambda _: self.JPEG)
        user = register()
        code = self.sign(user["token"])["viewPath"].rsplit("/", 1)[1]
        assert client.get(f"/api/photos/{code}/image").status_code == 200
        sql("UPDATE emergency_photos SET created_at = now() - interval '8 days'")
        assert client.get(f"/api/photos/{code}/image").status_code == 404
        assert client.post(f"/api/photos/{code}/view").status_code == 404

    def test_deleting_the_qr_deletes_the_photo_and_the_link(self, cloudinary, monkeypatch):
        monkeypatch.setattr(cloudinary_service, "fetch_protected", lambda _: self.JPEG)
        user = register()
        ticket = self.sign(user["token"])
        code = ticket["viewPath"].rsplit("/", 1)[1]
        cloudinary.works = False
        assert remove(user).json()["photosPending"] == 1
        assert client.get(f"/api/photos/{code}/image").status_code == 404  # at once, even if Cloudinary is down
        cloudinary.works = True
        assert remove(user).json()["photosPending"] == 0
        assert set(cloudinary.asked) == {ticket["fields"]["public_id"]} and all(cloudinary.protected)
        assert client.post(f"/api/users/{user['token']}/photos/sign").status_code == 404

    def test_after_the_deletion_nothing_leads_to_the_photo(self, cloudinary, monkeypatch):
        asked = []
        monkeypatch.setattr(cloudinary_service, "fetch_protected", lambda name: asked.append(name) or self.JPEG)  # as if a copy were left
        user, other = register(), register()
        code, kept = (self.sign(u["token"])["viewPath"].rsplit("/", 1)[1] for u in (user, other))
        assert client.get(f"/api/photos/{code}/image").content == self.JPEG
        assert remove(user, key="wrong").status_code == 403
        assert client.get(f"/api/photos/{code}/image").status_code == 200  # a wrong code deletes nothing
        assert remove(user).json()["photosPending"] == 0
        assert sql("SELECT count(*) FROM emergency_photos WHERE delete_requested_at IS NULL")[0][0] == 1  # the other person's
        asked.clear()
        assert client.get(f"/api/photos/{code}/image").status_code == 404
        assert client.post(f"/api/photos/{code}/view").status_code == 404
        assert client.get(f"/photo/{code}").status_code == 404
        assert asked == []  # Cloudinary is not even asked
        assert client.get(f"/api/photos/{kept}/image").status_code == 200

    def test_a_photo_deleted_while_it_is_fetched_is_not_shown(self, cloudinary, monkeypatch):
        user = register()
        code = self.sign(user["token"])["viewPath"].rsplit("/", 1)[1]

        def slow(_):
            assert repository.delete_by_owner(storage.lookup_hash(user["token"]), storage.sha256(user["manageKey"]))
            return self.JPEG
        monkeypatch.setattr(cloudinary_service, "fetch_protected", slow)
        assert client.get(f"/api/photos/{code}/image").status_code == 404

    def test_not_offered_without_the_secret_or_for_unknown_qrs(self, cloudinary, monkeypatch):
        assert client.post("/api/users/v2." + "A" * 22 + "/photos/sign").status_code == 404
        user = register()
        monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", None)
        assert self.sign(user["token"]) == {"protected": False}
        assert count("emergency_photos") == 0

    def test_no_more_than_the_limit(self, cloudinary, monkeypatch):
        monkeypatch.setattr(repository, "MAX_PHOTOS_PER_QR", 2)
        user = register()
        assert [self.sign(user["token"])["protected"] for _ in range(3)] == [True, True, False]

    def test_signatures_match_cloudinarys_own_library(self, cloudinary, monkeypatch):
        """The expected values were made with the official cloudinary package, version 1.49.0."""
        for name, value in (("CLOUD_NAME", "demo"), ("API_KEY", "k"), ("API_SECRET", "s3cret")):
            monkeypatch.setattr(settings, f"CLOUDINARY_{name}", value)
        monkeypatch.setattr(cloudinary_service.time, "time", lambda: 1800000000)
        assert cloudinary_service.sign_upload("jeevanqr/abc")["fields"]["signature"] == "6f4309942f4f1a149097cb1dd9195d2fe6801cbf"


class TestLateUploads:
    """An upload allowed before the deletion can finish after it. Cloudinary's rules are followed by a stand-in."""

    @pytest.fixture
    def account(self, monkeypatch):
        for name in ("CLOUD_NAME", "API_KEY", "API_SECRET"):
            monkeypatch.setattr(settings, f"CLOUDINARY_{name}", f"test-{name}")
        state = type("State", (), {"stored": set(), "asked": [], "down": False})()
        state.meanwhile = lambda: None

        def urlopen(request, timeout):
            assert request.full_url == "https://api.cloudinary.com/v1_1/test-CLOUD_NAME/image/destroy"
            values = dict(parse_qsl(request.data.decode()))
            assert values.pop("api_key") and values.pop("signature") == cloudinary_service._sign(values)
            assert set(values) <= {"public_id", "type", "timestamp", "invalidate"}  # one exact name, no folder or prefix
            asset = (values.get("type", "upload"), values["public_id"])
            state.asked.append(asset)
            state.meanwhile()
            if state.down:
                raise URLError("down")
            found = asset in state.stored
            state.stored.discard(asset)
            return io.BytesIO(json.dumps({"result": "ok" if found else "not found"}).encode())
        monkeypatch.setattr(cloudinary_service, "urlopen", urlopen)
        return state

    def allow(self, user):
        """Permission for an upload. Returns the asset it would make."""
        return "authenticated", client.post("/api/scan/photos/sign", json={"token": user["token"]}).json()["fields"]["public_id"]

    def age(self, asset, minutes):
        sql(f"UPDATE emergency_photos SET created_at = now() - interval '{minutes} minutes' WHERE reference = :name", name=asset[1])

    def clean_up(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["manage.py", "delete-photos"])
        return manage.main(), capsys.readouterr().out

    def test_an_upload_that_finishes_after_the_deletion_is_deleted(self, account, monkeypatch, capsys):
        user = register()
        asset = self.allow(user)
        assert remove(user).json() == {"deleted": True, "photos": 1, "locations": 0, "photosPending": 0}
        account.stored.add(asset)  # the slow upload arrives
        self.age(asset, 121)
        code, shown = self.clean_up(monkeypatch, capsys)
        assert code == 0 and account.stored == set() and count("emergency_photos") == 0
        assert asset[1] not in shown and "Ravi" not in shown

    @pytest.mark.parametrize(("minutes", "left"), [(0, 1), (61, 1), (119, 1), (121, 0)])
    def test_not_found_counts_only_after_two_hours(self, account, monkeypatch, capsys, minutes, left):
        user = register()
        asset = self.allow(user)
        remove(user)
        self.age(asset, minutes)
        code, shown = self.clean_up(monkeypatch, capsys)
        assert code == 0 and count("emergency_photos") == left  # not found, both times
        assert ("checked once more" in shown) == bool(left)
        account.stored.add(asset)
        self.clean_up(monkeypatch, capsys)
        assert (account.stored == set()) == bool(left)

    def test_a_photo_found_before_two_hours_is_deleted_at_once_and_the_name_is_kept(self, account, monkeypatch, capsys):
        user = register()
        asset = self.allow(user)
        account.stored.add(asset)
        remove(user)
        assert account.stored == set() and count("emergency_photos") == 1

    def test_the_time_is_taken_before_cloudinary_is_asked(self, account, monkeypatch, capsys):
        user = register()
        asset = self.allow(user)
        remove(user)
        self.age(asset, 119)
        account.meanwhile = lambda: self.age(asset, 121)  # the two hours end while the answer is on its way
        self.clean_up(monkeypatch, capsys)
        assert count("emergency_photos") == 1

    def test_a_failure_after_two_hours_keeps_the_name(self, account, monkeypatch, capsys):
        user = register()
        asset = self.allow(user)
        remove(user)
        account.stored.add(asset)
        self.age(asset, 60 * 24 * 30)
        account.down = True
        for _ in range(2):
            code, shown = self.clean_up(monkeypatch, capsys)
            assert code == 1 and "waiting to be deleted: 1" in shown and count("emergency_photos") == 1
        account.down = False
        assert self.clean_up(monkeypatch, capsys)[0] == 0
        assert account.stored == set() and count("emergency_photos") == 0

    def test_permission_given_while_the_owner_deletes(self, account, monkeypatch, capsys):
        user = register()
        remove(user)
        _, form = anyio.run(storage.start_protected_photo, user["token"])  # it was still active a moment ago
        asset = ("authenticated", form["fields"]["public_id"])
        account.stored.add(asset)
        self.clean_up(monkeypatch, capsys)
        assert account.stored == set() and count("emergency_photos") == 1

    def test_nothing_of_anybody_else_is_deleted(self, account, monkeypatch, capsys):
        user, other = register(), register()
        mine, theirs = self.allow(user), self.allow(other)
        others = {theirs, ("upload", mine[1]), ("authenticated", mine[1] + "0"), ("authenticated", mine[1][:-1]),
                  ("upload", "jeevanqr/not-in-this-database"), ("authenticated", "jeevanqr/of-another-database")}
        account.stored |= others | {mine}
        self.age(theirs, 60 * 24)  # old, but nobody asked to delete it
        remove(user)
        account.stored.add(mine)
        for minutes in (0, 121, 121):
            self.age(mine, minutes)
            self.clean_up(monkeypatch, capsys)
        assert set(account.asked) == {mine} and account.stored == others
        assert sql("SELECT reference, delete_requested_at FROM emergency_photos") == [(theirs[1], None)]
        assert scan(other["token"]).status_code == 200

    def test_running_it_again_or_twice_at_once_changes_nothing(self, account, monkeypatch, capsys):
        users = [register() for _ in range(3)]
        for user in users:
            asset = self.allow(user)
            remove(user)
            self.age(asset, 121)
        account.meanwhile = Barrier(4, timeout=20).wait  # all four hold the same list before the first one is done
        with ThreadPoolExecutor(4) as pool:
            assert {tuple(left) for left in pool.map(lambda _: storage.delete_waiting_photos(), range(4))} == {(0, 0)}
        assert sql("SELECT count(*) FROM audit_logs WHERE action = 'photos_deleted'")[0][0] == 3
        account.asked.clear()
        assert self.clean_up(monkeypatch, capsys) == (0, "Photos still waiting to be deleted: 0\n") and account.asked == []

    def test_the_daily_run_takes_all_of_them(self, account, monkeypatch, capsys):
        user = register()
        first = self.allow(user)
        remove(user)
        sql("INSERT INTO emergency_photos (id, qr_code_id, storage, reference, delete_requested_at, created_at) SELECT gen_random_uuid(),"
            " qr_code_id, storage, 'jeevanqr/' || n, now(), now() - interval '1 day' FROM emergency_photos, generate_series(1, 150) n")
        assert self.clean_up(monkeypatch, capsys)[0] == 0
        assert sql("SELECT reference FROM emergency_photos") == [(first[1],)]


def test_health_check(monkeypatch):
    assert client.get("/api/health").json() == {"status": "ok", "storage": "postgresql"}
    monkeypatch.setattr(settings, "VERCEL", "1")
    monkeypatch.setattr(settings, "VERCEL_ENV", "preview")
    assert client.get("/api/health").json()["database"] == db_engine.database_mark()
    use(monkeypatch, UNREACHABLE)
    assert client.get("/api/health").status_code == 503


def test_the_accepted_notice_is_kept():
    register(noticeVersion="2026-12-27")
    register()
    assert sorted(sql("SELECT notice_version FROM profiles"), key=str) == [("2026-12-27",), (None,)]


def test_old_locations_are_deleted_only_when_asked():
    user = register()
    for _ in range(2):
        client.post(f"/api/users/{user['token']}/location", json={"latitude": 28.6, "longitude": 77.2})
    assert count("location_reports") == 2
    sql("UPDATE location_reports SET created_at = now() - interval '91 days' WHERE id = (SELECT id FROM location_reports LIMIT 1)")
    assert manage.forget_locations(90, apply=False) == 0 and count("location_reports") == 2
    assert manage.forget_locations(90, apply=True) == 0 and count("location_reports") == 1


class TestConnections:
    def test_reads_have_no_transaction_and_writes_do(self):
        from psycopg.pq import TransactionStatus
        for block, status in ((db_engine.reading, TransactionStatus.IDLE), (db_engine.writing, TransactionStatus.INTRANS), (db_engine.reading, TransactionStatus.IDLE)):
            with block() as connection:  # the same pooled connection each time
                connection.execute(text("SELECT 1"))
                assert connection.connection.dbapi_connection.info.transaction_status == status

    def test_a_failed_write_leaves_nothing(self):
        with pytest.raises(StorageUnavailable), db_engine.writing() as connection:
            connection.execute(text("INSERT INTO rate_limits (key, hits, expires_at) VALUES (repeat('a', 64), 1, now())"))
            connection.execute(text("SELECT 1 / 0"))
        assert count("rate_limits") == 0

    def test_the_server_connects_before_the_first_scan(self):
        db_engine.get_engine.cache_clear()
        with TestClient(app) as started:
            for _ in range(200):
                if db_engine.get_engine().pool.checkedin():
                    break
                time.sleep(0.05)
            assert db_engine.get_engine().pool.checkedin() == 1
            assert started.get("/").status_code == 200

    def test_the_server_starts_without_the_database(self, monkeypatch):
        use(monkeypatch, UNREACHABLE)
        with TestClient(app) as started:
            assert started.get("/").status_code == 200


class TestBackup:
    """Needs pg_dump and pg_restore; the folder can be given in PG_TOOLS."""

    TOOLS = os.environ.get("PG_TOOLS") or None

    @pytest.fixture
    def empty(self):
        """A second database, made for one test."""
        url = database_url(ADDRESS)
        name = f"{url.database.removesuffix('_test')}_restore_test"
        admin = make_engine(ADDRESS)
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield url.set(database=name).render_as_string(hide_password=False)
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()

    @pytest.fixture
    def key(self, tmp_path_factory):
        pytest.importorskip("cryptography", reason="requirements-backup.txt is not installed")
        file = tmp_path_factory.mktemp("key") / "backup.key"
        backup.make_key(file)
        return file

    @pytest.fixture
    def file(self, tmp_path, key):
        if not shutil.which("pg_dump", path=self.TOOLS):
            pytest.skip("pg_dump is not installed")
        _, gone = register(), register()
        assert remove(gone).status_code == 200
        return backup.make_backup(ADDRESS, tmp_path, key, tools=self.TOOLS)[0]

    def test_restored_copy_is_complete_and_deleted_people_stay_deleted(self, file, key, empty):
        rows = backup.restore_backup(file, empty, key, [ADDRESS], self.TOOLS)
        assert (rows["profiles"], rows["qr_codes"]) == (1, 2)
        with pytest.raises(ValueError, match="not empty"):
            backup.restore_backup(file, empty, key, [ADDRESS], self.TOOLS)

    def test_nothing_readable_reaches_the_disk(self, file, key):
        assert list(file.parent.iterdir()) == [file]
        contents = file.read_bytes()
        assert b"PGDMP" not in contents and b"Ravi" not in contents
        assert backup._decrypt(file, key).startswith(b"PGDMP")

    def test_a_damaged_backup_or_another_key_is_refused(self, file, key, empty, tmp_path_factory):
        other = tmp_path_factory.mktemp("other") / "backup.key"
        backup.make_key(other)
        with pytest.raises(ValueError, match="not its key"):
            backup.restore_backup(file, empty, other, [ADDRESS], self.TOOLS)
        contents = bytearray(file.read_bytes())
        contents[len(contents) // 2] ^= 1
        file.write_bytes(contents)
        with pytest.raises(ValueError, match="damaged"):
            backup.restore_backup(file, empty, key, [ADDRESS], self.TOOLS)

    def test_a_key_is_never_replaced(self, key):
        before = key.read_bytes()
        with pytest.raises(FileExistsError):
            backup.make_key(key)
        assert key.read_bytes() == before

    def test_never_restored_over_the_database_in_use(self, tmp_path):
        pooled = "postgresql://u:p@ep-a-1-pooler.x.neon.tech/neondb?sslmode=require"
        with pytest.raises(ValueError, match="the app uses"):
            backup.restore_backup(tmp_path / "x", pooled.replace("-pooler", ""), tmp_path / "k", [pooled])

    def test_only_old_backups_are_deleted_and_only_after_a_new_one(self, tmp_path, key, monkeypatch):
        old = [tmp_path / f"jeevanqr-{n}.dump.enc" for n in range(9)]
        notes = tmp_path / "notes.txt"
        for n, path in enumerate([*old, notes]):
            path.write_text("x")
            os.utime(path, (n + 1, n + 1))

        def fails(*_, **__):
            raise OSError("no")

        monkeypatch.setattr(backup, "_run", fails)
        with pytest.raises(OSError, match="no"):
            backup.make_backup(ADDRESS, tmp_path, key, keep_days=30)
        assert all(path.exists() for path in old)

        monkeypatch.setattr(backup, "_run", lambda *_, **__: b"new")
        file, deleted = backup.make_backup(ADDRESS, tmp_path, key, keep_days=30)
        # The seven newest always stay, however old they are
        assert deleted == 3 and sorted(tmp_path.iterdir()) == sorted([*old[3:], notes, file])

    def test_the_password_is_not_on_the_command_line(self, tmp_path, key, monkeypatch):
        calls = []
        monkeypatch.setattr(backup.shutil, "which", lambda *_, **__: "pg_dump")
        monkeypatch.setattr(backup.subprocess, "run", lambda command, env, **_: calls.append((command, env)) or type("R", (), {"returncode": 1, "stderr": b"refused"}))
        with pytest.raises(OSError, match="refused"):
            backup.make_backup("postgresql://u:geheim@db.example/x", tmp_path, key)
        command, env = calls[0]
        assert "geheim" not in " ".join(command) and env["PGPASSWORD"] == "geheim" and env["PGSSLMODE"] == "require"
        assert list(tmp_path.iterdir()) == []


class TestLegacyMigration:
    """docs/LEGACY_QR_MIGRATION.md: today, during the replacement period, and after it."""

    def forged(self, **changes):
        """Anyone can write this: a well-formed old QR with the forger's own number."""
        content = {"n": "Forged", "b": "B+", "e": [{"n": "Helper", "p": "9999999999"}], "g": [{"n": "Police", "p": "100"}], "t": 1, **changes}
        return base64.urlsafe_b64encode(json.dumps(content).encode()).decode().rstrip("=")

    def close(self, monkeypatch):
        monkeypatch.setattr(settings, "TOKEN_SECRET", "new-secret")
        monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", False)

    def keep(self, token, capsys):
        assert manage.keep(f"https://x.example/scan/{token}", apply=True) == 0
        return capsys.readouterr().out.strip().rsplit(" ", 1)[1]

    def test_a_new_qr_is_confirmed(self):
        assert scan(register()["token"]).json()["verified"] is True

    def test_an_old_or_forged_one_opens_with_a_warning(self):
        """They look the same. Neither is refused before the owner of the site decides so."""
        for token in (old_qr(), self.forged(), old_qr() + ".wrongsignature"):
            answer = scan(token)
            assert (answer.status_code, answer.json()["verified"]) == (200, False)

    def test_an_invalid_signature_is_refused_once_there_is_a_secret(self, monkeypatch):
        monkeypatch.setattr(settings, "TOKEN_SECRET", "new-secret")
        monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", True)
        assert scan(old_qr()).json()["verified"] is True  # signed by this server
        assert scan(self.forged() + ".wrongsignature").status_code == 404
        assert scan(self.forged()).json()["verified"] is False

    def test_a_known_one_is_confirmed_and_survives_the_end_of_the_period(self, monkeypatch, capsys):
        known, other = old_qr(), old_qr(fullName="Not Known")
        self.keep(known, capsys)
        assert scan(known).json()["verified"] is True
        self.close(monkeypatch)
        assert scan(known).json()["emergencyContacts"][0]["name"] == "Sunita"
        assert [scan(t).status_code for t in (other, self.forged(), known[:-6] + "AAAAAA")] == [404, 404, 404]
        assert scan(register()["token"]).status_code == 200

    def test_the_owner_of_a_known_one_can_delete_it(self, monkeypatch, capsys):
        token = old_qr()
        code = self.keep(token, capsys)
        assert remove({"token": token}, code).status_code == 200
        assert scan(token).status_code == 410
        assert manage.keep(token, apply=True) == 1  # it must not come back
        assert scan(token).status_code == 410

    def test_keeping_asks_first_and_refuses_damaged_codes(self, capsys):
        assert manage.keep(old_qr(), apply=False) == 0
        shown = capsys.readouterr().out
        assert "Sunita (...3210)" in shown and "9876543210" not in shown and count("profiles") == 0
        for bad in ("v2." + "A" * 22, "eyJxx", "", self.forged(e=[{"n": "Foreign", "p": "+14155550123"}])):
            with pytest.raises(ValueError, match="not"):
                manage.keep(bad, apply=True)
        assert count("profiles") == 0

    @pytest.mark.parametrize("token", ["eyJ", "eyJuIjoxfQ", "a.b.c", "%00", "eyJuIjoi" + "A" * 3000, "null", "W10"])
    def test_malformed_codes_are_refused(self, token):
        assert scan(token).status_code == 404

    def test_many_scans_at_once_while_one_is_switched_off(self):
        tokens = [old_qr(), self.forged(), register()["token"]]
        with ThreadPoolExecutor(12) as pool:
            assert {r.status_code for r in pool.map(scan, tokens * 12)} == {200}
            off = pool.submit(manage.revoke, tokens[0])
            assert {r.status_code for r in pool.map(scan, tokens * 8)} <= {200, 410}
            assert off.result() == 0
        assert [scan(t).status_code for t in tokens] == [410, 200, 200]


class TestCodeInTheBody:
    """The links of new QRs, /scan#CODE, and the requests of the pages, with a real database."""

    @staticmethod
    def ask(path, token, key=None, **more):
        return client.post(path, json={"token": token, **more}, headers={"X-Manage-Key": key} if key else {})

    def test_the_life_of_a_new_qr(self):
        mine, other = register(), register()
        token = mine["token"]
        assert mine["publicUrl"] == f"/scan#{token}"
        assert storage._OPAQUE_TOKEN.fullmatch(token)  # random, nothing about the person
        assert mine["qrImageUrl"] == "data:image/png;base64," + base64.b64encode(self.ask("/api/scan/qr", token).content).decode()
        assert self.ask("/api/scan", token).json() == scan(token).json()
        assert self.ask("/api/scan", token).json()["fullName"] == PERSON["fullName"]
        assert self.ask("/api/scan/location", token, latitude=28.6, longitude=77.2).json() == {"ok": True}
        assert count("location_reports") == 1
        for key in (None, "wrong", other["manageKey"]):
            assert self.ask("/api/scan/delete", token, key).status_code == 403
        assert self.ask("/api/scan/delete", token, mine["manageKey"]).json()["deleted"] is True
        assert {self.ask("/api/scan", token).status_code, scan(token).status_code} == {410}
        assert self.ask("/api/scan/qr", token).status_code == 404
        assert (count("profiles"), count("location_reports")) == (1, 0)
        assert self.ask("/api/scan", other["token"]).status_code == 200

    def test_the_operator_switches_off_a_new_link(self):
        user = register()
        assert manage.revoke("https://x.example" + user["publicUrl"]) == 0
        assert {self.ask("/api/scan", user["token"]).status_code, scan(user["token"]).status_code} == {410}

    def test_an_older_qr_works_with_both_kinds_of_request(self):
        token = encode_user_token({**PERSON, "createdAt": "2026-01-01T00:00:00+00:00"})
        answer = self.ask("/api/scan", token)
        assert answer.status_code == 200 and answer.json() == scan(token).json()
        assert answer.json()["verified"] is False

    def test_scanning_does_not_count_as_writing(self, monkeypatch):
        token = register()["token"]
        sql("TRUNCATE rate_limits")
        monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 2)
        assert {self.ask("/api/scan", token).status_code for _ in range(8)} == {200}
        assert count("rate_limits") == 0
