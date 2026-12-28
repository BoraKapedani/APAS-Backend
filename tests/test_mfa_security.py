import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pyotp
import pytest
from cryptography.fernet import Fernet
from jose import JWTError

from app.core.config import settings
from app.core.mfa import consume_recovery_code, create_recovery_codes, decrypt_totp_secret, encrypt_totp_secret, hash_challenge_id, verify_totp
from app.core.rate_limit import login_bucket_hashes, login_rate_limit_exceeded
from app.core.security import create_access_token_with_jti, decode_access_token, hash_token_identifier


def test_expired_mfa_lock_is_cleared_before_setup():
    from app.api.v1.endpoints.auth import _check_mfa_lock

    record = SimpleNamespace(
        locked_until=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1),
        failed_attempts=5,
    )
    user = SimpleNamespace(id=1)

    _check_mfa_lock(db=None, record=record, user=user, request=None)

    assert record.locked_until is None
    assert record.failed_attempts == 0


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
    from app.core.security import create_mfa_challenge_token, decode_access_token

    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "ci-test-key-which-is-long-enough-for-signing")
    ticket, _ = create_mfa_challenge_token("42", "mfa_login")

    with pytest.raises(JWTError):
        decode_access_token(ticket)


def test_access_token_has_unique_jti_and_expiry(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "ci-test-key-which-is-long-enough-for-signing")
    token1, jti1, expires1 = create_access_token_with_jti("42", "Administrator")
    token2, jti2, _ = create_access_token_with_jti("42", "Administrator")
    payload = decode_access_token(token1)

    assert jti1 != jti2
    assert payload["jti"] == jti1
    assert payload["sub"] == "42"
    assert expires1.tzinfo is not None


def test_token_identifier_hash_is_one_way_and_stable():
    assert hash_token_identifier("sample-jti") != "sample-jti"
    assert hash_token_identifier("sample-jti") == hash_token_identifier("sample-jti")


def test_login_rate_limit_hashes_are_stable_and_scoped():
    email_hash, pair_hash = login_bucket_hashes("USER@example.com", "127.0.0.1")
    assert email_hash == login_bucket_hashes(" user@example.com ", "127.0.0.1")[0]
    assert pair_hash != login_bucket_hashes("user@example.com", "127.0.0.2")[1]
    assert len(email_hash) == 64
    assert len(pair_hash) == 64


def test_login_rate_limit_thresholds(monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_MAX_EMAIL", 10)
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_MAX_PAIR", 5)
    assert not login_rate_limit_exceeded(9, 4)
    assert login_rate_limit_exceeded(10, 0)
    assert login_rate_limit_exceeded(0, 5)


def test_login_bucket_fingerprints_depend_on_server_secret(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "first-secret-key")
    first = login_bucket_hashes("user@example.com", "127.0.0.1")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "second-secret-key")
    second = login_bucket_hashes("user@example.com", "127.0.0.1")
    assert first != second


def test_security_auth_router_registers_session_and_audit_endpoints():
    from app.api.v1.endpoints.auth import router

    paths = {route.path for route in router.routes}
    assert "/auth/logout" in paths
    assert "/auth/sessions" in paths
    assert "/auth/sessions/{session_id}" in paths
    assert "/auth/audit-events" in paths



def test_optional_mfa_routes_are_registered():
    from app.api.v1.endpoints.auth import router

    paths = {route.path for route in router.routes}
    assert "/auth/mfa/status" in paths
    assert "/auth/mfa/optional/setup" in paths
    assert "/auth/mfa/optional/enable" in paths
    assert "/auth/mfa/optional/disable" in paths


def test_optional_mfa_schemas_validate_password_and_code_lengths():
    from pydantic import ValidationError

    from app.schemas.auth import MFAOptionalDisableRequest, MFAOptionalEnableRequest, MFAOptionalSetupRequest

    assert MFAOptionalSetupRequest(password="correct-password")
    assert MFAOptionalEnableRequest(password="correct-password", code="123456")
    assert MFAOptionalDisableRequest(password="correct-password", code="123456")

    with pytest.raises(ValidationError):
        MFAOptionalSetupRequest(password="")
    with pytest.raises(ValidationError):
        MFAOptionalEnableRequest(password="correct-password", code="123")

def test_current_session_cannot_be_revoked_through_session_management(monkeypatch):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.v1.endpoints import auth

    current_session = SimpleNamespace(
        token_jti_hash="current-token-hash",
        ip_address="127.0.0.1",
    )
    db = SimpleNamespace(scalar=lambda statement: current_session)
    user = SimpleNamespace(id=7)

    monkeypatch.setattr(auth, "decode_access_token", lambda token: {"jti": "current-jti"})
    monkeypatch.setattr(auth, "hash_token_identifier", lambda jti: "current-token-hash")

    with pytest.raises(HTTPException) as exc_info:
        auth.revoke_session(
            "current-session-id",
            request=None,
            token="current-access-token",
            current_user=user,
            db=db,
        )

    assert exc_info.value.status_code == 409
    assert "logout" in exc_info.value.detail.lower()
