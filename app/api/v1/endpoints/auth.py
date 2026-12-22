import hmac
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import settings
from app.core.mfa import (
    _fernet, consume_recovery_code, create_recovery_codes, decrypt_totp_secret,
    encrypt_totp_secret, hash_challenge_id, new_totp_secret,
    provisioning_qr_data_uri, provisioning_uri, verify_totp,
)
from app.core.security import create_access_token, create_mfa_challenge_token, decode_mfa_challenge_token, verify_password
from app.db.session import get_db
from app.models.auth import UserMFA
from app.models.entities import Role, User
from app.schemas.auth import MFASetupRequest, MFASetupResponse, MFAVerifyRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _user_response(user: User, role: Role) -> UserResponse:
    return UserResponse(id=user.id, full_name=user.full_name, email=user.email, role=role.name, is_active=user.is_active)


def _get_or_create_mfa(db: Session, user_id: int) -> UserMFA:
    record = db.get(UserMFA, user_id)
    if record is None:
        record = UserMFA(user_id=user_id)
        db.add(record)
        db.flush()
    return record


def _issue_challenge(db: Session, record: UserMFA, user: User, purpose: str) -> TokenResponse:
    ticket, challenge_id = create_mfa_challenge_token(str(user.id), purpose)
    record.challenge_jti_hash = hash_challenge_id(challenge_id)
    db.commit()
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="The user account has no valid role.")
    return TokenResponse(user=_user_response(user, role), mfa_required=purpose == "mfa_login", mfa_setup_required=purpose == "mfa_setup", mfa_ticket=ticket)


def _verify_challenge_ticket(db: Session, ticket: str, purpose: str):
    try:
        payload = decode_mfa_challenge_token(ticket)
        if payload["purpose"] != purpose:
            raise JWTError("Unexpected MFA challenge purpose.")
        user_id = int(payload["sub"])
    except (JWTError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    record = db.get(UserMFA, user_id)
    if record is None or not record.challenge_jti_hash:
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    if not hmac.compare_digest(record.challenge_jti_hash, hash_challenge_id(payload["jti"])):
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    return user, record


def _check_mfa_lock(record: UserMFA) -> None:
    now = _now_utc_naive()
    if record.locked_until and record.locked_until > now:
        seconds = max(1, int((record.locked_until - now).total_seconds()))
        raise HTTPException(status_code=429, detail=f"Too many incorrect verification codes. Try again in {seconds} seconds.")
    if record.locked_until and record.locked_until <= now:
        record.locked_until = None
        record.failed_attempts = 0


def _register_failed_mfa_attempt(db: Session, record: UserMFA) -> None:
    record.failed_attempts = (record.failed_attempts or 0) + 1
    if record.failed_attempts >= settings.MFA_MAX_FAILED_CODES:
        record.locked_until = _now_utc_naive() + timedelta(minutes=settings.MFA_LOCK_MINUTES)
    db.commit()
    if record.locked_until:
        raise HTTPException(status_code=429, detail=f"Too many incorrect verification codes. Try again in {settings.MFA_LOCK_MINUTES} minutes.")
    raise HTTPException(status_code=401, detail="The verification code is incorrect or has expired.")


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> TokenResponse:
    email = form_data.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.", headers={"WWW-Authenticate": "Bearer"})
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="The user account has no valid role.")
    record = db.get(UserMFA, user.id)
    if record and record.is_enabled:
        try:
            _fernet()
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail="MFA encryption is not configured on the server.") from exc
        return _issue_challenge(db, record, user, "mfa_login")
    if role.name in settings.mfa_required_roles:
        try:
            _fernet()
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail="MFA is required for this role, but the server MFA encryption key is not configured.") from exc
        record = _get_or_create_mfa(db, user.id)
        return _issue_challenge(db, record, user, "mfa_setup")
    token = create_access_token(str(user.id), role.name)
    return TokenResponse(access_token=token, expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=_user_response(user, role))


@router.post("/mfa/setup", response_model=MFASetupResponse)
def setup_mfa(payload: MFASetupRequest, db: Session = Depends(get_db)):
    user, record = _verify_challenge_ticket(db, payload.mfa_ticket, "mfa_setup")
    role = db.get(Role, user.role_id)
    if role is None or role.name not in settings.mfa_required_roles:
        raise HTTPException(status_code=403, detail="MFA setup is not required for this account.")
    try:
        _fernet()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    secret = new_totp_secret()
    record.pending_secret_encrypted = encrypt_totp_secret(secret)
    db.commit()
    uri = provisioning_uri(secret, user.email)
    return MFASetupResponse(issuer=settings.MFA_ISSUER, account=user.email, manual_secret=secret, qr_code_data_uri=provisioning_qr_data_uri(uri), message="Scan the QR code with an authenticator app, then enter its current six-digit code.")


@router.post("/mfa/verify", response_model=TokenResponse)
def verify_mfa(payload: MFAVerifyRequest, db: Session = Depends(get_db)):
    try:
        ticket_data = decode_mfa_challenge_token(payload.mfa_ticket)
        purpose = ticket_data["purpose"]
    except (JWTError, KeyError):
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    user, record = _verify_challenge_ticket(db, payload.mfa_ticket, purpose)
    _check_mfa_lock(record)

    if purpose == "mfa_setup":
        if not record.pending_secret_encrypted:
            raise HTTPException(status_code=409, detail="Start MFA setup again.")
        secret = decrypt_totp_secret(record.pending_secret_encrypted)
        timecode = verify_totp(secret, payload.code)
        if timecode is None:
            _register_failed_mfa_attempt(db, record)
        recovery_codes, recovery_hashes = create_recovery_codes()
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == user.id,
                UserMFA.challenge_jti_hash == hash_challenge_id(ticket_data["jti"]),
                UserMFA.is_enabled == False,
            )
            .values(
                secret_encrypted=record.pending_secret_encrypted,
                pending_secret_encrypted=None,
                is_enabled=True,
                last_used_timecode=timecode,
                recovery_code_hashes=json.dumps(recovery_hashes, separators=(",", ":")),
                failed_attempts=0,
                locked_until=None,
                challenge_jti_hash=None,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=401, detail="MFA setup session expired or was already used.")
        db.commit()
        role = db.get(Role, user.role_id)
        if role is None:
            raise HTTPException(status_code=403, detail="The user account has no valid role.")
        return TokenResponse(access_token=create_access_token(str(user.id), role.name), expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=_user_response(user, role), recovery_codes=recovery_codes)

    if purpose != "mfa_login" or not record.is_enabled or not record.secret_encrypted:
        raise HTTPException(status_code=409, detail="MFA is not enabled for this account.")
    secret = decrypt_totp_secret(record.secret_encrypted)
    timecode = verify_totp(secret, payload.code)
    if timecode is not None:
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == user.id,
                UserMFA.is_enabled == True,
                UserMFA.challenge_jti_hash == hash_challenge_id(ticket_data["jti"]),
                or_(
                    UserMFA.last_used_timecode.is_(None),
                    UserMFA.last_used_timecode < timecode,
                ),
            )
            .values(
                last_used_timecode=timecode,
                failed_attempts=0,
                locked_until=None,
                challenge_jti_hash=None,
            )
        )
    else:
        updated_hashes = consume_recovery_code(payload.code, record.recovery_code_hashes)
        if updated_hashes is None:
            _register_failed_mfa_attempt(db, record)
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == user.id,
                UserMFA.is_enabled == True,
                UserMFA.challenge_jti_hash == hash_challenge_id(ticket_data["jti"]),
                UserMFA.recovery_code_hashes == record.recovery_code_hashes,
            )
            .values(
                recovery_code_hashes=updated_hashes,
                failed_attempts=0,
                locked_until=None,
                challenge_jti_hash=None,
            )
        )

    # The conditional UPDATE makes both the one-time challenge and its
    # TOTP timecode/recovery code single-use, including across API workers.
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="This verification code or MFA session was already used.")
    db.commit()
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="The user account has no valid role.")
    return TokenResponse(access_token=create_access_token(str(user.id), role.name), expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=_user_response(user, role))


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserResponse:
    role = db.get(Role, current_user.role_id)
    return _user_response(current_user, role) if role else UserResponse(id=current_user.id, full_name=current_user.full_name, email=current_user.email, role="Unknown", is_active=current_user.is_active)
