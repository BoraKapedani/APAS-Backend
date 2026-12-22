from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import UserMFA
from app.models.entities import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired authentication credentials.", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")
        if not subject:
            raise credentials_error
        user_id = int(subject)
    except (JWTError, ValueError, TypeError):
        raise credentials_error
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise credentials_error

    # Enforce mandatory MFA at the API boundary too. This prevents old
    # access tokens or stale role changes from bypassing the login MFA flow.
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
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to access this resource.")
        return current_user
    return role_checker
