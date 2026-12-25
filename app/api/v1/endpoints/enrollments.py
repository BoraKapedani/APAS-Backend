import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.core.academic import academic_term_number
from app.db.session import get_db
from app.models.academic import CourseAssignment, Enrollment, Grade, StudentAcademicYear
from app.models.entities import (
    AcademicDirector, AcademicYear, Course, Department, Professor, Role, Semester,
    Student, StudyProgram, User,
)
from app.schemas.enrollments import EnrollmentCreate, EnrollmentResponse, EnrollmentUpdate

router = APIRouter(prefix="/enrollments", tags=["Enrollments"])


def parse_historical_enrollment_csv(content: bytes) -> list[tuple[str, str, str, int]]:
    """Parse and validate the CSV shape before any database writes."""
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        if reader.fieldnames:
            reader.fieldnames = [name.strip() if name else name for name in reader.fieldnames]
        required = {"student_number", "course_code", "academic_year", "semester_number"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(
                "CSV headers must be: student_number,course_code,academic_year,semester_number."
            )
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError("Upload a valid UTF-8 CSV file.") from exc

    if not rows:
        raise ValueError("The CSV file contains no records.")
    if len(rows) > 5000:
        raise ValueError("A maximum of 5000 historical enrollments can be imported per file.")

    normalized: list[tuple[str, str, str, int]] = []
    seen: set[tuple[str, str, str, int]] = set()
    for line_number, row in enumerate(rows, start=2):
        student_number = (row.get("student_number") or "").strip()
        course_code = (row.get("course_code") or "").strip()
        academic_year = (row.get("academic_year") or "").strip()
        try:
            semester_number = int(row.get("semester_number") or "")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid semester_number on CSV line {line_number}.") from exc
        if not student_number or not course_code or not academic_year:
            raise ValueError(f"Missing required data on CSV line {line_number}.")
        if semester_number not in (1, 2):
            raise ValueError(f"semester_number must be 1 or 2 on CSV line {line_number}.")
        item = (student_number, course_code, academic_year, semester_number)
        if item in seen:
            raise ValueError(f"Duplicate student, course and semester on CSV line {line_number}.")
        seen.add(item)
        normalized.append(item)
    return normalized


def _enrollment_query():
    return (
        select(
            Enrollment.id,
            Student.id,
            User.full_name,
            Student.student_number,
            StudyProgram.id,
            StudyProgram.name,
            Course.id,
            Course.code,
            Course.name,
            Course.credits,
            Semester.id,
            Semester.number,
            AcademicYear.label,
            Grade.value,
        )
        .join(Student, Student.id == Enrollment.student_id)
        .join(User, User.id == Student.user_id)
        .join(StudyProgram, StudyProgram.id == Student.program_id)
        .join(Course, Course.id == Enrollment.course_id)
        .join(Semester, Semester.id == Enrollment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
    )


def _serialize(row):
    (
        enrollment_id, student_id, student_name, student_number, program_id,
        program_name, course_id, course_code, course_name, credits,
        semester_id, semester_number, academic_year, grade,
    ) = row
    return EnrollmentResponse(
        id=enrollment_id,
        student_id=student_id,
        student_name=student_name,
        student_number=student_number,
        program_id=program_id,
        program_name=program_name,
        course_id=course_id,
        course_code=course_code,
        course_name=course_name,
        credits=credits,
        semester_id=semester_id,
        semester_number=semester_number,
        academic_year=academic_year,
        grade=grade,
    )


@router.get("", response_model=list[EnrollmentResponse])
def list_enrollments(
    student_id: int | None = Query(default=None, gt=0),
    program_id: int | None = Query(default=None, gt=0),
    semester_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = db.get(Role, current_user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="User role not found.")

    query = _enrollment_query()

    if role.name == "Student":
        student = db.scalar(select(Student).where(Student.user_id == current_user.id))
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        query = query.where(Enrollment.student_id == student.id)
    elif role.name == "Professor":
        professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
        if professor is None:
            raise HTTPException(status_code=404, detail="Professor profile not found.")
        assigned = (
            select(CourseAssignment.id)
            .where(
                CourseAssignment.professor_id == professor.id,
                CourseAssignment.course_id == Enrollment.course_id,
                CourseAssignment.semester_id == Enrollment.semester_id,
            )
        )
        query = query.where(assigned.exists())
    elif role.name == "AcademicDirector":
        # Fail closed until a dedicated director-to-department assignment exists.
        raise HTTPException(
            status_code=403,
            detail="Academic Director department scope is not configured yet.",
        )
    elif role.name != "Administrator":
        raise HTTPException(status_code=403, detail="You do not have permission to view enrollments.")

    if student_id is not None:
        if role.name == "Student":
            own_student = db.scalar(select(Student.id).where(Student.user_id == current_user.id))
            if student_id != own_student:
                raise HTTPException(status_code=403, detail="You can only view your own enrollments.")
        query = query.where(Enrollment.student_id == student_id)
    if program_id is not None:
        query = query.where(Student.program_id == program_id)
    if semester_id is not None:
        query = query.where(Enrollment.semester_id == semester_id)

    rows = db.execute(
        query.order_by(AcademicYear.label.desc(), Semester.number, Student.student_number)
        .offset(skip).limit(limit)
    ).all()
    return [_serialize(row) for row in rows]


@router.post("", response_model=EnrollmentResponse, status_code=status.HTTP_201_CREATED)
def create_enrollment(
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    student = db.get(Student, payload.student_id)
    course = db.get(Course, payload.course_id)
    semester = db.get(Semester, payload.semester_id)

    if student is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    if semester is None:
        raise HTTPException(status_code=404, detail="Semester not found.")
    if course.program_id != student.program_id:
        raise HTTPException(status_code=400, detail="Course does not belong to the student's study program.")
    expected_term = academic_term_number(course.semester_number)
    if semester.number != expected_term:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Course curriculum semester {course.semester_number} must be "
                f"enrolled in academic-year semester {expected_term}."
            ),
        )

    duplicate = db.scalar(
        select(Enrollment.id).where(
            Enrollment.student_id == student.id,
            Enrollment.course_id == course.id,
            Enrollment.semester_id == semester.id,
        )
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Student is already enrolled in this course for the selected semester.")

    enrollment = Enrollment(
        student_id=student.id,
        course_id=course.id,
        semester_id=semester.id,
    )
    db.add(enrollment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Enrollment already exists.")
    db.refresh(enrollment)
    row = db.execute(_enrollment_query().where(Enrollment.id == enrollment.id)).one()
    return _serialize(row)


@router.post("/import-history", status_code=status.HTTP_201_CREATED)
async def import_historical_enrollments(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV UTF-8 file.")
    content = await file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file must not exceed 2 MB.")
    try:
        rows = parse_historical_enrollment_csv(content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    student_numbers = {row[0] for row in rows}
    academic_year_labels = {row[2] for row in rows}
    course_codes = {row[1] for row in rows}
    students = {
        item.student_number: item
        for item in db.scalars(
            select(Student).where(Student.student_number.in_(student_numbers))
        ).all()
    }
    if set(students) != student_numbers:
        missing = sorted(student_numbers - set(students))
        raise HTTPException(
            status_code=404,
            detail="Unknown student number(s): " + ", ".join(missing[:10]),
        )

    academic_years = {
        item.label: item
        for item in db.scalars(
            select(AcademicYear).where(AcademicYear.label.in_(academic_year_labels))
        ).all()
    }
    if set(academic_years) != academic_year_labels:
        missing = sorted(academic_year_labels - set(academic_years))
        raise HTTPException(
            status_code=409,
            detail=(
                "Import the annual academic history first; these academic years are not configured: "
                + ", ".join(missing[:10])
            ),
        )

    student_ids = [item.id for item in students.values()]
    year_ids = [item.id for item in academic_years.values()]
    history_rows = db.scalars(
        select(StudentAcademicYear).where(
            StudentAcademicYear.student_id.in_(student_ids),
            StudentAcademicYear.academic_year_id.in_(year_ids),
        )
    ).all()
    history_by_pair = {
        (item.student_id, item.academic_year_id): item for item in history_rows
    }
    semesters = db.scalars(
        select(Semester).where(Semester.academic_year_id.in_(year_ids))
    ).all()
    semester_by_pair = {
        (item.academic_year_id, item.number): item for item in semesters
    }

    programs_used = {item.program_id for item in history_rows}
    programs = {
        item.id: item
        for item in db.scalars(
            select(StudyProgram).where(StudyProgram.id.in_(programs_used))
        ).all()
    }
    if programs_used and set(programs) != programs_used:
        raise HTTPException(status_code=409, detail="An academic history record references a missing study program.")

    courses = db.scalars(
        select(Course).where(
            Course.program_id.in_(programs_used or {-1}),
            Course.code.in_(course_codes),
        )
    ).all()
    course_by_program_code = {(item.program_id, item.code): item for item in courses}

    validated = []
    for student_number, course_code, year_label, semester_number in rows:
        student = students[student_number]
        academic_year = academic_years[year_label]
        history = history_by_pair.get((student.id, academic_year.id))
        if history is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Student {student_number} has no annual academic history for {year_label}. "
                    "Import that student's annual history before importing course enrollments."
                ),
            )
        course = course_by_program_code.get((history.program_id, course_code))
        if course is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Course {course_code} does not exist in the student's recorded program "
                    f"for {year_label}."
                ),
            )
        try:
            expected_semester = academic_term_number(course.semester_number)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=422,
                detail=f"Course {course_code} has an invalid curriculum semester configuration.",
            )
        if semester_number != expected_semester:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Course {course_code} must be enrolled in academic-year semester "
                    f"{expected_semester}, not {semester_number}."
                ),
            )
        semester = semester_by_pair.get((academic_year.id, semester_number))
        if semester is None:
            raise HTTPException(
                status_code=409,
                detail=f"Semester {semester_number} is not configured for {year_label}.",
            )
        validated.append((student, course, semester))

    duplicate_keys = set()
    for student, course, semester in validated:
        key = (student.id, course.id, semester.id)
        if key in duplicate_keys:
            raise HTTPException(status_code=409, detail="The CSV contains a duplicate enrollment.")
        duplicate_keys.add(key)

    existing_rows = db.execute(
        select(Enrollment.student_id, Enrollment.course_id, Enrollment.semester_id).where(
            Enrollment.student_id.in_(student_ids),
            Enrollment.course_id.in_([course.id for _, course, _ in validated]),
            Enrollment.semester_id.in_([semester.id for _, _, semester in validated]),
        )
    ).all()
    existing_keys = set(existing_rows)
    conflicts = duplicate_keys & existing_keys
    if conflicts:
        raise HTTPException(
            status_code=409,
            detail=f"{len(conflicts)} enrollment(s) already exist. No rows were imported.",
        )

    records = [
        Enrollment(student_id=student.id, course_id=course.id, semester_id=semester.id)
        for student, course, semester in validated
    ]
    db.add_all(records)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="The import conflicted with existing enrollments. No rows were imported.",
        ) from exc

    return {
        "imported": len(records),
        "message": "Historical course enrollments imported successfully.",
    }


@router.put("/{enrollment_id}", response_model=EnrollmentResponse)
def update_enrollment(
    enrollment_id: int,
    payload: EnrollmentUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404, detail="Enrollment not found.")
    if db.scalar(select(Grade.id).where(Grade.enrollment_id == enrollment.id)):
        raise HTTPException(status_code=409, detail="An enrollment with a recorded grade cannot be changed.")

    course = db.get(Course, payload.course_id)
    semester = db.get(Semester, payload.semester_id)
    if course is None or semester is None:
        raise HTTPException(status_code=404, detail="Course or semester not found.")
    student = db.get(Student, enrollment.student_id)
    if course.program_id != student.program_id:
        raise HTTPException(status_code=400, detail="Course does not belong to the student's study program.")
    expected_term = academic_term_number(course.semester_number)
    if semester.number != expected_term:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Course curriculum semester {course.semester_number} must be "
                f"enrolled in academic-year semester {expected_term}."
            ),
        )

    enrollment.course_id = course.id
    enrollment.semester_id = semester.id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This enrollment would create a duplicate.")
    db.refresh(enrollment)
    row = db.execute(_enrollment_query().where(Enrollment.id == enrollment.id)).one()
    return _serialize(row)


@router.delete("/{enrollment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_enrollment(
    enrollment_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404, detail="Enrollment not found.")
    if db.scalar(select(Grade.id).where(Grade.enrollment_id == enrollment.id)):
        raise HTTPException(status_code=409, detail="An enrollment with a recorded grade cannot be deleted.")
    db.delete(enrollment)
    db.commit()
