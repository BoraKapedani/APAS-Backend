from pydantic import BaseModel, Field


class EnrollmentCreate(BaseModel):
    student_id: int = Field(gt=0)
    course_id: int = Field(gt=0)
    semester_id: int = Field(gt=0)


class EnrollmentUpdate(BaseModel):
    course_id: int = Field(gt=0)
    semester_id: int = Field(gt=0)


class EnrollmentResponse(BaseModel):
    id: int
    student_id: int
    student_name: str
    student_number: str
    program_id: int
    program_name: str
    course_id: int
    course_code: str
    course_name: str
    credits: int
    semester_id: int
    semester_number: int
    academic_year: str
    grade: int | None
