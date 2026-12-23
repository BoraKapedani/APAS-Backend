import csv
import io
import json
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.core.config import settings
from app.core.security import create_account_activation_token, get_password_hash, hash_token_identifier
from app.services.email import send_activation_email
from app.db.session import get_db
from app.models.auth import AccountActivationToken, SecurityAuditLog
from app.models.entities import Department, Professor, Role, Student, StudyProgram, User
from app.schemas.users import (
    AccountCreatedResponse,
    ProvisionUserRequest,
    ProvisionedAccountResponse,
    StudentImportAccount,
    StudentImportResponse,
    UserCreate,
    UserResponse,
    UserStatusUpdate,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["Users"])


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _activation_invite(db: Session, user: User) -> str | None:
    now = _now_utc_naive()
    db.execute(
        update(AccountActivationToken)
        .where(
            AccountActivationToken.user_id == user.id,
            AccountActivationToken.used_at.is_(None),
            AccountActivationToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = create_account_activation_token()
    db.add(
        AccountActivationToken(
            user_id=user.id,
            token_hash=hash_token_identifier(raw_token),
            created_at=now,
            expires_at=now + timedelta(hours=settings.ACCOUNT_ACTIVATION_EXPIRE_HOURS),
        )
    )
    separator = "&" if "?" in settings.ACCOUNT_ACTIVATION_FRONTEND_URL else "?"
    return f"{settings.ACCOUNT_ACTIVATION_FRONTEND_URL}{separator}{urlencode({'token': raw_token})}"


def _public_activation_url(url: str | None) -> str | None:
    return url if settings.APP_ENV.strip().lower() == "development" else None


def _deliver_activation_email(user: User, activation_url: str | None) -> bool:
    if settings.APP_ENV.strip().lower() != "production":
        return True
    if not activation_url:
        return False
    try:
        send_activation_email(user.email, user.full_name, activation_url)
        return True
    except Exception:
        # Do not log activation URLs, tokens, credentials, or provider responses.
        return False


def serialize_user(user: User, role: Role) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=role.name,
        is_active=user.is_active,
        must_change_password=bool(getattr(user, "must_change_password", False)),
    )


def _audit_account_event(db: Session, request: Request, admin: User, event_type: str, details: dict) -> None:
    db.add(
        SecurityAuditLog(
            user_id=admin.id,
            event_type=event_type,
            success=True,
            ip_address=request.client.host if request.client else None,
            user_agent=(request.headers.get("user-agent", "")[:512] or None),
            details_json=json.dumps(details, separators=(",", ":")),
            created_at=_now_utc_naive(),
        )
    )


def _new_unusable_password_hash() -> str:
    # The account cannot authenticate before activation; only the invite recipient
    # supplies the real password through the public activation endpoint.
    return get_password_hash(secrets.token_urlsafe(48))


@router.get("", response_model=list[UserResponse])
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
) -> list[UserResponse]:
    rows = db.execute(
        select(User, Role).join(Role, User.role_id == Role.id)
        .order_by(User.id).offset(skip).limit(limit)
    ).all()
    return [serialize_user(user, role) for user, role in rows]


@router.post("", response_model=AccountCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
) -> AccountCreatedResponse:
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if role is None:
        raise HTTPException(status_code=400, detail="The specified role does not exist.")
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=_new_unusable_password_hash(),
        role_id=role.id,
        is_active=False,
        must_change_password=True,
    )
    try:
        db.add(user)
        db.flush()
        activation_url = _activation_invite(db, user)
        _audit_account_event(db, request, admin, "account_created", {"role": role.name, "user_id": user.id})
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    delivered = _deliver_activation_email(user, activation_url)
    return AccountCreatedResponse(
        id=user.id, full_name=user.full_name, email=user.email, role=role.name,
        is_active=False, activation_url=_public_activation_url(activation_url),
        message=("Account created. Activation email sent." if delivered and settings.APP_ENV.strip().lower() == "production" else "Account created. The user must activate it before signing in." if settings.APP_ENV.strip().lower() != "production" else "Account created, but the activation email could not be sent. Use Resend activation invite after checking SMTP settings."),
    )


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db), _admin: User = Depends(require_roles("Administrator"))) -> UserResponse:
    row = db.execute(select(User, Role).join(Role, User.role_id == Role.id).where(User.id == user_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return serialize_user(*row)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(user_id: int, payload: UserUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_roles("Administrator"))) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    changes = payload.model_dump(exclude_unset=True)
    new_email = changes.get("email")
    if new_email and new_email != user.email:
        duplicate = db.scalar(select(User).where(User.email == new_email, User.id != user_id))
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
    user_id: int, payload: UserStatusUpdate, db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    if payload.is_active and not user.is_active:
        raise HTTPException(status_code=409, detail="Pending accounts must be activated through their single-use activation link.")
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=500, detail="User role could not be loaded.")
    return serialize_user(user, role)


@router.post("/{user_id}/activation-invite", response_model=AccountCreatedResponse)
def resend_activation_invite(
    user_id: int, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
) -> AccountCreatedResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.is_active:
        raise HTTPException(status_code=409, detail="This account is already active.")
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=500, detail="User role could not be loaded.")
    activation_url = _activation_invite(db, user)
    _audit_account_event(db, request, admin, "account_activation_invite_resent", {"user_id": user.id})
    db.commit()
    delivered = _deliver_activation_email(user, activation_url)
    return AccountCreatedResponse(
        id=user.id, full_name=user.full_name, email=user.email, role=role.name,
        is_active=False, activation_url=_public_activation_url(activation_url),
        message=("A new activation email was sent. Previous unused links are revoked." if delivered and settings.APP_ENV.strip().lower() == "production" else "A new activation invite has been generated. Previous unused links are revoked." if settings.APP_ENV.strip().lower() != "production" else "A new invite was generated, but email delivery failed. Check SMTP settings and resend."),
    )


@router.post("/provision", response_model=ProvisionedAccountResponse, status_code=status.HTTP_201_CREATED)
def provision_account(
    payload: ProvisionUserRequest, request: Request, db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
):
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if role is None:
        raise HTTPException(status_code=400, detail="The selected role is not configured.")

    if payload.role_name == "Student":
        if not payload.program_id or not payload.student_number or not payload.enrollment_year:
            raise HTTPException(status_code=422, detail="Student accounts require program_id, student_number and enrollment_year.")
        if db.get(StudyProgram, payload.program_id) is None:
            raise HTTPException(status_code=404, detail="Study program not found.")
        if db.scalar(select(Student).where(Student.student_number == payload.student_number)):
            raise HTTPException(status_code=409, detail="This student number is already registered.")
    else:
        if not payload.department_id:
            raise HTTPException(status_code=422, detail="Professor accounts require department_id.")
        if db.get(Department, payload.department_id) is None:
            raise HTTPException(status_code=404, detail="Department not found.")

    user = User(
        full_name=payload.full_name, email=payload.email,
        password_hash=_new_unusable_password_hash(), role_id=role.id,
        is_active=False, must_change_password=True,
    )
    try:
        db.add(user)
        db.flush()
        if payload.role_name == "Student":
            db.add(Student(user_id=user.id, program_id=payload.program_id, student_number=payload.student_number, enrollment_year=payload.enrollment_year))
        else:
            db.add(Professor(user_id=user.id, department_id=payload.department_id))
        activation_url = _activation_invite(db, user)
        _audit_account_event(db, request, admin, "account_provisioned", {"role": role.name, "user_id": user.id})
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The account conflicts with an existing email, student number or profile.")
    delivered = _deliver_activation_email(user, activation_url)
    return ProvisionedAccountResponse(
        id=user.id, full_name=user.full_name, email=user.email, role=role.name,
        is_active=False, activation_url=_public_activation_url(activation_url),
        message=("Account created and activation email sent." if delivered and settings.APP_ENV.strip().lower() == "production" else "Account created and awaiting individual activation." if settings.APP_ENV.strip().lower() != "production" else "Account created, but activation email delivery failed. Check SMTP settings and resend."),
    )


@router.post("/import-students", response_model=StudentImportResponse, status_code=status.HTTP_201_CREATED)
async def import_students(
    request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
    admin: User = Depends(require_roles("Administrator")),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV file. Excel files should be saved as CSV UTF-8 first.")
    content = await file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file must not exceed 2 MB.")
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames:
            reader.fieldnames = [name.strip() if name else name for name in reader.fieldnames]
        required = {"full_name", "email", "student_number", "program_id", "enrollment_year"}
        if not reader.fieldnames or not required.issubset({name.strip() for name in reader.fieldnames if name}):
            raise ValueError("CSV headers must be: full_name,email,student_number,program_id,enrollment_year.")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or "Invalid CSV file.")
    if not rows:
        raise HTTPException(status_code=422, detail="The CSV file contains no student rows.")
    if len(rows) > 500:
        raise HTTPException(status_code=413, detail="A maximum of 500 students can be imported per file.")

    normalized, seen_emails, seen_numbers, program_ids = [], set(), set(), set()
    for line_number, row in enumerate(rows, start=2):
        try:
            full_name = (row.get("full_name") or "").strip()
            email = (row.get("email") or "").strip().lower()
            student_number = (row.get("student_number") or "").strip()
            program_id = int(row.get("program_id") or "")
            enrollment_year = int(row.get("enrollment_year") or "")
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"Invalid numeric value on CSV line {line_number}.")
        if len(full_name) < 2 or len(full_name) > 120 or "@" not in email or not student_number:
            raise HTTPException(status_code=422, detail=f"Missing or invalid student data on CSV line {line_number}.")
        if not 1900 <= enrollment_year <= 2100 or len(student_number) > 30:
            raise HTTPException(status_code=422, detail=f"Invalid student number or enrollment year on CSV line {line_number}.")
        if email in seen_emails or student_number in seen_numbers:
            raise HTTPException(status_code=409, detail=f"Duplicate email or student number inside the CSV (line {line_number}).")
        seen_emails.add(email)
        seen_numbers.add(student_number)
        program_ids.add(program_id)
        normalized.append((full_name, email, student_number, program_id, enrollment_year))

    existing_emails = set(db.scalars(select(User.email).where(User.email.in_(seen_emails))).all())
    existing_numbers = set(db.scalars(select(Student.student_number).where(Student.student_number.in_(seen_numbers))).all())
    if existing_emails or existing_numbers:
        raise HTTPException(status_code=409, detail="Some emails or student numbers already exist. No accounts were imported.")
    valid_programs = set(db.scalars(select(StudyProgram.id).where(StudyProgram.id.in_(program_ids))).all())
    if valid_programs != program_ids:
        raise HTTPException(status_code=422, detail="One or more study program IDs do not exist.")
    student_role = db.scalar(select(Role).where(Role.name == "Student"))
    if student_role is None:
        raise HTTPException(status_code=400, detail="Student role is not configured.")

    created_accounts = []
    pending_email_invites: list[tuple[User, str]] = []
    try:
        for full_name, email, student_number, program_id, enrollment_year in normalized:
            user = User(
                full_name=full_name, email=email,
                password_hash=_new_unusable_password_hash(), role_id=student_role.id,
                is_active=False, must_change_password=True,
            )
            db.add(user)
            db.flush()
            db.add(Student(user_id=user.id, program_id=program_id, student_number=student_number, enrollment_year=enrollment_year))
            activation_url = _activation_invite(db, user)
            pending_email_invites.append((user, activation_url))
            created_accounts.append(StudentImportAccount(
                id=user.id, full_name=full_name, email=email,
                student_number=student_number, is_active=False,
                activation_url=_public_activation_url(activation_url),
            ))
        _audit_account_event(db, request, admin, "students_bulk_imported", {"count": len(created_accounts)})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The import conflicted with existing data. No students were imported.")
    delivery_failures = sum(not _deliver_activation_email(user, url) for user, url in pending_email_invites)
    return StudentImportResponse(
        imported=len(created_accounts), accounts=created_accounts,
        message=(f"{len(created_accounts)} students imported; {delivery_failures} activation emails failed." if settings.APP_ENV.strip().lower() == "production" else "Student accounts were imported and are awaiting individual activation."),
    )
