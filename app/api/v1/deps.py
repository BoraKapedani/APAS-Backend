from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token, hash_token_identifier
from app.db.session import get_db
from app.models.auth import UserMFA, UserSession
from app.models.entities import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_current_user(request: Request, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid, expired or revoked authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")
        token_id = payload.get("jti")
        if not subject or not token_id:
            raise credentials_error
        user_id = int(subject)
    except (JWTError, ValueError, TypeError):
        raise credentials_error

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise credentials_error

    session = db.scalar(
        select(UserSession).where(
            UserSession.user_id == user_id,
            UserSession.token_jti_hash == hash_token_identifier(token_id),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > _now_utc_naive(),
        )
    )
    if session is None:
        raise credentials_error

    # Newly provisioned accounts may only inspect their identity, change their
    # password, or log out until the temporary password has been replaced.
    if user.must_change_password:
        allowed_paths = {
            f"{settings.API_V1_PREFIX}/auth/me",
            f"{settings.API_V1_PREFIX}/auth/change-password",
            f"{settings.API_V1_PREFIX}/auth/logout",
        }
        if request.url.path not in allowed_paths:
            raise HTTPException(
                status_code=403,
                detail="You must change your temporary password before using APAS.",
            )

    # Enforce mandatory MFA at the API boundary too. This prevents stale role
    # changes or an un-enrolled account from bypassing the MFA login flow.
    role = db.get(Role, user.role_id)
    if role is None:
        raise credentials_error
    if role.name in settings.mfa_required_roles:
        mfa_record = db.get(UserMFA, user.id)
        if mfa_record is None or not mfa_record.is_enabled:
            raise credentials_error
    return user


def require_roles(*allowed_roles: str):
    def role_checker(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        role = db.scalar(select(Role).where(Role.id == current_user.role_id))
        if role is None or role.name not in allowed_roles:
            raise HTTPException(status_code=403, detail="You do not have permission to access this resource.")
        return current_user
    return role_checker
