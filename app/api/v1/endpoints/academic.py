from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import Enrollment, Grade
from app.models.entities import Course, Student, User
from app.schemas.academic import AcademicSummaryResponse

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
