import csv
import io
import re
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import StudentAcademicYear, StudentGroup
from app.models.entities import AcademicDirector, AcademicYear, Role, Semester, Student, StudyProgram, User

router = APIRouter(prefix="/students", tags=["Student Academic History"])

VALID_STATUSES = {"ACTIVE", "REPEATING", "INTERRUPTED", "GRADUATED", "WITHDRAWN"}


def parse_academic_year_label(label: str) -> int:
    """Return the starting calendar year for a YYYY-YYYY+1 label."""
    match = re.fullmatch(r"(\d{4})-(\d{4})", label.strip())
    if not match:
        raise ValueError("Academic year must use the YYYY-YYYY format.")
    start_year, end_year = (int(value) for value in match.groups())
    if end_year != start_year + 1:
        raise ValueError("Academic year must cover two consecutive calendar years.")
    return start_year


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


@router.get("/me/academic-history")
def get_my_academic_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    """Return only the authenticated student's own academic-year records."""
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    query = (
        select(
            StudentAcademicYear.id,
            AcademicYear.id.label("academic_year_id"),
            AcademicYear.label.label("academic_year"),
            AcademicYear.is_current,
            StudyProgram.id.label("program_id"),
            StudyProgram.name.label("program_name"),
            StudyProgram.degree_level,
            StudyProgram.duration_years,
            StudentAcademicYear.study_year,
            StudentAcademicYear.status,
            StudentGroup.name.label("group_name"),
        )
        .join(AcademicYear, AcademicYear.id == StudentAcademicYear.academic_year_id)
        .join(StudyProgram, StudyProgram.id == StudentAcademicYear.program_id)
        .outerjoin(StudentGroup, StudentGroup.id == StudentAcademicYear.group_id)
        .where(StudentAcademicYear.student_id == student.id)
        .order_by(AcademicYear.label)
    )
    return [dict(row) for row in db.execute(query).mappings().all()]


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
    history_query = (
        select(
            StudentAcademicYear.id,
            AcademicYear.id.label("academic_year_id"),
            AcademicYear.label.label("academic_year"),
            StudyProgram.id.label("program_id"),
            StudyProgram.name.label("program_name"),
            StudyProgram.degree_level,
            StudentAcademicYear.study_year,
            StudentAcademicYear.status,
            StudentGroup.name.label("group_name"),
        )
        .join(AcademicYear, AcademicYear.id == StudentAcademicYear.academic_year_id)
        .join(StudyProgram, StudyProgram.id == StudentAcademicYear.program_id)
        .outerjoin(StudentGroup, StudentGroup.id == StudentAcademicYear.group_id)
        .where(StudentAcademicYear.student_id == student_id)
    )
    if _is_academic_director(db, current_user):
        department_id = _director_department_id(db, current_user)
        history_query = history_query.where(StudyProgram.department_id == department_id)
        if db.scalar(history_query.with_only_columns(StudyProgram.id).limit(1)) is None:
            raise HTTPException(status_code=403, detail="You can view students only within your department.")
    rows = db.execute(history_query.order_by(AcademicYear.label)).mappings().all()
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
    if _is_academic_director(db, current_user):
        department_id = _director_department_id(db, current_user)
        student_program = db.get(StudyProgram, student.program_id)
        if student_program is None or student_program.department_id != department_id or program.department_id != department_id:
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


@router.post("/academic-history/import")
async def import_student_academic_history(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV UTF-8 file.")
    content = await file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file must not exceed 2 MB.")
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        if reader.fieldnames:
            reader.fieldnames = [name.strip() if name else name for name in reader.fieldnames]
        required = {"student_number", "academic_year", "program_id", "study_year", "status"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError("CSV headers must be: student_number,academic_year,program_id,study_year,status.")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or "Invalid CSV file.")
    if not rows:
        raise HTTPException(status_code=422, detail="The CSV file contains no records.")
    if len(rows) > 5000:
        raise HTTPException(status_code=413, detail="A maximum of 5000 academic history rows can be imported per file.")

    normalized = []
    seen_pairs = set()
    for line_number, row in enumerate(rows, start=2):
        try:
            student_number = (row.get("student_number") or "").strip()
            year_label = (row.get("academic_year") or "").strip()
            program_id = int(row.get("program_id") or "")
            study_year = int(row.get("study_year") or "")
            record_status = (row.get("status") or "ACTIVE").strip().upper()
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"Invalid numeric value on CSV line {line_number}.")
        if not student_number or not year_label or not 1 <= study_year <= 8:
            raise HTTPException(status_code=422, detail=f"Missing or invalid data on CSV line {line_number}.")
        if record_status not in VALID_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid status on CSV line {line_number}.")
        pair = (student_number, year_label)
        if pair in seen_pairs:
            raise HTTPException(status_code=409, detail=f"Duplicate student and academic year on CSV line {line_number}.")
        seen_pairs.add(pair)
        normalized.append((student_number, year_label, program_id, study_year, record_status))

    student_numbers = {row[0] for row in normalized}
    year_labels = {row[1] for row in normalized}
    program_ids = {row[2] for row in normalized}
    students = {
        item.student_number: item
        for item in db.scalars(select(Student).where(Student.student_number.in_(student_numbers))).all()
    }
    years = {
        item.label: item
        for item in db.scalars(select(AcademicYear).where(AcademicYear.label.in_(year_labels))).all()
    }
    programs = {
        item.id: item
        for item in db.scalars(select(StudyProgram).where(StudyProgram.id.in_(program_ids))).all()
    }
    if set(students) != student_numbers:
        raise HTTPException(status_code=404, detail="One or more student numbers do not exist.")
    if set(programs) != program_ids:
        raise HTTPException(status_code=404, detail="One or more study program IDs do not exist.")

    if _is_academic_director(db, current_user):
        department_id = _director_department_id(db, current_user)
        if any(program.department_id != department_id for program in programs.values()):
            raise HTTPException(status_code=403, detail="You can import academic history only within your department.")
        if any(db.get(StudyProgram, student.program_id) is None or db.get(StudyProgram, student.program_id).department_id != department_id for student in students.values()):
            raise HTTPException(status_code=403, detail="The CSV contains students outside your department.")

    # Existing academic calendar entries are reused. Missing historical years
    # are created as non-current years, together with their two semesters.
    existing = {
        (student_id, year_label)
        for student_id, year_label in db.execute(
            select(StudentAcademicYear.student_id, AcademicYear.label)
            .join(AcademicYear, AcademicYear.id == StudentAcademicYear.academic_year_id)
            .where(StudentAcademicYear.student_id.in_([s.id for s in students.values()]))
        ).all()
    }

    validated_rows = []
    for student_number, year_label, program_id, study_year, record_status in normalized:
        student = students[student_number]
        program = programs[program_id]
        try:
            start_year = parse_academic_year_label(year_label)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid academic year '{year_label}': {exc}") from exc
        if program.duration_years is not None and study_year > program.duration_years:
            raise HTTPException(status_code=422, detail=f"Study year exceeds program duration for student {student_number}.")
        if start_year < student.enrollment_year:
            raise HTTPException(status_code=422, detail=f"Academic year precedes enrollment for student {student_number}.")
        key = (student.id, year_label)
        if key in existing:
            raise HTTPException(status_code=409, detail=f"Student {student_number} already has a record for {year_label}.")
        existing.add(key)
        validated_rows.append((student, year_label, program, study_year, record_status))

    created_years = []
    for year_label in sorted(year_labels - set(years)):
        academic_year = AcademicYear(label=year_label, is_current=False)
        db.add(academic_year)
        created_years.append(academic_year)

    try:
        if created_years:
            db.flush()
            for academic_year in created_years:
                db.add_all([
                    Semester(academic_year_id=academic_year.id, number=1),
                    Semester(academic_year_id=academic_year.id, number=2),
                ])
            db.flush()

        for academic_year in created_years:
            years[academic_year.label] = academic_year

        records = [
            StudentAcademicYear(
                student_id=student.id,
                academic_year_id=years[year_label].id,
                program_id=program.id,
                study_year=study_year,
                status=record_status,
            )
            for student, year_label, program, study_year, record_status in validated_rows
        ]
        db.add_all(records)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The import conflicted with existing academic history or academic calendar. No rows were imported.")
    return {
        "imported": len(records),
        "academic_years_created": len(created_years),
        "message": "Student academic history imported successfully.",
    }
