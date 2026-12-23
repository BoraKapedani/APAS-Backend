import csv
import io
import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.core.security import get_password_hash
from app.db.session import get_db
from app.models.auth import SecurityAuditLog
from app.models.entities import Department, Professor, Role, Student, StudyProgram, User
from app.schemas.users import (
    ProvisionUserRequest, ProvisionedAccountResponse, StudentImportAccount,
    StudentImportResponse, UserCreate, UserResponse, UserStatusUpdate, UserUpdate,
)

router = APIRouter(prefix="/users", tags=["Users"])


def serialize_user(user: User, role: Role) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=role.name,
        is_active=user.is_active,
        must_change_password=bool(getattr(user, "must_change_password", False)),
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



def _audit_account_event(db: Session, request: Request, admin: User, event_type: str, details: dict) -> None:
    db.add(SecurityAuditLog(
        user_id=admin.id,
        event_type=event_type,
        success=True,
        ip_address=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent", "")[:512] or None),
        details_json=json.dumps(details, separators=(",", ":")),
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    ))


def _new_temporary_password() -> str:
    # Generated once, returned only in the provisioning response, and never logged.
    return secrets.token_urlsafe(18)


@router.post("/provision", response_model=ProvisionedAccountResponse, status_code=status.HTTP_201_CREATED)
def provision_account(
    payload: ProvisionUserRequest,
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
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

    temporary_password = _new_temporary_password()
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=get_password_hash(temporary_password),
        role_id=role.id,
        is_active=True,
        must_change_password=True,
    )
    try:
        db.add(user)
        db.flush()
        if payload.role_name == "Student":
            db.add(Student(
                user_id=user.id,
                program_id=payload.program_id,
                student_number=payload.student_number,
                enrollment_year=payload.enrollment_year,
            ))
        else:
            db.add(Professor(user_id=user.id, department_id=payload.department_id))
        _audit_account_event(db, request, _admin, "account_provisioned", {"role": role.name, "user_id": user.id})
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The account conflicts with an existing email, student number or profile.")
    return ProvisionedAccountResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=role.name,
        temporary_password=temporary_password,
    )


@router.post("/import-students", response_model=StudentImportResponse, status_code=status.HTTP_201_CREATED)
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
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

    normalized = []
    seen_emails = set()
    seen_numbers = set()
    program_ids = set()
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
    try:
        for full_name, email, student_number, program_id, enrollment_year in normalized:
            temporary_password = _new_temporary_password()
            user = User(
                full_name=full_name,
                email=email,
                password_hash=get_password_hash(temporary_password),
                role_id=student_role.id,
                is_active=True,
                must_change_password=True,
            )
            db.add(user)
            db.flush()
            db.add(Student(
                user_id=user.id,
                program_id=program_id,
                student_number=student_number,
                enrollment_year=enrollment_year,
            ))
            created_accounts.append(StudentImportAccount(
                id=user.id,
                full_name=full_name,
                email=email,
                student_number=student_number,
                temporary_password=temporary_password,
            ))
        _audit_account_event(db, request, _admin, "students_bulk_imported", {"count": len(created_accounts)})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The import conflicted with existing data. No students were imported.")

    return StudentImportResponse(
        imported=len(created_accounts),
        accounts=created_accounts,
        message="Student accounts were created. Temporary passwords are shown only in this response; save the credentials securely.",
    )
