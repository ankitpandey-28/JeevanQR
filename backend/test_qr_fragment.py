"""New links keep the code of a QR behind #, and requests carry it in the body. Printed links keep working."""

import base64
import json
import logging
from pathlib import Path

import manage
import pytest
from app.config import settings
from app.main import app
from app.middleware import security
from fastapi.testclient import TestClient

# As in test_site_url.py: from an earlier version, for an invented person
PRINTED = "eyJuIjoiVGVzdCBQZXJzb24iLCJiIjoiTysiLCJlIjpbeyJuIjoiU2FtcGxlIiwicCI6Ijk4NzY1NDMyMTAifV0sImciOlt7Im4iOiJQb2xpY2UiLCJwIjoiMTAwIn1dLCJ0IjoxNzk4MjkxMDYxNjAzfQ"
PERSON = {
    "fullName": "Invented Person", "bloodGroup": "B+",
    "emergencyContacts": [{"name": "Contact", "phone": "9876543210"}],
    "governmentHelplines": [{"name": "Police", "number": "100"}],
}
addresses = []


async def recorded(scope, receive, send):
    """The app, noting every address that a web server would write into its access log."""
    if scope["type"] == "http":
        addresses.append(scope["path"] + "?" + scope["query_string"].decode())
    await app(scope, receive, send)


client = TestClient(recorded)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    addresses.clear()
    monkeypatch.setattr(settings, "TOKEN_SECRET", None)
    monkeypatch.setattr(security, "_recent", {})


def ask(path, token, key=None, **more):
    return client.post(path, json={"token": token, **more}, headers={"X-Manage-Key": key} if key else {})


def test_the_whole_life_of_a_qr_never_shows_its_code_in_an_address(caplog):
    caplog.set_level(logging.DEBUG)
    user = client.post("/api/register", json=PERSON).json()
    token = user["token"]
    assert user["publicUrl"] == f"/scan#{token}"
    assert client.get(user["publicUrl"]).status_code == 200  # the client leaves out the part behind #, as browsers do
    picture = ask("/api/scan/qr", token)
    assert picture.content.startswith(b"\x89PNG") and picture.headers["cache-control"] == "no-store"
    assert ask("/api/scan", token).json()["fullName"] == "Invented Person"
    assert ask("/api/scan/location", token, latitude=28.6, longitude=77.2).json() == {"ok": True}
    assert ask("/api/scan/photos/sign", token).json() == {"protected": False}
    assert ask("/api/scan/delete", token).status_code == 403
    assert ask("/api/scan/delete", token, "wrong").status_code == 403
    assert ask("/api/scan", token).status_code == 200
    assert ask("/api/scan/delete", token, user["manageKey"]).json()["locations"] == 1
    assert ask("/api/scan", token).status_code == 410
    assert ask("/api/scan/qr", token).status_code == 404
    assert ask("/api/scan/location", token).status_code == 404

    assert len(addresses) == 13 and "/scan?" in addresses
    assert not [address for address in addresses if token[:12] in address]
    ours = "\n".join(r.getMessage() for r in caplog.records)
    assert token not in ours and "Invented Person" not in ours


def test_registration_gives_no_address_that_holds_the_code():
    user = client.post("/api/register", json=PERSON).json()
    token = user.pop("token")
    # Whatever a program requests from this answer, the code is not in the address
    for value in user.values():
        assert token not in value.split("#")[0]
    picture = base64.b64decode(user["qrImageUrl"].removeprefix("data:image/png;base64,"), validate=True)
    assert picture == ask("/api/scan/qr", token).content
    assert not [address for address in addresses if token[:12] in address]


def test_a_picture_that_cannot_be_made_does_not_lose_the_delete_code(monkeypatch):
    monkeypatch.setattr(settings, "SITE_URL", "https://not a site")
    answer = client.post("/api/register", json=PERSON)
    assert answer.status_code == 200
    user = answer.json()
    assert user["qrImageUrl"] is None and user["manageKey"]
    assert "SITE_URL" in ask("/api/scan/qr", user["token"]).json()["error"]
    assert ask("/api/scan/delete", user["token"], user["manageKey"]).status_code == 200


def test_old_and_new_requests_answer_the_same():
    for token in (client.post("/api/register", json=PERSON).json()["token"], PRINTED, "unknown", "v2." + "A" * 22):
        old, new = client.get(f"/api/users/{token}/public"), ask("/api/scan", token)
        assert (old.status_code, old.json()) == (new.status_code, new.json())
        old, new = client.get(f"/api/qr/{token}"), ask("/api/scan/qr", token)
        assert (old.status_code, old.content) == (new.status_code, new.content)


def test_a_deletion_counts_for_both_kinds_of_link():
    for first in ("old", "new"):
        user = client.post("/api/register", json=PERSON).json()
        token, key = user["token"], {"X-Manage-Key": user["manageKey"]}
        done = client.delete(f"/api/users/{token}", headers=key) if first == "old" else ask("/api/scan/delete", token, user["manageKey"])
        assert done.status_code == 200
        assert client.get(f"/api/users/{token}/public").status_code == ask("/api/scan", token).status_code == 410


@pytest.mark.parametrize("path", ["/scan", "/scan/", f"/scan/{PRINTED}"])
def test_the_page_opens_for_new_and_printed_links(path):
    page = client.get(path, follow_redirects=False)
    assert page.status_code == 200
    assert "/js/qr-link.js" in page.text and "tel:112" in page.text


@pytest.mark.parametrize("token", ["", " ", "v2.", "v2.short", "v2." + "A" * 23, "v2.<script>", "eyJ", PRINTED[:-9], "ज", "../../etc/passwd", "a" * 4096])
def test_damaged_codes_are_unknown(token):
    assert ask("/api/scan", token).status_code == 404
    assert ask("/api/scan/qr", token).status_code == 404
    assert ask("/api/scan/location", token).status_code == 404
    assert ask("/api/scan/delete", token, "x").status_code == 403


@pytest.mark.parametrize("body", [{}, {"token": None}, {"token": 5}, {"token": ["a"]}, {"token": "a" * 4097}, []])
def test_a_missing_or_impossible_code_is_refused(body):
    for path in ("/api/scan", "/api/scan/qr", "/api/scan/location", "/api/scan/photos/sign", "/api/scan/delete"):
        assert client.post(path, json=body).status_code == 422


@pytest.mark.parametrize("values", [{"VERCEL": "1", "VERCEL_ENV": "production"}, {"VERCEL": "1", "VERCEL_ENV": "preview"}, {"NODE_ENV": "production"}])
def test_a_public_site_without_a_database_makes_no_qr_with_details_inside(monkeypatch, values):
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    answer = client.post("/api/register", json=PERSON)
    assert answer.status_code == 503 and "token" not in answer.json()
    assert ask("/api/scan", PRINTED).status_code == 200  # printed ones still open


def test_scanning_is_never_limited_but_writing_is(monkeypatch):
    user = client.post("/api/register", json=PERSON).json()
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
    monkeypatch.setattr(security, "_recent", {})
    # Many people may scan from one mobile network address
    assert {ask("/api/scan", user["token"]).status_code for _ in range(10)} == {200}
    assert {ask("/api/scan/qr", user["token"]).status_code for _ in range(10)} == {200}
    assert [ask("/api/scan/photos/sign", user["token"]).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert [ask("/api/scan/delete", user["token"], "wrong").status_code for _ in range(4)] == [403, 403, 403, 429]
    assert ask("/api/scan/location", user["token"]).status_code == 200  # counted apart


def test_vercel_serves_the_page_for_the_new_link():
    routes = json.loads((Path(__file__).parent.parent / "vercel.json").read_text(encoding="utf-8"))["routes"]
    sources = [route["src"] for route in routes]
    assert routes[sources.index("^/scan/?$")]["dest"] == "/frontend/scan.html"
    assert sources.index("^/scan/?$") < sources.index("/scan/(.*)")
    assert routes[sources.index("/scan/(.*)")]["dest"] == "/backend/index.py"


@pytest.mark.parametrize("link", ["https://x.example/scan#{}", "https://x.example/scan/#{}", "/scan#{}", "https://x.example/scan/{}", "https://x.example/scan/{}?a=1#top", "https://x.example/qr.html?token={}", "https://x.example/qr.html#{}", " {} "])
def test_the_operator_can_use_every_kind_of_link(link):
    assert manage._token(link.format("v2.abc_-")) == "v2.abc_-"
