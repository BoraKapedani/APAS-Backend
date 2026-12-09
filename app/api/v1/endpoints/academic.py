from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import Enrollment, Grade
from app.models.entities import AcademicYear, Course, Semester, Student, User
from app.schemas.academic import (
    AcademicSummaryResponse,
    SemesterPerformanceItem,
    SemesterPerformanceResponse,
    StudentEnrollmentsResponse,
    StudentEnrollmentItem,
)

router = APIRouter(prefix="/students", tags=["Academic Analytics"])


@router.get("/me/academic-summary", response_model=AcademicSummaryResponse)
def get_my_academic_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    rows = db.execute(
        select(Enrollment.id, Course.credits, Grade.value)
        .join(Course, Enrollment.course_id == Course.id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .where(Enrollment.student_id == student.id)
    ).all()

    total_enrollments = len(rows)
    graded_rows = [(credits, value) for _, credits, value in rows if value is not None]
    graded_credits = sum(credits for credits, _ in graded_rows)
    weighted_points = sum(credits * value for credits, value in graded_rows)
    earned_credits = sum(credits for credits, value in graded_rows if value >= 5)

    weighted_average = (
        round(weighted_points / graded_credits, 2)
        if graded_credits > 0
        else None
    )

    return AcademicSummaryResponse(
        student_id=student.id,
        student_number=student.student_number,
        total_enrollments=total_enrollments,
        graded_courses=len(graded_rows),
        ungraded_courses=total_enrollments - len(graded_rows),
        graded_credits=graded_credits,
        earned_credits=earned_credits,
        weighted_average=weighted_average,
    )


@router.get("/me/semester-performance", response_model=SemesterPerformanceResponse)
def get_my_semester_performance(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    rows = db.execute(
        select(
            AcademicYear.label,
            Semester.number,
            Course.credits,
            Grade.value,
        )
        .join(Semester, Semester.academic_year_id == AcademicYear.id)
        .join(Enrollment, Enrollment.semester_id == Semester.id)
        .join(Course, Course.id == Enrollment.course_id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .where(Enrollment.student_id == student.id)
        .order_by(AcademicYear.label, Semester.number, Course.name)
    ).all()

    grouped = defaultdict(list)
    for year_label, semester_number, credits, grade_value in rows:
        grouped[(year_label, semester_number)].append((credits, grade_value))

    semester_items = []
    for (year_label, semester_number), semester_rows in sorted(grouped.items()):
        graded_rows = [
            (credits, grade_value)
            for credits, grade_value in semester_rows
            if grade_value is not None
        ]
        graded_credits = sum(credits for credits, _ in graded_rows)
        weighted_points = sum(
            credits * grade_value for credits, grade_value in graded_rows
        )
        earned_credits = sum(
            credits for credits, grade_value in graded_rows if grade_value >= 5
        )

        semester_items.append(
            SemesterPerformanceItem(
                academic_year=year_label,
                semester_number=semester_number,
                total_courses=len(semester_rows),
                graded_courses=len(graded_rows),
                ungraded_courses=len(semester_rows) - len(graded_rows),
                graded_credits=graded_credits,
                earned_credits=earned_credits,
                weighted_average=(
                    round(weighted_points / graded_credits, 2)
                    if graded_credits > 0
                    else None
                ),
            )
        )

    return SemesterPerformanceResponse(
        student_id=student.id,
        student_number=student.student_number,
        semesters=semester_items,
    )



@router.get("/me/enrollments", response_model=StudentEnrollmentsResponse)
def get_my_enrollments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    rows = db.execute(
        select(
            Enrollment.id,
            Course.id,
            Course.code,
            Course.name,
            Course.credits,
            AcademicYear.label,
            Semester.number,
            Grade.value,
        )
        .join(Course, Course.id == Enrollment.course_id)
        .join(Semester, Semester.id == Enrollment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .where(Enrollment.student_id == student.id)
        .order_by(AcademicYear.label.desc(), Semester.number, Course.name)
    ).all()

    enrollments = []
    for enrollment_id, course_id, code, name, credits, year, semester, grade in rows:
        if grade is None:
            status = "Në pritje"
        elif grade >= 5:
            status = "Kaluar"
        else:
            status = "Pa kaluar"

        enrollments.append(
            StudentEnrollmentItem(
                enrollment_id=enrollment_id,
                course_id=course_id,
                course_code=code,
                course_name=name,
                credits=credits,
                academic_year=year,
                semester_number=semester,
                grade=grade,
                status=status,
            )
        )

    return StudentEnrollmentsResponse(
        student_id=student.id,
        student_number=student.student_number,
        enrollments=enrollments,
    )
