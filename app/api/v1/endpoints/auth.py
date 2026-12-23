import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.mfa import (
    _fernet, consume_recovery_code, create_recovery_codes, decrypt_totp_secret,
    encrypt_totp_secret, hash_challenge_id, new_totp_secret,
    provisioning_qr_data_uri, provisioning_uri, verify_totp,
)
from app.core.rate_limit import login_bucket_hashes, login_rate_limit_exceeded
from app.core.security import (
    create_access_token_with_jti, create_mfa_challenge_token,
    decode_access_token, decode_mfa_challenge_token, get_password_hash,
    hash_token_identifier, verify_password,
)
from app.db.session import get_db
from app.models.auth import LoginAttempt, SecurityAuditLog, UserMFA, UserSession
from app.models.entities import Role, User
from app.schemas.auth import (
    ChangePasswordRequest,
    AuditEventResponse, LogoutResponse, MFAOptionalDisableRequest,
    MFAOptionalEnableRequest, MFAOptionalEnableResponse, MFAOptionalSetupRequest,
    MFASetupRequest, MFASetupResponse, MFAStatusResponse, MFAVerifyRequest,
    SessionResponse, TokenResponse, UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
OPTIONAL_MFA_ROLES = {"Student", "Professor"}


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _request_context(request: Request) -> tuple[str | None, str | None]:
    # Do not trust arbitrary X-Forwarded-For headers. Configure trusted proxies
    # at the deployment boundary before using proxy-provided client addresses.
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")[:512] or None
    return ip_address, user_agent


def _audit(
    db: Session,
    request: Request,
    event_type: str,
    success: bool,
    user_id: int | None = None,
    details: dict | None = None,
) -> None:
    ip_address, user_agent = _request_context(request)
    db.add(
        SecurityAuditLog(
            user_id=user_id,
            event_type=event_type,
            success=success,
            ip_address=ip_address,
            user_agent=user_agent,
            details_json=json.dumps(details, separators=(",", ":")) if details else None,
            created_at=_now_utc_naive(),
        )
    )


def _user_response(user: User, role: Role) -> UserResponse:
    return UserResponse(id=user.id, full_name=user.full_name, email=user.email, role=role.name, is_active=user.is_active, must_change_password=bool(getattr(user, "must_change_password", False)))


def _get_or_create_mfa(db: Session, user_id: int) -> UserMFA:
    record = db.get(UserMFA, user_id)
    if record is None:
        record = UserMFA(user_id=user_id)
        db.add(record)
        db.flush()
    return record


def _issue_challenge(
    db: Session, record: UserMFA, user: User, purpose: str, request: Request
) -> TokenResponse:
    ticket, challenge_id = create_mfa_challenge_token(str(user.id), purpose)
    record.challenge_jti_hash = hash_challenge_id(challenge_id)
    _audit(db, request, "mfa_challenge_issued", True, user.id, {"purpose": purpose})
    db.commit()
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="The user account has no valid role.")
    return TokenResponse(
        user=_user_response(user, role),
        mfa_required=purpose == "mfa_login",
        mfa_setup_required=purpose == "mfa_setup",
        mfa_ticket=ticket,
    )


def _verify_challenge_ticket(db: Session, ticket: str, purpose: str):
    try:
        payload = decode_mfa_challenge_token(ticket)
        if payload["purpose"] != purpose:
            raise JWTError("Unexpected MFA challenge purpose.")
        user_id = int(payload["sub"])
    except (JWTError, ValueError, TypeError, KeyError):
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


def _check_mfa_lock(db: Session, record: UserMFA, user: User, request: Request) -> None:
    now = _now_utc_naive()
    if record.locked_until and record.locked_until > now:
        seconds = max(1, int((record.locked_until - now).total_seconds()))
        _audit(db, request, "mfa_rate_limited", False, user.id)
        db.commit()
        raise HTTPException(status_code=429, detail=f"Too many incorrect verification codes. Try again in {seconds} seconds.")
    if record.locked_until and record.locked_until <= now:
        record.locked_until = None
        record.failed_attempts = 0


def _register_failed_mfa_attempt(db: Session, record: UserMFA, user: User, request: Request) -> None:
    record.failed_attempts = (record.failed_attempts or 0) + 1
    if record.failed_attempts >= settings.MFA_MAX_FAILED_CODES:
        record.locked_until = _now_utc_naive() + timedelta(minutes=settings.MFA_LOCK_MINUTES)
    _audit(db, request, "mfa_verification_failed", False, user.id)
    db.commit()
    if record.locked_until:
        raise HTTPException(status_code=429, detail=f"Too many failed verification codes. Try again in {settings.MFA_LOCK_MINUTES} minutes.")
    raise HTTPException(status_code=401, detail="The verification code is incorrect or has expired.")


def _create_login_response(
    db: Session,
    user: User,
    role: Role,
    request: Request,
    auth_method: str,
    recovery_codes: list[str] | None = None,
) -> TokenResponse:
    token, token_id, expires_at = create_access_token_with_jti(str(user.id), role.name)
    now = _now_utc_naive()
    session_retention_cutoff = now - timedelta(days=7)
    db.execute(
        delete(UserSession).where(
            or_(
                UserSession.expires_at < session_retention_cutoff,
                UserSession.revoked_at < session_retention_cutoff,
            )
        )
    )
    ip_address, user_agent = _request_context(request)
    db.add(
        UserSession(
            session_id=secrets.token_urlsafe(24),
            token_jti_hash=hash_token_identifier(token_id),
            user_id=user.id,
            created_at=now,
            expires_at=expires_at.astimezone(timezone.utc).replace(tzinfo=None),
            ip_address=ip_address,
            user_agent=user_agent,
        )
    )
    _audit(db, request, "login_success", True, user.id, {"method": auth_method})
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_response(user, role),
        recovery_codes=recovery_codes,
    )


def _login_rate_limits(db: Session, email: str, ip_address: str | None, now: datetime) -> tuple[str, str, int, int]:
    email_hash, pair_hash = login_bucket_hashes(email, ip_address or "unknown")
    cutoff = now - timedelta(minutes=settings.LOGIN_RATE_LIMIT_WINDOW_MINUTES)
    email_attempts = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.bucket_type == "email",
            LoginAttempt.bucket_hash == email_hash,
            LoginAttempt.attempted_at >= cutoff,
        )
    ) or 0
    pair_attempts = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.bucket_type == "pair",
            LoginAttempt.bucket_hash == pair_hash,
            LoginAttempt.attempted_at >= cutoff,
        )
    ) or 0
    return email_hash, pair_hash, int(email_attempts), int(pair_attempts)


def _record_failed_login(
    db: Session, email_hash: str, pair_hash: str, request: Request, user_id: int | None
) -> None:
    now = _now_utc_naive()
    db.add_all(
        [
            LoginAttempt(bucket_type="email", bucket_hash=email_hash, attempted_at=now),
            LoginAttempt(bucket_type="pair", bucket_hash=pair_hash, attempted_at=now),
        ]
    )
    _audit(db, request, "login_failed", False, user_id, {"reason": "invalid_credentials"})


def _clear_login_attempts(db: Session, email_hash: str, pair_hash: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.bucket_hash.in_([email_hash, pair_hash])))


@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = form_data.username.strip().lower()
    now = _now_utc_naive()
    retention_cutoff = now - timedelta(hours=settings.LOGIN_RATE_LIMIT_RETENTION_HOURS)
    db.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < retention_cutoff))

    ip_address, _ = _request_context(request)
    email_hash, pair_hash, email_attempts, pair_attempts = _login_rate_limits(db, email, ip_address, now)
    user = db.scalar(select(User).where(User.email == email))

    if login_rate_limit_exceeded(email_attempts, pair_attempts):
        _audit(db, request, "login_rate_limited", False, user.id if user else None)
        db.commit()
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Please try again later.")

    if user is None or not user.is_active or not verify_password(form_data.password, user.password_hash):
        _record_failed_login(db, email_hash, pair_hash, request, user.id if user else None)
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    _clear_login_attempts(db, email_hash, pair_hash)
    role = db.get(Role, user.role_id)
    if role is None:
        _audit(db, request, "login_blocked", False, user.id, {"reason": "invalid_role"})
        db.commit()
        raise HTTPException(status_code=403, detail="The user account has no valid role.")

    record = db.get(UserMFA, user.id)
    if record and record.is_enabled:
        try:
            _fernet()
        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="MFA encryption is not configured on the server.") from exc
        return _issue_challenge(db, record, user, "mfa_login", request)
    if role.name in settings.mfa_required_roles:
        try:
            _fernet()
        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="MFA is required for this role, but the server MFA encryption key is not configured.") from exc
        record = _get_or_create_mfa(db, user.id)
        return _issue_challenge(db, record, user, "mfa_setup", request)

    return _create_login_response(db, user, role, request, "password")


@router.post("/mfa/setup", response_model=MFASetupResponse)
def setup_mfa(
    payload: MFASetupRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user, record = _verify_challenge_ticket(db, payload.mfa_ticket, "mfa_setup")
    role = db.get(Role, user.role_id)
    if role is None or role.name not in settings.mfa_required_roles:
        raise HTTPException(status_code=403, detail="MFA setup is not required for this account.")

    # Apply the same lockout policy to setup-secret regeneration as verification.
    # Expired locks are cleared here; active locks cannot be bypassed by requesting
    # another QR code or replacing the pending authenticator secret.
    _check_mfa_lock(db, record, user, request)

    try:
        _fernet()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    secret = new_totp_secret()
    record.pending_secret_encrypted = encrypt_totp_secret(secret)
    _audit(db, request, "mfa_setup_started", True, user.id)
    db.commit()
    uri = provisioning_uri(secret, user.email)
    return MFASetupResponse(
        issuer=settings.MFA_ISSUER,
        account=user.email,
        manual_secret=secret,
        qr_code_data_uri=provisioning_qr_data_uri(uri),
        message="Scan the QR code with an authenticator app, then enter its current six-digit code.",
    )


@router.post("/mfa/verify", response_model=TokenResponse)
def verify_mfa(payload: MFAVerifyRequest, request: Request, db: Session = Depends(get_db)):
    try:
        ticket_data = decode_mfa_challenge_token(payload.mfa_ticket)
        purpose = ticket_data["purpose"]
    except (JWTError, KeyError):
        raise HTTPException(status_code=401, detail="MFA session expired. Sign in again.")
    user, record = _verify_challenge_ticket(db, payload.mfa_ticket, purpose)
    _check_mfa_lock(db, record, user, request)

    if purpose == "mfa_setup":
        if not record.pending_secret_encrypted:
            raise HTTPException(status_code=409, detail="Start MFA setup again.")
        try:
            secret = decrypt_totp_secret(record.pending_secret_encrypted)
        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(
                status_code=503,
                detail="Pending MFA setup data cannot be decrypted with the configured server key. Restart MFA setup after an authorized recovery.",
            ) from exc
        timecode = verify_totp(secret, payload.code)
        if timecode is None:
            _register_failed_mfa_attempt(db, record, user, request)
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
        _audit(db, request, "mfa_enabled", True, user.id)
        db.flush()
        return _create_login_response(db, user, role, request, "password+mfa-enrollment", recovery_codes)

    if purpose != "mfa_login" or not record.is_enabled or not record.secret_encrypted:
        raise HTTPException(status_code=409, detail="MFA is not enabled for this account.")
    try:
        secret = decrypt_totp_secret(record.secret_encrypted)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="MFA data cannot be decrypted with the configured server key. Restore the original MFA_ENCRYPTION_KEY or perform an authorized MFA recovery.",
        ) from exc
    timecode = verify_totp(secret, payload.code)
    if timecode is not None:
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == user.id,
                UserMFA.is_enabled == True,
                UserMFA.challenge_jti_hash == hash_challenge_id(ticket_data["jti"]),
                or_(UserMFA.last_used_timecode.is_(None), UserMFA.last_used_timecode < timecode),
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
            _register_failed_mfa_attempt(db, record, user, request)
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
    return _create_login_response(db, user, role, request, "password+mfa")


def _require_optional_mfa_role(db: Session, user: User) -> Role:
    role = db.get(Role, user.role_id)
    if role is None or role.name not in OPTIONAL_MFA_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Optional MFA settings are available only to students and professors.",
        )
    return role


def _recovery_codes_remaining(record: UserMFA | None) -> int:
    if record is None:
        return 0
    try:
        hashes = json.loads(record.recovery_code_hashes or "[]")
    except (TypeError, json.JSONDecodeError):
        return 0
    return sum(1 for value in hashes if isinstance(value, str))


@router.get("/mfa/status", response_model=MFAStatusResponse)
def get_optional_mfa_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MFAStatusResponse:
    role = _require_optional_mfa_role(db, current_user)
    record = db.get(UserMFA, current_user.id)
    return MFAStatusResponse(
        enabled=bool(record and record.is_enabled),
        role=role.name,
        required=False,
        recovery_codes_remaining=_recovery_codes_remaining(record),
    )


@router.post("/mfa/optional/setup", response_model=MFASetupResponse)
def setup_optional_mfa(
    payload: MFAOptionalSetupRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MFASetupResponse:
    _require_optional_mfa_role(db, current_user)
    record = _get_or_create_mfa(db, current_user.id)
    _check_mfa_lock(db, record, current_user, request)

    if record.is_enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled for this account.")
    if not verify_password(payload.password, current_user.password_hash):
        _register_failed_mfa_attempt(db, record, current_user, request)

    try:
        _fernet()
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    secret = new_totp_secret()
    record.pending_secret_encrypted = encrypt_totp_secret(secret)
    record.challenge_jti_hash = None
    record.failed_attempts = 0
    record.locked_until = None
    _audit(db, request, "mfa_optional_setup_started", True, current_user.id)
    db.commit()

    uri = provisioning_uri(secret, current_user.email)
    return MFASetupResponse(
        issuer=settings.MFA_ISSUER,
        account=current_user.email,
        manual_secret=secret,
        qr_code_data_uri=provisioning_qr_data_uri(uri),
        message="Scan the QR code with an authenticator app, then enter its current six-digit code to enable MFA.",
    )


@router.post("/mfa/optional/enable", response_model=MFAOptionalEnableResponse)
def enable_optional_mfa(
    payload: MFAOptionalEnableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MFAOptionalEnableResponse:
    _require_optional_mfa_role(db, current_user)
    record = db.get(UserMFA, current_user.id)
    if record is None or record.is_enabled or not record.pending_secret_encrypted:
        raise HTTPException(status_code=409, detail="Start MFA setup before enabling it.")

    _check_mfa_lock(db, record, current_user, request)
    if not verify_password(payload.password, current_user.password_hash):
        _register_failed_mfa_attempt(db, record, current_user, request)

    try:
        secret = decrypt_totp_secret(record.pending_secret_encrypted)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Pending MFA setup data cannot be decrypted with the configured server key. Restart MFA setup after an authorized recovery.",
        ) from exc
    timecode = verify_totp(secret, payload.code)
    if timecode is None:
        _register_failed_mfa_attempt(db, record, current_user, request)

    recovery_codes, recovery_hashes = create_recovery_codes()
    result = db.execute(
        update(UserMFA)
        .where(
            UserMFA.user_id == current_user.id,
            UserMFA.is_enabled == False,
            UserMFA.pending_secret_encrypted == record.pending_secret_encrypted,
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
        raise HTTPException(status_code=409, detail="MFA setup changed or was already completed. Start setup again.")

    _audit(db, request, "mfa_enabled", True, current_user.id, {"method": "self_service"})
    db.commit()
    return MFAOptionalEnableResponse(
        enabled=True,
        recovery_codes=recovery_codes,
        message="MFA is enabled. Save these recovery codes somewhere safe; each code can be used only once.",
    )


@router.post("/mfa/optional/disable", response_model=LogoutResponse)
def disable_optional_mfa(
    payload: MFAOptionalDisableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    _require_optional_mfa_role(db, current_user)
    record = db.get(UserMFA, current_user.id)
    if record is None or not record.is_enabled or not record.secret_encrypted:
        raise HTTPException(status_code=409, detail="MFA is not enabled for this account.")

    _check_mfa_lock(db, record, current_user, request)
    if not verify_password(payload.password, current_user.password_hash):
        _register_failed_mfa_attempt(db, record, current_user, request)

    try:
        secret = decrypt_totp_secret(record.secret_encrypted)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="MFA data cannot be decrypted with the configured server key. Restore the original MFA_ENCRYPTION_KEY or perform an authorized MFA recovery.",
        ) from exc
    timecode = verify_totp(secret, payload.code)
    if timecode is not None:
        if record.last_used_timecode is not None and timecode <= record.last_used_timecode:
            _register_failed_mfa_attempt(db, record, current_user, request)
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == current_user.id,
                UserMFA.is_enabled == True,
                UserMFA.secret_encrypted == record.secret_encrypted,
                or_(UserMFA.last_used_timecode.is_(None), UserMFA.last_used_timecode < timecode),
            )
            .values(
                secret_encrypted=None,
                pending_secret_encrypted=None,
                is_enabled=False,
                last_used_timecode=None,
                recovery_code_hashes="[]",
                failed_attempts=0,
                locked_until=None,
                challenge_jti_hash=None,
            )
        )
    else:
        updated_hashes = consume_recovery_code(payload.code, record.recovery_code_hashes)
        if updated_hashes is None:
            _register_failed_mfa_attempt(db, record, current_user, request)
        result = db.execute(
            update(UserMFA)
            .where(
                UserMFA.user_id == current_user.id,
                UserMFA.is_enabled == True,
                UserMFA.secret_encrypted == record.secret_encrypted,
                UserMFA.recovery_code_hashes == record.recovery_code_hashes,
            )
            .values(
                secret_encrypted=None,
                pending_secret_encrypted=None,
                is_enabled=False,
                last_used_timecode=None,
                recovery_code_hashes="[]",
                failed_attempts=0,
                locked_until=None,
                challenge_jti_hash=None,
            )
        )

    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="MFA settings changed. Refresh the page and try again.")

    _audit(db, request, "mfa_disabled", True, current_user.id, {"method": "self_service"})
    db.commit()
    return LogoutResponse(message="MFA has been disabled for this account.")


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserResponse:
    role = db.get(Role, current_user.role_id)
    return _user_response(current_user, role) if role else UserResponse(
        id=current_user.id, full_name=current_user.full_name, email=current_user.email,
        role="Unknown", is_active=current_user.is_active,
    )


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = decode_access_token(token)
    current_jti_hash = hash_token_identifier(payload["jti"])
    sessions = db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > _now_utc_naive(),
        )
        .order_by(UserSession.created_at.desc())
        .limit(50)
    ).all()
    return [
        SessionResponse(
            session_id=item.session_id,
            created_at=item.created_at,
            expires_at=item.expires_at,
            revoked_at=item.revoked_at,
            ip_address=item.ip_address,
            user_agent=item.user_agent,
            is_current=hmac.compare_digest(item.token_jti_hash, current_jti_hash),
        )
        for item in sessions
    ]


@router.delete("/sessions/{session_id}", response_model=LogoutResponse)
def revoke_session(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = _now_utc_naive()
    target_session = db.scalar(
        select(UserSession).where(
            UserSession.session_id == session_id,
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
        )
    )
    result = db.execute(
        update(UserSession)
        .where(
            UserSession.session_id == session_id,
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=404, detail="Active session not found.")
    _audit(
        db, request, "session_revoked", True, current_user.id,
        {"revoked_session_id": session_id, "target_ip": target_session.ip_address if target_session else None},
    )
    db.commit()
    return LogoutResponse(message="Session revoked successfully.")


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = decode_access_token(token)
    current_hash = hash_token_identifier(payload["jti"])
    current_session = db.scalar(
        select(UserSession).where(
            UserSession.user_id == current_user.id,
            UserSession.token_jti_hash == current_hash,
            UserSession.revoked_at.is_(None),
        )
    )
    result = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.token_jti_hash == current_hash,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=_now_utc_naive())
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Session is already revoked or expired.")
    _audit(
        db, request, "logout", True, current_user.id,
        {"session_id": current_session.session_id if current_session else None},
    )
    db.commit()
    return LogoutResponse(message="Logged out successfully.")


@router.get("/audit-events", response_model=list[AuditEventResponse])
def list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    event_type: str | None = Query(default=None, min_length=1, max_length=80),
    success: bool | None = Query(default=None),
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    statement = select(SecurityAuditLog, User).outerjoin(
        User, User.id == SecurityAuditLog.user_id
    )
    if event_type:
        statement = statement.where(SecurityAuditLog.event_type == event_type)
    if success is not None:
        statement = statement.where(SecurityAuditLog.success == success)
    rows = db.execute(
        statement.order_by(SecurityAuditLog.created_at.desc()).limit(limit)
    ).all()
    return [
        AuditEventResponse(
            id=event.id,
            user_id=event.user_id,
            user_name=user.full_name if user else None,
            user_email=user.email if user else None,
            event_type=event.event_type,
            success=event.success,
            ip_address=event.ip_address,
            user_agent=event.user_agent,
            details_json=event.details_json,
            created_at=event.created_at,
        )
        for event, user in rows
    ]



@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        _audit(db, request, "password_change_failed", False, current_user.id, {"reason": "invalid_current_password"})
        db.commit()
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(status_code=422, detail="Choose a password different from the temporary password.")

    current_user.password_hash = get_password_hash(payload.new_password)
    current_user.must_change_password = False

    token_payload = decode_access_token(token)
    current_token_hash = hash_token_identifier(token_payload["jti"])
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.token_jti_hash != current_token_hash,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=_now_utc_naive())
    )
    _audit(db, request, "password_changed", True, current_user.id, {"first_login": True})
    db.commit()
    return {"message": "Password changed successfully. You can now use APAS."}
