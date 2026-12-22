import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_context.hash(password)


def hash_token_identifier(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def create_access_token_with_jti(subject: str, role: str) -> tuple[str, str, datetime]:
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token_id = secrets.token_urlsafe(32)
    payload = {
        "sub": subject,
        "role": role,
        "typ": "access",
        "jti": token_id,
        "iat": issued_at,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, token_id, expires_at


def create_access_token(subject: str, role: str) -> str:
    # Kept as a compatibility helper. New login flows should persist the JTI
    # using create_access_token_with_jti before returning the token.
    token, _, _ = create_access_token_with_jti(subject, role)
    return token


def create_mfa_challenge_token(subject: str, purpose: str) -> tuple[str, str]:
    if purpose not in {"mfa_login", "mfa_setup"}:
        raise ValueError("Unsupported MFA challenge purpose.")
    challenge_id = secrets.token_urlsafe(24)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.MFA_CHALLENGE_EXPIRE_MINUTES)
    payload = {"sub": subject, "typ": "mfa_challenge", "purpose": purpose, "jti": challenge_id, "exp": expires_at}
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, challenge_id


def decode_mfa_challenge_token(token: str) -> dict:
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("typ") != "mfa_challenge":
        raise JWTError("Not an MFA challenge token.")
    if payload.get("purpose") not in {"mfa_login", "mfa_setup"}:
        raise JWTError("Unsupported MFA challenge purpose.")
    if not payload.get("jti") or not payload.get("sub"):
        raise JWTError("Incomplete MFA challenge token.")
    return payload


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("typ", "access") != "access":
        raise JWTError("Not an access token.")
    return payload
