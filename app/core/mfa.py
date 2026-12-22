import base64
import hashlib
import hmac
import io
import json
import secrets

import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from pyotp.exceptions import OTPVerificationError
from qrcode.image.svg import SvgPathImage

from app.core.config import settings


def _fernet() -> Fernet:
    key = settings.MFA_ENCRYPTION_KEY.strip()
    if not key:
        raise RuntimeError("MFA_ENCRYPTION_KEY is missing. Configure it in the backend .env file.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("MFA_ENCRYPTION_KEY must be a valid Fernet key.") from exc


def encrypt_totp_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_totp_secret(encrypted_secret: str) -> str:
    try:
        return _fernet().decrypt(encrypted_secret.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, ValueError) as exc:
        raise RuntimeError("Stored MFA secret cannot be decrypted. Check MFA_ENCRYPTION_KEY.") from exc


def new_totp_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=settings.MFA_ISSUER)


def provisioning_qr_data_uri(uri: str) -> str:
    image = qrcode.make(uri, image_factory=SvgPathImage, box_size=6, border=4)
    buffer = io.BytesIO()
    image.save(buffer)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return "data:image/svg+xml;base64," + encoded


def verify_totp(secret: str, code: str) -> int | None:
    code = code.strip().replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None
    try:
        return pyotp.TOTP(secret).verify_and_get_timecode(code, valid_window=1)
    except (OTPVerificationError, ValueError):
        return None


def create_recovery_codes(count: int = 10) -> tuple[list[str], list[str]]:
    codes = [secrets.token_hex(8).upper() for _ in range(count)]
    hashes = [hashlib.sha256(code.encode("ascii")).hexdigest() for code in codes]
    return codes, hashes


def consume_recovery_code(code: str, stored_hashes_json: str) -> str | None:
    normalized = "".join(code.upper().split()).replace("-", "")
    if len(normalized) != 16:
        return None
    candidate = hashlib.sha256(normalized.encode("ascii", errors="ignore")).hexdigest()
    try:
        hashes = json.loads(stored_hashes_json or "[]")
    except (TypeError, json.JSONDecodeError):
        hashes = []
    matched = next((value for value in hashes if isinstance(value, str) and hmac.compare_digest(value, candidate)), None)
    if matched is None:
        return None
    hashes.remove(matched)
    return json.dumps(hashes, separators=(",", ":"))


def hash_challenge_id(challenge_id: str) -> str:
    return hashlib.sha256(challenge_id.encode("utf-8")).hexdigest()
