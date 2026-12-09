from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.entities import AcademicYear, Course, Semester, User
from app.schemas.catalog import CourseCatalogItem, SemesterCatalogItem

router = APIRouter(tags=["Academic Catalog"])


@router.get("/courses", response_model=list[CourseCatalogItem])
def list_courses(
    program_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    statement = select(Course).order_by(Course.program_id, Course.semester_number, Course.name)
    if program_id is not None:
        statement = statement.where(Course.program_id == program_id)
    courses = db.scalars(statement).all()
    return [
        CourseCatalogItem(
            id=item.id,
            program_id=item.program_id,
            code=item.code,
            name=item.name,
            credits=item.credits,
            semester_number=item.semester_number,
        )
        for item in courses
    ]


@router.get("/semesters", response_model=list[SemesterCatalogItem])
def list_semesters(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    rows = db.execute(
        select(Semester, AcademicYear)
        .join(AcademicYear, Semester.academic_year_id == AcademicYear.id)
        .order_by(AcademicYear.label.desc(), Semester.number)
    ).all()
    return [
        SemesterCatalogItem(
            id=semester.id,
            academic_year_id=year.id,
            academic_year=year.label,
            number=semester.number,
            is_current=year.is_current,
        )
        for semester, year in rows
    ]
