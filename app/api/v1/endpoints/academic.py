from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import Enrollment, Grade
from app.models.entities import AcademicYear, Course, Semester, Student, StudyProgram, User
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


@router.get("/me/progress")
def get_my_program_progress(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    program = db.get(StudyProgram, student.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study program not found.")

    courses = db.scalars(
        select(Course)
        .where(Course.program_id == student.program_id)
        .order_by(Course.semester_number, Course.name)
    ).all()

    enrollment_rows = db.execute(
        select(Enrollment.course_id, Grade.value)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .where(Enrollment.student_id == student.id)
    ).all()

    results_by_course = defaultdict(list)
    for course_id, grade_value in enrollment_rows:
        results_by_course[course_id].append(grade_value)

    course_items = []
    total_credits = 0
    earned_credits = 0
    completed_courses = 0
    failed_courses = 0
    pending_courses = 0
    not_enrolled_courses = 0

    for course in courses:
        total_credits += course.credits
        grades_for_course = results_by_course.get(course.id, [])
        if any(value is not None and value >= 5 for value in grades_for_course):
            course_status = "Përfunduar"
            completed_courses += 1
            earned_credits += course.credits
        elif any(value is not None for value in grades_for_course):
            course_status = "Pa kaluar"
            failed_courses += 1
        elif grades_for_course:
            course_status = "Në pritje"
            pending_courses += 1
        else:
            course_status = "Pa regjistrim"
            not_enrolled_courses += 1

        course_items.append({
            "course_id": course.id,
            "course_code": course.code,
            "course_name": course.name,
            "credits": course.credits,
            "semester_number": course.semester_number,
            "status": course_status,
        })

    remaining_credits = max(total_credits - earned_credits, 0)
    completion_percent = (
        round((earned_credits / total_credits) * 100, 1)
        if total_credits > 0 else 0
    )

    return {
        "program_id": program.id,
        "program_name": program.name,
        "degree_level": program.degree_level,
        "total_program_credits": total_credits,
        "earned_credits": earned_credits,
        "remaining_credits": remaining_credits,
        "completion_percent": completion_percent,
        "total_courses": len(courses),
        "completed_courses": completed_courses,
        "failed_courses": failed_courses,
        "pending_courses": pending_courses,
        "not_enrolled_courses": not_enrolled_courses,
        "courses": course_items,
    }
