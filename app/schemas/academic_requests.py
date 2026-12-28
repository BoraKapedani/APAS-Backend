from typing import Literal

from pydantic import BaseModel, Field, model_validator


RequestType = Literal["ENROLLMENT_CERTIFICATE", "TRANSCRIPT", "STUDENT_STATUS", "OTHER"]
RequestStatus = Literal["SUBMITTED", "IN_REVIEW", "APPROVED", "REJECTED", "COMPLETED"]


class AcademicRequestCreate(BaseModel):
    request_type: RequestType
    details: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_other_request_details(self):
        if self.request_type == "OTHER" and not (self.details or "").strip():
            raise ValueError("Please describe the requested document or service.")
        return self


class AcademicRequestStatusUpdate(BaseModel):
    status: Literal["IN_REVIEW", "APPROVED", "REJECTED", "COMPLETED"]
    admin_note: str | None = Field(default=None, max_length=1000)


class AcademicRequestResponse(BaseModel):
    id: int
    student_id: int
    student_name: str
    student_number: str
    request_type: RequestType
    details: str | None
    status: RequestStatus
    admin_note: str | None
    requested_at: str | None
    reviewed_at: str | None
    updated_at: str | None
