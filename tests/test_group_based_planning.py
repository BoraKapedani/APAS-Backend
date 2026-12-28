import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.planning import router as planning_router
from app.models.academic import CourseAssignment
from app.schemas.planning import (
    AssignmentCreate,
    AssignmentResponse,
    ExamResponse,
    ScheduleResponse,
)


def test_course_assignment_model_supports_optional_student_groups():
    assert "group_id" in CourseAssignment.__table__.columns
    assert CourseAssignment.__table__.c.group_id.nullable is True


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
    for response_schema in (AssignmentResponse, ScheduleResponse, ExamResponse):
        assert "group_id" in response_schema.model_fields
        assert "group_name" in response_schema.model_fields


def test_group_based_planning_routes_are_registered():
    planning_paths = {route.path for route in planning_router.routes}

    assert "/planning/assignments" in planning_paths
    assert "/planning/schedule" in planning_paths
    assert "/planning/exams" in planning_paths
