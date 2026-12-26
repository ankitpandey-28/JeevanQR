"""Regression tests for bugs found in the audit of 27 December 2026."""

import base64
import json
from pathlib import Path

import pytest
from app import database
from app.config import Settings
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app, raise_server_exceptions=False)
GOOD = {"n": "Ravi", "b": "B+", "e": [{"n": "Sunita", "p": "9876543210"}], "g": [{"n": "Police", "p": "100"}], "t": 1798291061603}


def token(raw):
    data = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def registration(**changes):
    return {
        "fullName": "Ravi",
        "bloodGroup": "B+",
        "emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}],
        "governmentHelplines": [{"name": "Police", "number": "100"}],
        **changes,
    }


@pytest.mark.parametrize("changes", [
    {"n": {"x": 1}}, {"b": ["B+"]}, {"n": None},
    {"e": [{"n": "Sunita", "p": {"x": 1}}]}, {"g": [{"n": [], "p": "100"}]},
])
def test_invented_qr_with_wrong_types_is_unknown(changes):
    assert client.get(f"/api/users/{token({**GOOD, **changes})}/public").status_code == 404


def test_number_saved_without_quotes_still_opens():
    resp = client.get(f"/api/users/{token({**GOOD, 'e': [{'n': 'Sunita', 'p': 9876543210}]})}/public")
    assert resp.status_code == 200
    assert base64.b64decode(resp.json()["emergencyContacts"][0]["phoneEncoded"]) == b"9876543210"


def test_too_much_data_for_a_qr_is_a_clear_error():
    resp = client.get(f"/api/qr/{token({**GOOD, 'n': 'A' * 3000})}")
    assert resp.status_code == 400
    assert "Too many details" in resp.json()["error"]


def test_deeply_nested_token_does_not_crash(monkeypatch):
    monkeypatch.setattr(database, "revoked", {"other": "time"})
    assert client.get(f"/api/users/{token(b'[' * 20000)}/public").status_code == 404


def test_foreign_helpline_is_refused():
    for number, status in (("+14155550123", 400), ("+911123456789", 200), ("1800-11-4000", 200), ("1091", 200)):
        body = registration(governmentHelplines=[{"name": "Help", "number": number}])
        assert client.post("/api/register", json=body).status_code == status, number


def test_no_delete_code_if_the_record_was_not_saved(monkeypatch):
    monkeypatch.setattr(database, "_write_json", lambda *args: False)
    resp = client.post("/api/register", json=registration())
    assert resp.status_code == 200  # the QR itself works without the record
    assert resp.json()["manageKey"] is None


@pytest.mark.parametrize("values,expected", [
    ({"NODE_ENV": "production", "DATA_DIR": "/srv/data"}, False),
    ({"NODE_ENV": "production"}, True),
    ({"VERCEL": "1", "DATA_DIR": "/srv/data"}, True),
    ({}, False),
])
def test_server_with_a_data_folder_keeps_its_data(values, expected):
    """System services often have no HOME; that must not switch storage off."""
    base = {"NODE_ENV": "development", "HOME": None, "VERCEL": None, "DATA_DIR": None}
    assert Settings(_env_file=None, **{**base, **values}).is_serverless is expected


@pytest.mark.parametrize("name", ["users", "accident_logs", "photos"])
def test_file_with_the_wrong_contents_is_kept(tmp_path, monkeypatch, name):
    file = tmp_path / "data.json"
    file.write_text('"text"', encoding="utf-8")
    monkeypatch.setattr(database, f"{name.upper()}_FILE", file)
    monkeypatch.setattr(database, name, getattr(database, name))  # put back afterwards
    getattr(database, f"load_{name}")()
    assert len(list(tmp_path.glob("data.json.damaged-*"))) == 1


def test_wrong_list_of_deleted_qr_codes_stops_the_server(tmp_path, monkeypatch):
    file = tmp_path / "revoked.json"
    file.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(database, "REVOKED_FILE", file)
    with pytest.raises(RuntimeError):
        database.load_revoked()


def test_requirements_include_what_the_tests_import():
    text = (Path(__file__).parent / "requirements.txt").read_text(encoding="utf-8")
    assert "httpx2==" in text  # needed by fastapi.testclient
