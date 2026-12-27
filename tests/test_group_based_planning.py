import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.planning import router as planning_router
from app.api.v1.endpoints.announcements import router as announcements_router
from app.models.academic import AcademicAnnouncement, CourseAssignment
from app.schemas.announcements import AnnouncementCreate, AnnouncementResponse
from app.schemas.planning import AssignmentCreate, AssignmentResponse, ScheduleResponse, ExamResponse


def test_course_assignment_and_announcement_models_support_group_targets():
    assert "group_id" in CourseAssignment.__table__.columns
    assert "group_id" in AcademicAnnouncement.__table__.columns
    assert CourseAssignment.__table__.c.group_id.nullable is True
    assert AcademicAnnouncement.__table__.c.group_id.nullable is True


def test_group_is_optional_for_existing_course_assignments():
    legacy_payload = AssignmentCreate(professor_id=1, course_id=2, semester_id=3)
    group_payload = AssignmentCreate(
        professor_id=1, course_id=2, semester_id=3, group_id=10
    )
    assert legacy_payload.group_id is None
    assert group_payload.group_id == 10

    with pytest.raises(ValidationError):
        AssignmentCreate(
            professor_id=1, course_id=2, semester_id=3, group_id=0
        )


def test_planning_responses_expose_the_assigned_group():
    assignment_fields = AssignmentResponse.model_fields
    schedule_fields = ScheduleResponse.model_fields
    exam_fields = ExamResponse.model_fields
    for fields in (assignment_fields, schedule_fields, exam_fields):
        assert "group_id" in fields
        assert "group_name" in fields


def test_group_announcement_payload_and_response_expose_group_target():
    legacy_payload = AnnouncementCreate(title="Njoftim test", body="Mesazh test")
    group_payload = AnnouncementCreate(
        title="Njoftim test",
        body="Mesazh test",
        course_id=2,
        group_id=10,
    )
    assert legacy_payload.group_id is None
    assert group_payload.group_id == 10
    assert "group_id" in AnnouncementResponse.model_fields
    assert "group_name" in AnnouncementResponse.model_fields


def test_planning_and_announcement_group_routes_are_registered():
    planning_paths = {route.path for route in planning_router.routes}
    announcement_paths = {route.path for route in announcements_router.routes}
    assert "/planning/assignments" in planning_paths
    assert "/planning/schedule" in planning_paths
    assert "/planning/exams" in planning_paths
    assert "/announcements/options/groups" in announcement_paths
    assert "/announcements" in announcement_paths
