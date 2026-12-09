from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.academic import CourseAssignment, Enrollment, Grade, GradeHistory
from app.models.entities import AcademicYear, Course, Professor, Role, Semester, Student, User
from app.schemas.grades import GradeCreate, GradeResponse, GradeUpdate

router = APIRouter(prefix="/grades", tags=["Grades"])


def _grade_query():
    return (
        select(
            Grade,
            User.full_name.label("student_name"),
            Student.student_number.label("student_number"),
            Course.name.label("course_name"),
            Course.code.label("course_code"),
            Semester.number.label("semester_number"),
        )
        .join(Enrollment, Grade.enrollment_id == Enrollment.id)
        .join(Student, Enrollment.student_id == Student.id)
        .join(User, Student.user_id == User.id)
        .join(Course, Enrollment.course_id == Course.id)
        .join(Semester, Enrollment.semester_id == Semester.id)
    )


def _to_response(row):
    grade, student_name, student_number, course_name, course_code, semester_number = row
    return GradeResponse(
        id=grade.id,
        enrollment_id=grade.enrollment_id,
        value=grade.value,
        recorded_by=grade.recorded_by,
        recorded_at=grade.recorded_at,
        student_name=student_name,
        student_number=student_number,
        course_name=course_name,
        course_code=course_code,
        semester_number=semester_number,
    )


@router.get("", response_model=list[GradeResponse])
def list_grades(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = db.get(Role, current_user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="User role not found.")

    query = _grade_query()

    if role.name == "Student":
        student = db.scalar(select(Student).where(Student.user_id == current_user.id))
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        query = query.where(Enrollment.student_id == student.id)
    elif role.name == "Professor":
        professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
        if professor is None:
            raise HTTPException(status_code=404, detail="Professor profile not found.")
        assigned_enrollments = (
            select(Enrollment.id)
            .join(
                CourseAssignment,
                (CourseAssignment.course_id == Enrollment.course_id)
                & (CourseAssignment.semester_id == Enrollment.semester_id),
            )
            .where(CourseAssignment.professor_id == professor.id)
        )
        query = query.where(Grade.enrollment_id.in_(assigned_enrollments))
    elif role.name != "Administrator":
        raise HTTPException(status_code=403, detail="You do not have permission to view grades.")

    rows = db.execute(query.order_by(Grade.id).offset(skip).limit(limit)).all()
    return [_to_response(row) for row in rows]


@router.post("", response_model=GradeResponse, status_code=status.HTTP_201_CREATED)
def create_grade(
    payload: GradeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Professor")),
):
    professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor profile not found.")

    enrollment = db.get(Enrollment, payload.enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404, detail="Enrollment not found.")

    assignment = db.scalar(
        select(CourseAssignment).where(
            CourseAssignment.professor_id == professor.id,
            CourseAssignment.course_id == enrollment.course_id,
            CourseAssignment.semester_id == enrollment.semester_id,
        )
    )
    if assignment is None:
        raise HTTPException(status_code=403, detail="You are not assigned to this course and semester.")

    if db.scalar(select(Grade).where(Grade.enrollment_id == enrollment.id)):
        raise HTTPException(status_code=409, detail="A grade already exists for this enrollment.")

    grade = Grade(
        enrollment_id=enrollment.id,
        value=payload.value,
        recorded_by=professor.id,
    )
    db.add(grade)
    try:
        db.flush()
        db.add(
            GradeHistory(
                grade_id=grade.id,
                previous_value=None,
                new_value=payload.value,
                changed_by=current_user.id,
                reason="Initial grade entry",
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Could not save grade; a grade may already exist.")
    db.refresh(grade)

    row = db.execute(_grade_query().where(Grade.id == grade.id)).one()
    return _to_response(row)


@router.put("/{grade_id}", response_model=GradeResponse)
def update_grade(
    grade_id: int,
    payload: GradeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Professor")),
):
    professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor profile not found.")

    grade = db.get(Grade, grade_id)
    if grade is None:
        raise HTTPException(status_code=404, detail="Grade not found.")

    enrollment = db.get(Enrollment, grade.enrollment_id)
    assignment = db.scalar(
        select(CourseAssignment).where(
            CourseAssignment.professor_id == professor.id,
            CourseAssignment.course_id == enrollment.course_id,
            CourseAssignment.semester_id == enrollment.semester_id,
        )
    )
    if assignment is None:
        raise HTTPException(status_code=403, detail="You are not assigned to this course and semester.")

    previous_value = grade.value
    grade.value = payload.value
    db.add(
        GradeHistory(
            grade_id=grade.id,
            previous_value=previous_value,
            new_value=payload.value,
            changed_by=current_user.id,
            reason=payload.reason,
        )
    )
    db.commit()
    db.refresh(grade)

    row = db.execute(_grade_query().where(Grade.id == grade.id)).one()
    return _to_response(row)


@router.get("/professors/me/assignments")
def list_my_course_assignments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Professor")),
):
    professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor profile not found.")

    assignments = db.execute(
        select(CourseAssignment, Course, Semester, AcademicYear)
        .join(Course, Course.id == CourseAssignment.course_id)
        .join(Semester, Semester.id == CourseAssignment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .where(CourseAssignment.professor_id == professor.id)
        .order_by(AcademicYear.label.desc(), Semester.number, Course.name)
    ).all()

    result = []
    for assignment, course, semester, academic_year in assignments:
        student_rows = db.execute(
            select(
                Enrollment.id,
                Student.id,
                User.full_name,
                Student.student_number,
                Grade.id,
                Grade.value,
                Grade.recorded_at,
            )
            .join(Student, Student.id == Enrollment.student_id)
            .join(User, User.id == Student.user_id)
            .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
            .where(
                Enrollment.course_id == course.id,
                Enrollment.semester_id == semester.id,
            )
            .order_by(User.full_name)
        ).all()

        result.append({
            "assignment_id": assignment.id,
            "course_id": course.id,
            "course_code": course.code,
            "course_name": course.name,
            "credits": course.credits,
            "semester_id": semester.id,
            "semester_number": semester.number,
            "academic_year": academic_year.label,
            "students": [
                {
                    "enrollment_id": enrollment_id,
                    "student_id": student_id,
                    "student_name": student_name,
                    "student_number": student_number,
                    "grade_id": grade_id,
                    "grade": grade_value,
                    "recorded_at": recorded_at,
                }
                for (
                    enrollment_id,
                    student_id,
                    student_name,
                    student_number,
                    grade_id,
                    grade_value,
                    recorded_at,
                ) in student_rows
            ],
        })

    return result
