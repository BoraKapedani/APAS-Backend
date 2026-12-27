from datetime import date, time
from typing import Literal

from pydantic import BaseModel, Field


SessionType = Literal["LECTURE", "SEMINAR", "LAB"]
ExamType = Literal["MIDTERM", "FINAL", "MAKEUP", "OTHER"]
ExamStatus = Literal["DRAFT", "PUBLISHED", "CANCELLED"]


class AssignmentCreate(BaseModel):
    professor_id: int = Field(gt=0)
    course_id: int = Field(gt=0)
    semester_id: int = Field(gt=0)
    group_id: int | None = Field(default=None, gt=0)


class AssignmentResponse(BaseModel):
    id: int
    professor_id: int
    professor_name: str
    course_id: int
    course_code: str
    course_name: str
    semester_id: int
    semester_number: int
    academic_year: str
    group_id: int | None = None
    group_name: str | None = None
    has_linked_records: bool = False


class ScheduleCreate(BaseModel):
    assignment_id: int = Field(gt=0)
    day_of_week: int = Field(ge=1, le=7)
    start_time: time
    end_time: time
    room: str = Field(min_length=1, max_length=100)
    session_type: SessionType = "LECTURE"


class ScheduleUpdate(BaseModel):
    day_of_week: int | None = Field(default=None, ge=1, le=7)
    start_time: time | None = None
    end_time: time | None = None
    room: str | None = Field(default=None, min_length=1, max_length=100)
    session_type: SessionType | None = None


class ScheduleResponse(BaseModel):
    id: int
    assignment_id: int
    course_id: int
    course_code: str
    course_name: str
    professor_name: str
    semester_id: int
    semester_number: int
    academic_year: str
    group_id: int | None = None
    group_name: str | None = None
    day_of_week: int
    start_time: time
    end_time: time
    room: str
    session_type: SessionType


class ExamCreate(BaseModel):
    assignment_id: int = Field(gt=0)
    exam_type: ExamType
    exam_date: date
    start_time: time
    end_time: time
    room: str = Field(min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class ExamUpdate(BaseModel):
    exam_type: ExamType | None = None
    exam_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    room: str | None = Field(default=None, min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class ExamStatusUpdate(BaseModel):
    status: Literal["PUBLISHED", "CANCELLED"]


class ExamResponse(BaseModel):
    id: int
    assignment_id: int
    course_id: int
    course_code: str
    course_name: str
    professor_name: str
    semester_id: int
    semester_number: int
    academic_year: str
    group_id: int | None = None
    group_name: str | None = None
    exam_type: ExamType
    exam_date: date
    start_time: time
    end_time: time
    room: str
    notes: str | None
    status: ExamStatus
