from pydantic import BaseModel


class SemesterPerformanceItem(BaseModel):
    academic_year: str
    semester_number: int
    total_courses: int
    graded_courses: int
    ungraded_courses: int
    graded_credits: int
    earned_credits: int
    weighted_average: float | None


class SemesterPerformanceResponse(BaseModel):
    student_id: int
    student_number: str
    semesters: list[SemesterPerformanceItem]
