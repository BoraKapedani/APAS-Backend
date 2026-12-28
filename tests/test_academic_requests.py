import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.academic_requests import (
    ALLOWED_TRANSITIONS,
    router as academic_requests_router,
)
from app.schemas.academic_requests import (
    AcademicRequestCreate,
    AcademicRequestStatusUpdate,
)


def test_student_academic_request_schema_accepts_supported_request_types():
    for request_type in (
        "ENROLLMENT_CERTIFICATE",
        "TRANSCRIPT",
        "STUDENT_STATUS",
        "OTHER",
    ):
        details = "Please provide details." if request_type == "OTHER" else None
        payload = AcademicRequestCreate(request_type=request_type, details=details)
        assert payload.request_type == request_type


def test_other_academic_request_requires_details():
    with pytest.raises(ValidationError):
        AcademicRequestCreate(request_type="OTHER")

    with pytest.raises(ValidationError):
        AcademicRequestCreate(request_type="INVALID")


def test_academic_request_status_transitions_are_restricted():
    assert ALLOWED_TRANSITIONS["SUBMITTED"] == {"IN_REVIEW", "REJECTED"}
    assert ALLOWED_TRANSITIONS["IN_REVIEW"] == {"APPROVED", "REJECTED"}
    assert ALLOWED_TRANSITIONS["APPROVED"] == {"COMPLETED"}
    assert ALLOWED_TRANSITIONS["REJECTED"] == set()
    assert ALLOWED_TRANSITIONS["COMPLETED"] == set()

    assert AcademicRequestStatusUpdate(status="IN_REVIEW")
    assert AcademicRequestStatusUpdate(status="COMPLETED", admin_note="Ready")


def test_student_academic_request_routes_are_registered():
    paths = {route.path for route in academic_requests_router.routes}
    assert "/academic-requests" in paths
    assert "/academic-requests/{request_id}/status" in paths
