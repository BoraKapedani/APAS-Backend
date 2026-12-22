import hashlib
import hmac

from app.core.config import settings


def _fingerprint(value: str) -> str:
    key = settings.JWT_SECRET_KEY.encode("utf-8")
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


def login_bucket_hashes(email: str, client_ip: str) -> tuple[str, str]:
    """Return keyed, privacy-preserving identifiers for login throttling."""
    normalized_email = email.strip().lower()
    normalized_ip = (client_ip or "unknown").strip().lower()
    email_hash = _fingerprint(f"apas-login-email:{normalized_email}")
    pair_hash = _fingerprint(f"apas-login-pair:{normalized_email}\0{normalized_ip}")
    return email_hash, pair_hash


def login_rate_limit_exceeded(email_attempts: int, pair_attempts: int) -> bool:
    return (
        email_attempts >= settings.LOGIN_RATE_LIMIT_MAX_EMAIL
        or pair_attempts >= settings.LOGIN_RATE_LIMIT_MAX_PAIR
    )
