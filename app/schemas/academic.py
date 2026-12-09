from pydantic import BaseModel, Field


class AcademicSummaryResponse(BaseModel):
    student_id: int
    student_number: str
    total_enrollments: int
    graded_courses: int
    ungraded_courses: int
    graded_credits: int
    earned_credits: int
    weighted_average: float | None = Field(
        description="Average weighted by ECTS credits; null when the student has no grades."
    )
