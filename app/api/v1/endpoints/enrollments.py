from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.core.academic import academic_term_number
from app.db.session import get_db
from app.models.academic import CourseAssignment, Enrollment, Grade
from app.models.entities import (
    AcademicYear, Course, Department, Professor, Role, Semester,
    Student, StudyProgram, User,
)
from app.schemas.enrollments import EnrollmentCreate, EnrollmentResponse, EnrollmentUpdate

router = APIRouter(prefix="/enrollments", tags=["Enrollments"])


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
