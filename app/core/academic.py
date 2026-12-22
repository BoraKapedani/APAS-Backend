"""Shared academic-term helpers."""

def academic_term_number(course_semester_number: int) -> int:
    """Map a curriculum semester (1..N) to its academic-year term (1 or 2).

    Courses.semester_number is the position in the study programme (for
    example 1..6), while Semesters.number is the term within an academic year.
    Odd curriculum semesters belong to term 1; even ones belong to term 2.
    """
    if course_semester_number < 1:
        raise ValueError("Course semester number must be a positive integer.")
    return 1 if course_semester_number % 2 else 2
