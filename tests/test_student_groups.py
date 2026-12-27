import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.student_groups import (
    StudentGroupAssignmentBatch,
    StudentGroupCreate,
    router as student_groups_router,
)


def test_student_group_routes_are_registered():
    paths = {route.path for route in student_groups_router.routes}
    assert "/students/groups/options" in paths
    assert "/students/groups/eligible-students" in paths
    assert "/students/groups" in paths
    assert "/students/groups/{group_id}/assignments" in paths
    assert "/students/groups/{group_id}/students/{student_id}" in paths
    assert "/students/groups/{group_id}/history" in paths


def test_student_group_create_accepts_named_group_and_optional_capacity():
    payload = StudentGroupCreate(
        academic_year_id=3,
        program_id=7,
        study_year=1,
        name="Grupi A",
        capacity=30,
    )
    assert payload.name == "Grupi A"
    assert payload.capacity == 30


def test_student_group_create_rejects_invalid_capacity_and_study_year():
    with pytest.raises(ValidationError):
        StudentGroupCreate(academic_year_id=3, program_id=7, study_year=1, name="A", capacity=0)
    with pytest.raises(ValidationError):
        StudentGroupCreate(academic_year_id=3, program_id=7, study_year=0, name="A")


def test_student_group_assignment_batch_requires_student_ids():
    with pytest.raises(ValidationError):
        StudentGroupAssignmentBatch(student_ids=[])
    assert StudentGroupAssignmentBatch(student_ids=[11, 12]).student_ids == [11, 12]
