"""The check of the real Cloudinary account, tried on a stand-in that can be made to misbehave."""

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
    monkeypatch.setattr(cloudinary_check.time, "sleep", lambda _: None)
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
