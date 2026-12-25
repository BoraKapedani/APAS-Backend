import pytest

from app.api.v1.endpoints.enrollments import (
    parse_historical_enrollment_csv,
    router as enrollments_router,
)


def test_historical_enrollment_import_route_is_registered():
    paths = {route.path for route in enrollments_router.routes}
    assert "/enrollments/import-history" in paths


def test_historical_enrollment_csv_accepts_valid_rows_and_utf8_bom():
    csv_data = (
        "\\ufeffstudent_number,course_code,academic_year,semester_number\\n"
        "IE-2020-001,IE101,2020-2021,1\\n"
        "IE-2020-001,IE102,2020-2021,2\\n"
    ).encode("utf-8")
    assert parse_historical_enrollment_csv(csv_data) == [
        ("IE-2020-001", "IE101", "2020-2021", 1),
        ("IE-2020-001", "IE102", "2020-2021", 2),
    ]


@pytest.mark.parametrize(
    "csv_data",
    [
        b"student_number,course_code,academic_year\\nIE-1,IE101,2020-2021\\n",
        b"student_number,course_code,academic_year,semester_number\\n",
        b"student_number,course_code,academic_year,semester_number\\nIE-1,,2020-2021,1\\n",
        b"student_number,course_code,academic_year,semester_number\\nIE-1,IE101,2020-2021,3\\n",
        b"student_number,course_code,academic_year,semester_number\\nIE-1,IE101,2020-2021,first\\n",
    ],
)
def test_historical_enrollment_csv_rejects_invalid_rows(csv_data):
    with pytest.raises(ValueError):
        parse_historical_enrollment_csv(csv_data)


def test_historical_enrollment_csv_rejects_duplicate_enrollments():
    csv_data = (
        "student_number,course_code,academic_year,semester_number\\n"
        "IE-2020-001,IE101,2020-2021,1\\n"
        "IE-2020-001,IE101,2020-2021,1\\n"
    ).encode("utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        parse_historical_enrollment_csv(csv_data)


def test_historical_enrollment_csv_limits_batch_size():
    rows = ["student_number,course_code,academic_year,semester_number"]
    rows.extend(
        f"IE-{number},IE101,2020-2021,1"
        for number in range(501)
    )
    with pytest.raises(ValueError, match="500"):
        parse_historical_enrollment_csv("\\n".join(rows).encode("utf-8"))
