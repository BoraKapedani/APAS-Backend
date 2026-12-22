import json

import pyotp
from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.mfa import consume_recovery_code, create_recovery_codes, decrypt_totp_secret, encrypt_totp_secret, hash_challenge_id, verify_totp


def test_totp_secret_is_encrypted_and_round_trips(monkeypatch):
    monkeypatch.setattr(settings, "MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    secret = pyotp.random_base32()
    encrypted = encrypt_totp_secret(secret)
    assert encrypted != secret
    assert decrypt_totp_secret(encrypted) == secret


def test_totp_verification_returns_timecode_and_rejects_wrong_code():
    secret = pyotp.random_base32()
    code = pyotp.TOTP(secret).now()
    assert isinstance(verify_totp(secret, code), int)
    wrong_code = "000000" if code != "000000" else "111111"
    assert verify_totp(secret, wrong_code) is None


def test_recovery_codes_are_hashed_and_single_use():
    codes, hashes = create_recovery_codes(count=2)
    updated = consume_recovery_code(codes[0], json.dumps(hashes))
    assert updated is not None
    assert len(json.loads(updated)) == 1
    assert consume_recovery_code(codes[0], updated) is None


def test_challenge_identifier_is_hashed():
    assert hash_challenge_id("sample-challenge") != "sample-challenge"
    assert hash_challenge_id("sample-challenge") == hash_challenge_id("sample-challenge")


def test_mfa_challenge_ticket_cannot_be_used_as_access_token(monkeypatch):
    import pytest
    from jose import JWTError

    from app.core.security import create_mfa_challenge_token, decode_access_token

    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "ci-test-key-which-is-long-enough-for-signing")
    ticket, _ = create_mfa_challenge_token("42", "mfa_login")

    with pytest.raises(JWTError):
        decode_access_token(ticket)
