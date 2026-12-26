"""Signed QR token tests."""

import pytest
from app.config import settings
from app.services.token_service import decode_user_token, encode_user_token

USER = {
    "fullName": "Ravi",
    "bloodGroup": "B+",
    "emergencyContacts": [{"name": "Sunita", "phone": "9876543210"}],
    "governmentHelplines": [{"name": "Police", "number": "100"}],
}


@pytest.fixture
def unsigned(monkeypatch):
    monkeypatch.setattr(settings, "TOKEN_SECRET", None)
    token = encode_user_token(USER)
    monkeypatch.setattr(settings, "TOKEN_SECRET", "test-secret")
    monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", False)
    return token


def test_signed_token_roundtrip(unsigned):
    assert decode_user_token(encode_user_token(USER))["fullName"] == "Ravi"


def test_forged_tokens_rejected(unsigned):
    signature = encode_user_token(USER).split(".")[1]
    assert decode_user_token(unsigned) is None
    assert decode_user_token(unsigned + ".forged") is None
    assert decode_user_token("A" + unsigned[1:] + "." + signature) is None


def test_old_tokens_accepted_only_when_allowed(unsigned, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_UNSIGNED_TOKENS", True)
    assert decode_user_token(unsigned)["fullName"] == "Ravi"
    assert decode_user_token(unsigned + ".forged") is None
