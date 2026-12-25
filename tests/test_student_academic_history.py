import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.student_history import (
    StudentAcademicYearCreate,
    parse_academic_year_label,
    router as student_history_router,
)
from app.models.academic import StudentAcademicYear


def test_student_academic_history_routes_are_registered():
    paths = {route.path for route in student_history_router.routes}
    assert "/students/academic-groups" in paths
    assert "/students/academic-history" in paths
    assert "/students/academic-history/import" in paths
    assert "/students/{student_id}/academic-history" in paths


def test_student_academic_year_payload_accepts_valid_progress_record():
    payload = StudentAcademicYearCreate(
        student_id=10,
        academic_year_id=3,
        program_id=2,
        study_year=2,
        status="ACTIVE",
    )
    assert payload.student_id == 10
    assert payload.study_year == 2


def test_student_academic_year_payload_rejects_invalid_study_year():
    with pytest.raises(ValidationError):
        StudentAcademicYearCreate(
            student_id=10,
            academic_year_id=3,
            study_year=0,
        )


def test_student_academic_year_model_preserves_one_record_per_year():
    constraints = StudentAcademicYear.__table__.constraints
    unique_columns = {
        tuple(column.name for column in constraint.columns)
        for constraint in constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    }
    assert ("student_id", "academic_year_id") in unique_columns



def test_academic_year_label_accepts_consecutive_calendar_years():
    assert parse_academic_year_label("2020-2021") == 2020


@pytest.mark.parametrize("label", ["2020", "2020/2021", "2020-2022", "abc-2021", "  "])
def test_academic_year_label_rejects_invalid_ranges(label):
    with pytest.raises(ValueError):
        parse_academic_year_label(label)
