from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import Enrollment, Grade
from app.models.entities import AcademicDirector, Course, Department, StudyProgram, Student, User

router = APIRouter(prefix="/academic-director", tags=["Academic Director"])


@router.get("/dashboard")
def get_department_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AcademicDirector")),
):
    director = db.scalar(
        select(AcademicDirector).where(AcademicDirector.user_id == current_user.id)
    )
    if director is None:
        raise HTTPException(
            status_code=403,
            detail="AcademicDirector profile is not assigned to a department.",
        )

    department = db.get(Department, director.department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="Assigned department not found.")

    rows = db.execute(
        select(
            Student.id,
            Student.student_number,
            User.full_name,
            StudyProgram.name,
            Enrollment.id,
            Course.credits,
            Grade.value,
        )
        .join(User, User.id == Student.user_id)
        .join(StudyProgram, StudyProgram.id == Student.program_id)
        .outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(Course, Course.id == Enrollment.course_id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .where(StudyProgram.department_id == director.department_id)
        .order_by(User.full_name, Course.name)
    ).all()

    students = {}
    for student_id, student_number, full_name, program_name, enrollment_id, credits, grade in rows:
        item = students.setdefault(student_id, {
            "student_id": student_id,
            "student_number": student_number,
            "full_name": full_name,
            "program_name": program_name,
            "total_courses": 0,
            "graded_courses": 0,
            "passed_courses": 0,
            "failed_courses": 0,
            "graded_credits": 0,
            "earned_credits": 0,
            "weighted_points": 0,
        })
        if enrollment_id is not None:
            item["total_courses"] += 1
        if grade is not None:
            item["graded_courses"] += 1
            item["graded_credits"] += credits or 0
            item["weighted_points"] += (credits or 0) * grade
            if grade >= 5:
                item["passed_courses"] += 1
                item["earned_credits"] += credits or 0
            else:
                item["failed_courses"] += 1

    student_items = []
    for item in students.values():
        item["weighted_average"] = (
            round(item["weighted_points"] / item["graded_credits"], 2)
            if item["graded_credits"] else None
        )
        item["pass_rate"] = (
            round(item["passed_courses"] / item["graded_courses"] * 100, 1)
            if item["graded_courses"] else None
        )
        item.pop("weighted_points")
        student_items.append(item)

    graded_total = sum(item["graded_courses"] for item in student_items)
    passed_total = sum(item["passed_courses"] for item in student_items)
    course_total = sum(item["total_courses"] for item in student_items)
    average_values = [
        (item["weighted_average"], item["graded_credits"])
        for item in student_items
        if item["weighted_average"] is not None and item["graded_credits"] > 0
    ]
    weighted_average = (
        round(sum(avg * credits for avg, credits in average_values) /
              sum(credits for _, credits in average_values), 2)
        if average_values else None
    )

    return {
        "department_id": department.id,
        "department_name": department.name,
        "student_count": len(student_items),
        "enrollment_count": course_total,
        "graded_courses": graded_total,
        "passed_courses": passed_total,
        "failed_courses": graded_total - passed_total,
        "department_average": weighted_average,
        "pass_rate": round(passed_total / graded_total * 100, 1) if graded_total else None,
        "students": student_items,
    }
