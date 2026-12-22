import hashlib

from app.core.config import settings


def login_bucket_hashes(email: str, client_ip: str) -> tuple[str, str]:
    """Return privacy-preserving hashes for account-wide and account/IP limits."""
    normalized_email = email.strip().lower()
    normalized_ip = (client_ip or "unknown").strip().lower()
    email_hash = hashlib.sha256(f"apas-login-email:{normalized_email}".encode("utf-8")).hexdigest()
    pair_hash = hashlib.sha256(
        f"apas-login-pair:{normalized_email}\0{normalized_ip}".encode("utf-8")
    ).hexdigest()
    return email_hash, pair_hash


def login_rate_limit_exceeded(email_attempts: int, pair_attempts: int) -> bool:
    return (
        email_attempts >= settings.LOGIN_RATE_LIMIT_MAX_EMAIL
        or pair_attempts >= settings.LOGIN_RATE_LIMIT_MAX_PAIR
    )
