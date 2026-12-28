from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import StudentAcademicRequest
from app.models.entities import Student, User
from app.schemas.academic_requests import (
    AcademicRequestCreate,
    AcademicRequestResponse,
    AcademicRequestStatusUpdate,
)

router = APIRouter(prefix="/academic-requests", tags=["Student Academic Requests"])

ALLOWED_TRANSITIONS = {
    "SUBMITTED": {"IN_REVIEW", "REJECTED"},
    "IN_REVIEW": {"APPROVED", "REJECTED"},
    "APPROVED": {"COMPLETED"},
    "REJECTED": set(),
    "COMPLETED": set(),
}


def _student_for_user(db: Session, user: User) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    return student


def _serialize_request(item: StudentAcademicRequest, student: Student, user: User) -> dict:
    return {
        "id": item.id,
        "student_id": item.student_id,
        "student_name": user.full_name,
        "student_number": student.student_number,
        "request_type": item.request_type,
        "details": item.details,
        "status": item.status,
        "admin_note": item.admin_note,
        "requested_at": item.requested_at.isoformat() if item.requested_at else None,
        "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _request_query():
    return (
        select(StudentAcademicRequest, Student, User)
        .join(Student, Student.id == StudentAcademicRequest.student_id)
        .join(User, User.id == Student.user_id)
    )


@router.get("", response_model=list[AcademicRequestResponse])
def list_academic_requests(
    student_id: int | None = Query(default=None, gt=0),
    request_status: str | None = Query(default=None, alias="status", pattern="^(SUBMITTED|IN_REVIEW|APPROVED|REJECTED|COMPLETED)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student", "Administrator")),
):
    query = _request_query()
    role = db.get(__import__("app.models.entities", fromlist=["Role"]).Role, current_user.role_id)
    if role and role.name == "Student":
        student = _student_for_user(db, current_user)
        query = query.where(StudentAcademicRequest.student_id == student.id)
    elif student_id is not None:
        query = query.where(StudentAcademicRequest.student_id == student_id)
    if request_status:
        query = query.where(StudentAcademicRequest.status == request_status)
    rows = db.execute(query.order_by(StudentAcademicRequest.requested_at.desc())).all()
    return [_serialize_request(item, student, user) for item, student, user in rows]


@router.post("", response_model=AcademicRequestResponse, status_code=status.HTTP_201_CREATED)
def create_academic_request(
    payload: AcademicRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = _student_for_user(db, current_user)
    item = StudentAcademicRequest(
        student_id=student.id,
        request_type=payload.request_type,
        details=payload.details.strip() if payload.details and payload.details.strip() else None,
        status="SUBMITTED",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _serialize_request(item, student, current_user)


@router.patch("/{request_id}/status", response_model=AcademicRequestResponse)
def update_academic_request_status(
    request_id: int,
    payload: AcademicRequestStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    item = db.get(StudentAcademicRequest, request_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Academic request not found.")
    if payload.status not in ALLOWED_TRANSITIONS.get(item.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Invalid request status transition: {item.status} -> {payload.status}.",
        )

    item.status = payload.status
    if "admin_note" in payload.model_fields_set:
        item.admin_note = payload.admin_note.strip() if payload.admin_note and payload.admin_note.strip() else None
    item.reviewed_by_user_id = current_user.id
    item.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(item)

    row = db.execute(
        select(Student, User)
        .join(User, User.id == Student.user_id)
        .where(Student.id == item.student_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    student, user = row
    return _serialize_request(item, student, user)
