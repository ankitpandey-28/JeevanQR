"""Deletion, rate limit, header, validation and storage tests."""

import json
from pathlib import Path

import pytest
from app import database
from app.config import settings
from app.main import app
from app.middleware import security
from app.services.token_service import encode_user_token
from app.services.validation import is_valid_indian_phone
from fastapi.testclient import TestClient

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


def details(**changes):
    return {
        "fullName": "Ravi Kumar",
        "bloodGroup": "B+",
        "emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}],
        "governmentHelplines": [{"name": "Police", "number": "100"}],
        **changes,
    }


def register(**changes):
    return client.post("/api/register", json=details(**changes)).json()


def upload(token, contents=PNG):
    return client.post("/api/upload-photo", files={"photo": ("a.png", contents, "image/png")}, data={"token": token})


def test_tests_do_not_use_the_real_data_folders():
    assert settings.BASE_DIR not in settings.DATABASE_DIR.parents
    assert settings.BASE_DIR not in settings.UPLOADS_DIR.parents


class TestDeletion:
    def test_deletes_everything_of_one_person_only(self):
        mine, other = register(), register(fullName="Asha")
        for token in (mine["token"], other["token"]):
            client.post(f"/api/users/{token}/location", json={"latitude": 28.6, "longitude": 77.2})
            assert upload(token).status_code == 200
        files = {info["token"]: settings.UPLOADS_DIR / info["filename"] for info in database.photos.values()}

        resp = client.delete(f"/api/users/{mine['token']}", headers={"X-Manage-Key": mine["manageKey"]})
        assert resp.json() == {"deleted": True, "photos": 1, "locations": 1}
        assert not files[mine["token"]].exists()
        for name in ("users.json", "accident_logs.json", "photos.json"):
            text = (settings.DATABASE_DIR / name).read_text(encoding="utf-8")
            assert mine["token"] not in text
            assert other["token"] in text

        # The printed QR stops working, also written in another way
        for token in (mine["token"], mine["token"].split(".")[0], mine["token"].split(".")[0] + "=="):
            assert client.get(f"/api/users/{token}/public").status_code == 410
        assert client.get(f"/api/qr/{mine['token']}").status_code == 404
        assert upload(mine["token"]).status_code == 404
        assert client.get(f"/api/users/{other['token']}/public").status_code == 200
        assert files[other["token"]].exists()

    def test_deleted_qr_stays_deleted_after_a_restart(self, monkeypatch):
        mine = register()
        client.delete(f"/api/users/{mine['token']}", headers={"X-Manage-Key": mine["manageKey"]})
        monkeypatch.setattr(database, "revoked", {})
        database.load_revoked()
        assert client.get(f"/api/users/{mine['token']}/public").status_code == 410

    @pytest.mark.parametrize("key", [None, "", "wrong"])
    def test_needs_the_right_delete_code(self, key):
        mine = register()
        headers = {} if key is None else {"X-Manage-Key": key}
        assert client.delete(f"/api/users/{mine['token']}", headers=headers).status_code == 403
        assert client.get(f"/api/users/{mine['token']}/public").status_code == 200

    def test_older_qr_without_a_delete_code_is_not_deletable(self):
        token = encode_user_token(details())
        database.save_user(token, details())
        assert client.delete(f"/api/users/{token}", headers={"X-Manage-Key": ""}).status_code == 403

    def test_code_is_not_in_the_qr_public_data_or_database(self):
        mine = register()
        public = client.get(f"/api/users/{mine['token']}/public").text
        stored = (settings.DATABASE_DIR / "users.json").read_text(encoding="utf-8")
        assert mine["manageKey"] not in public + stored + mine["token"]
        assert "manageKeyHash" not in public

    def test_failure_is_never_reported_as_deleted(self, monkeypatch):
        mine = register()
        monkeypatch.setattr(database, "_write_json", lambda *args: False)
        resp = client.delete(f"/api/users/{mine['token']}", headers={"X-Manage-Key": mine["manageKey"]})
        assert resp.status_code == 500
        assert "deleted" not in resp.json()

    def test_server_without_storage_says_so(self, monkeypatch):
        monkeypatch.setattr(settings, "VERCEL", "1")
        monkeypatch.setattr(settings, "VERCEL_ENV", "development")
        mine = register()
        assert mine["manageKey"] is None
        assert client.delete(f"/api/users/{mine['token']}", headers={"X-Manage-Key": "x"}).status_code == 501


class TestLimits:
    def test_writes_are_limited_but_scanning_is_not(self, monkeypatch):
        token = register()["token"]
        monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
        monkeypatch.setattr(security, "_recent", {})
        codes = [client.post("/api/register", json=details()).status_code for _ in range(5)]
        assert codes == [200, 200, 200, 429, 429]
        assert client.post(f"/api/users/{token}/location", json={}).status_code == 200  # counted apart
        assert {client.get(f"/api/users/{token}/public").status_code for _ in range(10)} == {200}

    def test_a_faked_address_does_not_avoid_the_limit(self, monkeypatch):
        monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1)
        monkeypatch.setattr(security, "_recent", {})
        codes = [client.post("/api/register", json=details(), headers={"X-Forwarded-For": f"1.1.1.{n}"}).status_code for n in range(2)]
        assert codes == [200, 429]

    def test_large_bodies_are_refused(self):
        assert client.post("/api/register", content=b"x" * 70_000).status_code == 413


class TestHeaders:
    def test_pages_and_api_have_security_headers(self):
        for path in ("/", "/js/scan.js", "/scan/abc", "/api/stats"):
            headers = client.get(path).headers
            for name, value in security.SECURITY_HEADERS.items():
                assert headers[name] == value, (path, name)
        assert client.get("/api/stats").headers["cache-control"] == "no-store"

    def test_vercel_sends_the_same_headers(self):
        config = json.loads((Path(__file__).parent.parent / "vercel.json").read_text(encoding="utf-8"))
        # Vercel adds its own, stronger Strict-Transport-Security; one of ours would replace it
        ours = {name: value for name, value in security.SECURITY_HEADERS.items() if name != "Strict-Transport-Security"}
        assert config["routes"][0] == {"src": "/(.*)", "headers": ours, "continue": True}

    def test_vercels_https_rule_is_not_replaced(self, monkeypatch):
        monkeypatch.setattr(settings, "VERCEL", "1")
        headers = client.get("/api/stats").headers
        assert "strict-transport-security" not in headers
        assert headers["x-frame-options"] == "DENY"

    def test_other_sites_cannot_send_credentials(self):
        assert "access-control-allow-credentials" not in client.get("/api/stats", headers={"Origin": "https://evil.example"}).headers


class TestInput:
    @pytest.mark.parametrize("phone", ["9876543210", "+91 98765 43210", "919876543210", "09876543210", "1123456789", "112"])
    def test_indian_numbers(self, phone):
        assert is_valid_indian_phone(phone)

    @pytest.mark.parametrize("phone", ["+14155550123", "+447911123456", "14155550123", "0123456789", "9876543210123", "+112", "98765"])
    def test_other_numbers(self, phone):
        assert not is_valid_indian_phone(phone)

    @pytest.mark.parametrize("changes", [
        {"bloodGroup": "X+"},
        {"fullName": "a" * 81},
        {"emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}] * 21},
        {"emergencyContacts": [{"name": "सुनीता कुमारी शर्मा", "phone": "9876543210"}] * 20},
    ])
    def test_unusable_registrations_are_refused(self, changes):
        assert client.post("/api/register", json=details(**changes)).status_code == 400

    def test_largest_accepted_token_still_makes_a_qr(self, monkeypatch):
        from app.routers.registration import MAX_TOKEN_LENGTH
        from app.services.qr_service import generate_qr_png
        assert generate_qr_png("https://jeevan-qr-5tb1.vercel.app/scan/" + "a" * MAX_TOKEN_LENGTH)

    @pytest.mark.parametrize("body", [{"latitude": 91}, {"longitude": 181}, {"mapsUrl": "https://evil.example"}, {"mapsUrl": "https://maps.google.com.evil.example/"}])
    def test_bad_locations_are_refused(self, body):
        assert client.post(f"/api/users/{register()['token']}/location", json=body).status_code == 422

    def test_a_page_pretending_to_be_a_photo_is_refused(self):
        assert upload(register()["token"], b"<script>alert(1)</script>").status_code == 400


class TestStorage:
    def test_a_damaged_file_is_kept(self, tmp_path, monkeypatch):
        file = tmp_path / "users.json"
        file.write_text('{"half": ', encoding="utf-8")
        monkeypatch.setattr(database, "USERS_FILE", file)
        monkeypatch.setattr(database, "users", {})
        database.load_users()
        assert [kept.read_text(encoding="utf-8") for kept in tmp_path.glob("users.json.damaged-*")] == ['{"half": ']

    def test_a_failed_save_leaves_the_old_file(self, tmp_path):
        file = tmp_path / "data.json"
        assert database._write_json(file, {"a": 1})
        with pytest.raises(TypeError):
            database._write_json(file, {"a": object()})
        assert json.loads(file.read_text(encoding="utf-8")) == {"a": 1}

    def test_personal_details_are_not_logged(self, caplog):
        caplog.set_level("INFO")
        token = register()["token"]
        client.post(f"/api/users/{token}/location", json={"latitude": 28.6139, "longitude": 77.2})
        messages = " ".join(record.getMessage() for record in caplog.records if record.name.startswith("app"))
        assert "Ravi" not in messages
        assert "28.6139" not in messages
