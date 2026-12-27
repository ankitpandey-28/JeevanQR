"""The check of the real Cloudinary account, tried on a stand-in that can be made to misbehave."""

import io
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlsplit

import pytest
from app.config import settings
from app.services import cloudinary_check, cloudinary_service


class Account:
    """Keeps pictures in memory and follows Cloudinary's rules, unless told not to."""

    def __init__(self):
        self.photos, self.public, self.replaces, self.any_type, self.deletes = {}, False, False, False, True

    def send(self, form, contents):
        fields = {k: v for k, v in form["fields"].items() if k not in ("api_key", "signature")}
        if cloudinary_service._sign(fields) != form["fields"]["signature"]:
            return 401, {}
        if not contents.startswith(b"\xff\xd8\xff") and not self.any_type:
            return 400, {}
        name = fields["public_id"]
        if name not in self.photos or self.replaces:
            self.photos[name] = contents
        return 200, {"type": "authenticated", "public_id": name, "etag": hash(self.photos[name])}

    def delete(self, name, protected=False):
        if self.deletes:
            self.photos.pop(name, None)
        return self.deletes


@pytest.fixture
def account(monkeypatch):
    account = Account()
    for name in ("CLOUD_NAME", "API_KEY", "API_SECRET"):
        monkeypatch.setattr(settings, f"CLOUDINARY_{name}", "test")
    monkeypatch.setattr(cloudinary_check, "send", account.send)
    monkeypatch.setattr(cloudinary_check, "opens", lambda url: account.public)
    monkeypatch.setattr(cloudinary_service, "fetch_protected", account.photos.get)
    monkeypatch.setattr(cloudinary_service, "delete_photo", account.delete)
    return account


def test_a_good_account_passes_and_nothing_stays(account):
    results = cloudinary_check.run()
    assert len(results) == 8 and all(ok for _, ok in results)
    assert account.photos == {}


@pytest.mark.parametrize(("fault", "value", "found"), [
    ("public", True, "nobody can open it"), ("replaces", True, "cannot replace"),
    ("any_type", True, "PNG"), ("deletes", False, "deleting"),
])
def test_every_fault_is_found(account, fault, value, found):
    setattr(account, fault, value)
    assert any(found in what for what, ok in cloudinary_check.run() if not ok)


JPEG = b"\xff\xd8\xff" + b"\x00" * 50


class Network:
    """Cloudinary behind urlopen. Its delivery network keeps a copy of all it has sent, also after a deletion."""

    def __init__(self):
        self.stored, self.copies, self.asked = {"jeevanqr/abc": JPEG}, {}, []

    def urlopen(self, request, timeout):
        url = request if isinstance(request, str) else request.full_url
        parts, body = urlsplit(url), getattr(request, "data", None)
        self.asked.append((parts.hostname, parts.path))
        if parts.hostname == "res.cloudinary.com":
            name = parts.path.split("/v1/")[1].removesuffix(".jpg")
            contents = self.copies.setdefault(url, self.stored[name]) if name in self.stored else self.copies.get(url)
            return self.answer(url, contents)
        values = dict(parse_qsl(body.decode() if body else parts.query))
        assert values.pop("api_key") == "key"
        if values.pop("signature") != cloudinary_service._sign(values):
            raise HTTPError(url, 401, "", None, None)
        if parts.path.endswith("/destroy"):
            assert values["invalidate"] == "true" and values["type"] == "authenticated"
            return self.answer(url, b'{"result":"%s"}' % (b"ok" if self.stored.pop(values["public_id"], None) else b"not found"))
        assert parts.path == "/v1_1/demo/image/download" and values["type"] == "authenticated"
        if int(values["expires_at"]) <= cloudinary_service.time.time():
            raise HTTPError(url, 401, "", None, None)
        return self.answer(url, self.stored.get(values["public_id"]))

    def answer(self, url, contents):
        if contents is None:
            raise HTTPError(url, 404, "", None, None)
        return io.BytesIO(contents)


@pytest.fixture
def network(monkeypatch):
    network = Network()
    for name, value in (("CLOUD_NAME", "demo"), ("API_KEY", "key"), ("API_SECRET", "s3cret")):
        monkeypatch.setattr(settings, f"CLOUDINARY_{name}", value)
    monkeypatch.setattr(cloudinary_service, "urlopen", network.urlopen)
    return network


def test_a_deleted_photo_is_gone_although_the_delivery_network_keeps_copies(network):
    # What was measured on 27 December 2026: an address that was opened before works on after the deletion
    old = "https://res.cloudinary.com/demo/image/authenticated/s--x--/v1/jeevanqr/abc.jpg"
    assert network.urlopen(old, 1).read() == JPEG
    assert cloudinary_service.fetch_protected("jeevanqr/abc") == JPEG
    assert cloudinary_service.delete_photo("jeevanqr/abc", protected=True)
    assert network.urlopen(old, 1).read() == JPEG
    assert cloudinary_service.fetch_protected("jeevanqr/abc") is None


def test_reading_a_photo_makes_no_copy_in_the_delivery_network(network):
    for _ in range(3):
        assert cloudinary_service.fetch_protected("jeevanqr/abc") == JPEG
    assert network.copies == {} and {host for host, _ in network.asked} == {"api.cloudinary.com"}


def test_an_address_for_one_photo_ends_and_opens_no_other(network, monkeypatch):
    address = cloudinary_service.download_url("jeevanqr/abc")
    assert "s3cret" not in address and network.urlopen(address, 1).read() == JPEG
    network.stored["jeevanqr/other"] = JPEG
    ends = "expires_at=" + dict(parse_qsl(urlsplit(address).query))["expires_at"]
    assert ends in address
    for changed in (address.replace("abc", "other"), address.replace("authenticated", "upload"),
                    address.replace(ends, "expires_at=9999999999"), address.split("&signature=")[0] + "&signature=" + "a" * 40):
        with pytest.raises(HTTPError):
            network.urlopen(changed, 1)
    later = cloudinary_service.time.time() + 61
    monkeypatch.setattr(cloudinary_service.time, "time", lambda: later)
    with pytest.raises(HTTPError):
        network.urlopen(address, 1)


def test_an_unreadable_photo_does_not_put_its_address_into_the_log(network, caplog):
    assert cloudinary_service.fetch_protected("jeevanqr/unknown") is None
    assert "404" in caplog.text and "signature" not in caplog.text and "jeevanqr/unknown" not in caplog.text


def test_signature_matches_cloudinarys_own_library(network, monkeypatch):
    """The expected value was made with private_download_url of the official cloudinary package, version 1.49.0."""
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "k")
    monkeypatch.setattr(cloudinary_service.time, "time", lambda: 1800000000)
    address = urlsplit(cloudinary_service.download_url("jeevanqr/abc"))
    assert address.hostname == "api.cloudinary.com" and address.path == "/v1_1/demo/image/download"
    assert dict(parse_qsl(address.query)) == {
        "timestamp": "1800000000", "public_id": "jeevanqr/abc", "format": "jpg", "type": "authenticated", "expires_at": "1800000060",
        "signature": "3d55a54e38d0a06dc55c4e22240a830993911419", "api_key": "k"}
