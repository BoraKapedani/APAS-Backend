from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GradeCreate(BaseModel):
    enrollment_id: int = Field(gt=0)
    value: int = Field(ge=4, le=10)


class GradeUpdate(BaseModel):
    value: int = Field(ge=4, le=10)
    reason: str | None = Field(default=None, max_length=500)


class GradeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enrollment_id: int
    value: int
    recorded_by: int
    recorded_at: datetime
    student_name: str
    student_number: str
    course_name: str
    course_code: str
    semester_number: int
