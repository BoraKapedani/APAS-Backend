from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.core.security import get_password_hash
from app.db.session import get_db
from app.models.entities import Role, User
from app.schemas.users import UserCreate, UserResponse, UserStatusUpdate, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])


def serialize_user(user: User, role: Role) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=role.name,
        is_active=user.is_active,
    )


@router.get("", response_model=list[UserResponse])
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
) -> list[UserResponse]:
    rows = db.execute(
        select(User, Role)
        .join(Role, User.role_id == Role.id)
        .order_by(User.id)
        .offset(skip)
        .limit(limit)
    ).all()
    return [serialize_user(user, role) for user, role in rows]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
) -> UserResponse:
    existing_user = db.scalar(select(User).where(User.email == payload.email))
    if existing_user:
        raise HTTPException(status_code=409, detail="A user with this email already exists.")

    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if role is None:
        raise HTTPException(status_code=400, detail="The specified role does not exist.")

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=get_password_hash(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    db.refresh(user)
    return serialize_user(user, role)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
) -> UserResponse:
    row = db.execute(
        select(User, Role)
        .join(Role, User.role_id == Role.id)
        .where(User.id == user_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="User not found.")
    user, role = row
    return serialize_user(user, role)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    changes = payload.model_dump(exclude_unset=True)
    new_email = changes.get("email")
    if new_email and new_email != user.email:
        duplicate = db.scalar(
            select(User).where(User.email == new_email, User.id != user_id)
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="A user with this email already exists.")

    for field, value in changes.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=500, detail="User role could not be loaded.")
    return serialize_user(user, role)


@router.patch("/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")

    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=500, detail="User role could not be loaded.")
    return serialize_user(user, role)
