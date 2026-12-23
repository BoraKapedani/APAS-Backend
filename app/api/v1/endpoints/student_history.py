from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import StudentAcademicYear
from app.models.entities import AcademicDirector, AcademicYear, Role, Student, StudyProgram, User

router = APIRouter(prefix="/students", tags=["Student Academic History"])

VALID_STATUSES = {"ACTIVE", "REPEATING", "INTERRUPTED", "GRADUATED", "WITHDRAWN"}


class StudentAcademicYearCreate(BaseModel):
    student_id: int = Field(gt=0)
    academic_year_id: int = Field(gt=0)
    program_id: int | None = Field(default=None, gt=0)
    study_year: int = Field(ge=1, le=8)
    status: str = "ACTIVE"


def _director_department_id(db: Session, user: User) -> int:
    director = db.scalar(select(AcademicDirector).where(AcademicDirector.user_id == user.id))
    if director is None:
        raise HTTPException(status_code=404, detail="Academic director profile not found.")
    return director.department_id


def _is_academic_director(db: Session, user: User) -> bool:
    role = db.get(Role, user.role_id)
    return role is not None and role.name == "AcademicDirector"


@router.get("/academic-groups")
def list_academic_groups(
    academic_year_id: int | None = Query(default=None, gt=0),
    program_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    query = (
        select(
            AcademicYear.id.label("academic_year_id"),
            AcademicYear.label.label("academic_year"),
            AcademicYear.is_current,
            StudyProgram.id.label("program_id"),
            StudyProgram.name.label("program_name"),
            StudyProgram.degree_level,
            StudyProgram.duration_years,
            StudentAcademicYear.study_year,
            StudentAcademicYear.status,
            func.count(StudentAcademicYear.student_id).label("student_count"),
        )
        .join(StudentAcademicYear, StudentAcademicYear.academic_year_id == AcademicYear.id)
        .join(StudyProgram, StudyProgram.id == StudentAcademicYear.program_id)
    )
    if academic_year_id is not None:
        query = query.where(AcademicYear.id == academic_year_id)
    if program_id is not None:
        query = query.where(StudyProgram.id == program_id)
    if _is_academic_director(db, current_user):
        department_id = _director_department_id(db, current_user)
        query = query.where(StudyProgram.department_id == department_id)
    rows = db.execute(
        query.group_by(
            AcademicYear.id, AcademicYear.label, AcademicYear.is_current,
            StudyProgram.id, StudyProgram.name, StudyProgram.degree_level,
            StudyProgram.duration_years, StudentAcademicYear.study_year,
            StudentAcademicYear.status,
        ).order_by(AcademicYear.label, StudyProgram.name, StudentAcademicYear.study_year, StudentAcademicYear.status)
    ).mappings().all()
    return [dict(row) for row in rows]


@router.get("/{student_id}/academic-history")
def get_student_academic_history(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    rows = db.execute(
        select(
            StudentAcademicYear.id,
            AcademicYear.id.label("academic_year_id"),
            AcademicYear.label.label("academic_year"),
            StudyProgram.id.label("program_id"),
            StudyProgram.name.label("program_name"),
            StudyProgram.degree_level,
            StudentAcademicYear.study_year,
            StudentAcademicYear.status,
        )
        .join(AcademicYear, AcademicYear.id == StudentAcademicYear.academic_year_id)
        .join(StudyProgram, StudyProgram.id == StudentAcademicYear.program_id)
        .where(StudentAcademicYear.student_id == student_id)
        .order_by(AcademicYear.label)
    ).mappings().all()
    if _is_academic_director(db, current_user):
        department_id = _director_department_id(db, current_user)
        if db.scalar(select(StudyProgram.id).where(StudyProgram.id == student.program_id, StudyProgram.department_id == department_id)) is None:
            raise HTTPException(status_code=403, detail="You can view students only within your department.")
    return [dict(row) for row in rows]


@router.post("/academic-history", status_code=status.HTTP_201_CREATED)
def create_student_academic_year(
    payload: StudentAcademicYearCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    student = db.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    academic_year = db.get(AcademicYear, payload.academic_year_id)
    if academic_year is None:
        raise HTTPException(status_code=404, detail="Academic year not found.")
    program_id = payload.program_id or student.program_id
    program = db.get(StudyProgram, program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study program not found.")
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail="Invalid academic status.")
    if program.duration_years is not None and payload.study_year > program.duration_years:
        raise HTTPException(status_code=422, detail="Study year exceeds the configured duration of this program.")
    try:
        start_year = int(academic_year.label[:4])
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Academic year label must begin with its starting calendar year.")
    if start_year < student.enrollment_year:
        raise HTTPException(status_code=422, detail="Academic year cannot be earlier than the student's enrollment year.")
    if db.scalar(select(StudentAcademicYear.id).where(
        StudentAcademicYear.student_id == student.id,
        StudentAcademicYear.academic_year_id == academic_year.id,
    )):
        raise HTTPException(status_code=409, detail="Student already has a record for this academic year.")
    if db.scalar(select(AcademicDirector.id).where(AcademicDirector.user_id == current_user.id)) is not None:
        department_id = _director_department_id(db, current_user)
        if program.department_id != department_id:
            raise HTTPException(status_code=403, detail="You can manage students only within your department.")
    record = StudentAcademicYear(
        student_id=student.id,
        academic_year_id=academic_year.id,
        program_id=program.id,
        study_year=payload.study_year,
        status=payload.status,
    )
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Student academic-year record already exists.")
    return {
        "id": record.id,
        "student_id": record.student_id,
        "academic_year_id": record.academic_year_id,
        "program_id": record.program_id,
        "study_year": record.study_year,
        "status": record.status,
    }
