from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import Enrollment, Grade
from app.models.entities import AcademicDirector, AcademicYear, Course, Department, Semester, StudyProgram, Student, User

router = APIRouter(prefix="/academic-director", tags=["Academic Director"])


@router.get("/dashboard")
def get_department_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AcademicDirector")),
    academic_year_id: int | None = Query(default=None, gt=0),
    semester_id: int | None = Query(default=None, gt=0),
    program_id: int | None = Query(default=None, gt=0),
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

    department_programs = db.scalars(
        select(StudyProgram).where(StudyProgram.department_id == director.department_id).order_by(StudyProgram.name)
    ).all()
    allowed_program_ids = {program.id for program in department_programs}
    if program_id is not None and program_id not in allowed_program_ids:
        raise HTTPException(status_code=403, detail="Selected program is outside your department.")
    if academic_year_id is not None and db.get(AcademicYear, academic_year_id) is None:
        raise HTTPException(status_code=404, detail="Academic year not found.")
    if semester_id is not None:
        selected_semester = db.get(Semester, semester_id)
        if selected_semester is None:
            raise HTTPException(status_code=404, detail="Semester not found.")
        if academic_year_id is not None and selected_semester.academic_year_id != academic_year_id:
            raise HTTPException(status_code=422, detail="Semester does not belong to selected academic year.")

    rows_query = (
        select(
            Student.id,
            Student.student_number,
            User.full_name,
            StudyProgram.id,
            StudyProgram.name,
            StudyProgram.degree_level,
            Enrollment.id,
            Course.credits,
            Grade.value,
            Semester.number,
            AcademicYear.label,
        )
        .join(User, User.id == Student.user_id)
        .join(StudyProgram, StudyProgram.id == Student.program_id)
        .outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(Course, Course.id == Enrollment.course_id)
        .outerjoin(Grade, Grade.enrollment_id == Enrollment.id)
        .outerjoin(Semester, Semester.id == Enrollment.semester_id)
        .outerjoin(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .where(StudyProgram.department_id == director.department_id)
    )
    if program_id is not None:
        rows_query = rows_query.where(Student.program_id == program_id)
    if semester_id is not None:
        rows_query = rows_query.where(Enrollment.semester_id == semester_id)
    elif academic_year_id is not None:
        rows_query = rows_query.where(Semester.academic_year_id == academic_year_id)
    rows = db.execute(rows_query.order_by(User.full_name, Course.name)).all()

    students = {}
    semester_stats = {}
    program_stats = {}
    semester_program_stats = {}
    for student_id, student_number, full_name, program_id_value, program_name, degree_level, enrollment_id, credits, grade, semester_number, year_label in rows:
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
            program = program_stats.setdefault(program_id_value, {"program_id": program_id_value, "program_name": program_name, "degree_level": degree_level, "student_ids": set(), "enrollment_count": 0, "graded_courses": 0, "passed_courses": 0, "graded_credits": 0, "weighted_points": 0})
            program["student_ids"].add(student_id)
            program["enrollment_count"] += 1
            period_key = (year_label, semester_number)
            period = semester_stats.setdefault(period_key, {"academic_year": year_label, "semester_number": semester_number, "enrollment_count": 0, "graded_courses": 0, "passed_courses": 0, "graded_credits": 0, "weighted_points": 0})
            period["enrollment_count"] += 1
            semester_program_key = (year_label, semester_number, program_id_value)
            semester_program = semester_program_stats.setdefault(semester_program_key, {"academic_year": year_label, "semester_number": semester_number, "program_id": program_id_value, "program_name": program_name, "enrollment_count": 0, "graded_courses": 0, "passed_courses": 0, "graded_credits": 0, "weighted_points": 0})
            semester_program["enrollment_count"] += 1
        if grade is not None:
            program["graded_courses"] += 1
            program["graded_credits"] += credits or 0
            program["weighted_points"] += (credits or 0) * grade
            if grade >= 5:
                program["passed_courses"] += 1
            semester_program["graded_courses"] += 1
            semester_program["graded_credits"] += credits or 0
            semester_program["weighted_points"] += (credits or 0) * grade
            if grade >= 5:
                semester_program["passed_courses"] += 1
            period["graded_courses"] += 1
            period["graded_credits"] += credits or 0
            period["weighted_points"] += (credits or 0) * grade
            if grade >= 5:
                period["passed_courses"] += 1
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
        "filters": {
            "academic_years": [{"id": year.id, "label": year.label, "is_current": year.is_current} for year in db.scalars(select(AcademicYear).order_by(AcademicYear.label.desc())).all()],
            "semesters": [{"id": sem.id, "number": sem.number, "academic_year_id": sem.academic_year_id, "academic_year": year.label} for sem, year in db.execute(select(Semester, AcademicYear).join(AcademicYear, AcademicYear.id == Semester.academic_year_id).order_by(AcademicYear.label.desc(), Semester.number)).all()],
            "programs": [{"id": p.id, "name": p.name, "degree_level": p.degree_level} for p in department_programs],
        },
        "department_name": department.name,
        "student_count": len(student_items),
        "enrollment_count": course_total,
        "graded_courses": graded_total,
        "passed_courses": passed_total,
        "failed_courses": graded_total - passed_total,
        "department_average": weighted_average,
        "pass_rate": round(passed_total / graded_total * 100, 1) if graded_total else None,
        "program_performance": [
            {
                "program_id": item["program_id"],
                "program_name": item["program_name"],
                "degree_level": item["degree_level"],
                "student_count": len(item["student_ids"]),
                "enrollment_count": item["enrollment_count"],
                "graded_courses": item["graded_courses"],
                "passed_courses": item["passed_courses"],
                "failed_courses": item["graded_courses"] - item["passed_courses"],
                "weighted_average": round(item["weighted_points"] / item["graded_credits"], 2) if item["graded_credits"] else None,
                "pass_rate": round(item["passed_courses"] / item["graded_courses"] * 100, 1) if item["graded_courses"] else None,
            }
            for item in sorted(program_stats.values(), key=lambda value: value["program_name"])
        ],
        "semester_program_performance": [
            {
                "academic_year": item["academic_year"],
                "semester_number": item["semester_number"],
                "program_id": item["program_id"],
                "program_name": item["program_name"],
                "enrollment_count": item["enrollment_count"],
                "graded_courses": item["graded_courses"],
                "passed_courses": item["passed_courses"],
                "failed_courses": item["graded_courses"] - item["passed_courses"],
                "weighted_average": round(item["weighted_points"] / item["graded_credits"], 2) if item["graded_credits"] else None,
                "pass_rate": round(item["passed_courses"] / item["graded_courses"] * 100, 1) if item["graded_courses"] else None,
            }
            for item in sorted(semester_program_stats.values(), key=lambda value: (value["academic_year"] or "", value["semester_number"] or 0, value["program_name"]))
        ],
        "semester_performance": [
            {
                "academic_year": period["academic_year"],
                "semester_number": period["semester_number"],
                "enrollment_count": period["enrollment_count"],
                "graded_courses": period["graded_courses"],
                "weighted_average": round(period["weighted_points"] / period["graded_credits"], 2) if period["graded_credits"] else None,
                "pass_rate": round(period["passed_courses"] / period["graded_courses"] * 100, 1) if period["graded_courses"] else None,
            }
            for _, period in sorted(semester_stats.items(), key=lambda entry: (entry[0][0] or "", entry[0][1] or 0))
        ],
        "students": student_items,
    }
