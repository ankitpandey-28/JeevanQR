"""Permanent QR code address tests."""

import base64
import logging

import pytest
from app.config import settings
from app.main import app
from app.routers import qr
from app.services.site_url import SiteUrlError, build_scan_url
from fastapi.testclient import TestClient

SITE = "https://jeevan.example.com"
DEPLOYMENT = "jeevanqr-du6ixx8ml-someone-projects.vercel.app"
LOCAL = "http://localhost:3000/"

# Made by the version before this change, for an invented person. Do not
# regenerate: this proves that QR codes already in use can still be read.
EXISTING_TOKEN = "eyJuIjoiVGVzdCBQZXJzb24iLCJiIjoiTysiLCJlIjpbeyJuIjoiU2FtcGxlIiwicCI6Ijk4NzY1NDMyMTAifV0sImciOlt7Im4iOiJQb2xpY2UiLCJwIjoiMTAwIn1dLCJ0IjoxNzk4MjkxMDYxNjAzfQ"

client = TestClient(app, base_url="http://localhost:3000")


def configure(monkeypatch, **values):
    names = ("SITE_URL", "VERCEL", "VERCEL_ENV", "VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
    for name in names:
        monkeypatch.setattr(settings, name, values.get(name))
    monkeypatch.setattr(settings, "NODE_ENV", values.get("NODE_ENV", "development"))
    monkeypatch.setattr(settings, "TOKEN_SECRET", None)  # signing has its own tests


def on_vercel(monkeypatch, site_url, **values):
    configure(monkeypatch, SITE_URL=site_url, VERCEL="1", VERCEL_URL=DEPLOYMENT, **{"VERCEL_ENV": "production", **values})


@pytest.fixture
def encoded(monkeypatch):
    """Record what is put inside the QR code."""
    urls = []
    make = qr.generate_qr_png
    monkeypatch.setattr(qr, "generate_qr_png", lambda url: urls.append(url) or make(url))
    return urls


def test_production_qr_uses_site_url(monkeypatch, encoded):
    on_vercel(monkeypatch, SITE)
    resp = client.get(f"/api/qr/{EXISTING_TOKEN}", headers={"host": DEPLOYMENT})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers["cache-control"] == "no-store"
    assert encoded == [f"{SITE}/scan#{EXISTING_TOKEN}"]


@pytest.mark.parametrize("site_url", [None, "", "   "])
def test_missing_site_url_is_a_clear_error(monkeypatch, encoded, site_url):
    on_vercel(monkeypatch, site_url)
    resp = client.get(f"/api/qr/{EXISTING_TOKEN}")
    assert resp.status_code == 503
    assert "SITE_URL" in resp.json()["error"]
    assert encoded == []


@pytest.mark.parametrize("site_url", [None, "  "])
def test_missing_site_url_uses_the_permanent_vercel_address(monkeypatch, encoded, site_url):
    """Forgetting SITE_URL must not stop QR codes on Vercel."""
    on_vercel(monkeypatch, site_url, VERCEL_PROJECT_PRODUCTION_URL="jeevanqr.vercel.app")
    resp = client.get(f"/api/qr/{EXISTING_TOKEN}", headers={"host": DEPLOYMENT})
    assert resp.status_code == 200
    assert encoded == [f"https://jeevanqr.vercel.app/scan#{EXISTING_TOKEN}"]


@pytest.mark.parametrize(("site_url", "branch", "used"), [
    (None, "jeevanqr-git-neon-setup-someone.vercel.app", "jeevanqr-git-neon-setup-someone.vercel.app"),
    (None, "", DEPLOYMENT),
    (f"https://{DEPLOYMENT}", "", DEPLOYMENT),
])
def test_qr_made_on_a_preview_opens_the_preview(monkeypatch, site_url, branch, used):
    on_vercel(monkeypatch, site_url, VERCEL_ENV="preview", VERCEL_BRANCH_URL=branch, VERCEL_PROJECT_PRODUCTION_URL="jeevanqr.vercel.app")
    assert build_scan_url("abc", LOCAL) == f"https://{used}/scan#abc"


def test_site_url_wins_over_the_vercel_address(monkeypatch):
    on_vercel(monkeypatch, SITE, VERCEL_PROJECT_PRODUCTION_URL="jeevanqr.vercel.app")
    assert build_scan_url("abc", LOCAL) == f"{SITE}/scan#abc"


def test_missing_site_url_in_production_outside_vercel(monkeypatch):
    configure(monkeypatch, NODE_ENV="production")
    with pytest.raises(SiteUrlError, match="not set"):
        build_scan_url("abc", LOCAL)


def test_missing_site_url_is_logged_at_startup(monkeypatch, caplog):
    on_vercel(monkeypatch, None)
    with caplog.at_level(logging.ERROR), TestClient(app):
        pass
    assert "SITE_URL is not set" in caplog.text


@pytest.mark.parametrize("site_url", [
    f"https://{DEPLOYMENT}",
    DEPLOYMENT.upper(),
    "https://jeevanqr-abc123xyz-someone-projects.vercel.app",  # an older deployment
    "https://jeevanqr-git-main-someone-projects.vercel.app",
])
def test_temporary_addresses_are_rejected(monkeypatch, encoded, site_url):
    on_vercel(monkeypatch, site_url)
    assert client.get(f"/api/qr/{EXISTING_TOKEN}").status_code == 503
    assert encoded == []
    with pytest.raises(SiteUrlError, match="temporary"):
        build_scan_url("abc", LOCAL)


@pytest.mark.parametrize("name", ["jeevan-qr-5tb1", "jeevanqr", "jeevan-qr-main"])
def test_permanent_vercel_addresses_are_accepted(monkeypatch, name):
    on_vercel(monkeypatch, f"https://{name}.vercel.app")
    assert build_scan_url("abc", LOCAL) == f"https://{name}.vercel.app/scan#abc"


def test_permanent_address_that_looks_temporary_is_accepted(monkeypatch):
    host = "my-emergency-app.vercel.app"  # "emergency" has 9 letters
    on_vercel(monkeypatch, f"https://{host}", VERCEL_PROJECT_PRODUCTION_URL=host)
    assert build_scan_url("abc", LOCAL) == f"https://{host}/scan#abc"


@pytest.mark.parametrize("site_url", [
    "http://jeevan.example.com", "https://localhost:3000", "ftp://jeevan.example.com", "https://",
    "https://user:pass@jeevan.example.com", f"{SITE}/scan", f"{SITE}?a=1", "https://bad host.com", "https://x.com:port",
])
def test_unusable_addresses_are_rejected(monkeypatch, site_url):
    on_vercel(monkeypatch, site_url)
    with pytest.raises(SiteUrlError):
        build_scan_url("abc", LOCAL)


@pytest.mark.parametrize("site_url", [SITE, f"{SITE}/", f"{SITE}//", f"  {SITE}/ ", "jeevan.example.com/"])
def test_no_duplicate_slashes(monkeypatch, site_url):
    on_vercel(monkeypatch, site_url)
    assert build_scan_url("abc", LOCAL) == f"{SITE}/scan#abc"


@pytest.mark.parametrize("base", ["http://localhost:3000", "http://192.168.1.5:8000"])
def test_local_development_uses_the_address_you_opened(monkeypatch, encoded, base):
    configure(monkeypatch, VERCEL_URL=DEPLOYMENT)
    assert TestClient(app, base_url=base).get(f"/api/qr/{EXISTING_TOKEN}").status_code == 200
    assert encoded == [f"{base}/scan#{EXISTING_TOKEN}"]


def test_local_development_can_set_site_url(monkeypatch):
    configure(monkeypatch, SITE_URL="http://localhost:8080/")
    assert build_scan_url("abc", LOCAL) == "http://localhost:8080/scan#abc"


@pytest.mark.parametrize("site_url", [SITE, None])
def test_existing_qr_codes_still_work(monkeypatch, site_url):
    """Scanning never depends on SITE_URL."""
    on_vercel(monkeypatch, site_url)
    page = client.get(f"/scan/{EXISTING_TOKEN}")
    assert page.status_code == 200
    assert "/js/scan.js" in page.text
    user = client.get(f"/api/users/{EXISTING_TOKEN}/public").json()
    assert user["fullName"] == "Test Person"
    assert user["governmentHelplines"] == [{"name": "Police", "number": "100"}]


def test_new_registration_leads_to_a_permanent_qr(monkeypatch, encoded):
    configure(monkeypatch, SITE_URL=SITE)
    data = client.post("/api/register", json={
        "fullName": "Test Person",
        "bloodGroup": "O+",
        "emergencyContacts": [{"name": "Sample", "phone": "9876543210"}],
        "governmentHelplines": [{"name": "Police", "number": "100"}],
    }).json()
    picture = client.post("/api/scan/qr", json={"token": data["token"]}).content
    assert data["qrImageUrl"] == "data:image/png;base64," + base64.b64encode(picture).decode()
    assert encoded == [SITE + data["publicUrl"]]
    assert client.get(encoded[0].removeprefix(SITE)).status_code == 200
