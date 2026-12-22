import pytest

from app.core.academic import academic_term_number


@pytest.mark.parametrize(
    ("course_semester", "academic_term"),
    [
        (1, 1),
        (2, 2),
        (3, 1),
        (4, 2),
        (5, 1),
        (6, 2),
    ],
)
def test_academic_term_number(course_semester, academic_term):
    assert academic_term_number(course_semester) == academic_term


def test_academic_term_number_rejects_zero():
    with pytest.raises(ValueError):
        academic_term_number(0)
