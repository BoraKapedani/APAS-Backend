from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.academic import StudentAcademicYear, StudentGroup, StudentGroupHistory
from app.models.entities import AcademicDirector, AcademicYear, Department, Role, Student, StudyProgram, User

router = APIRouter(prefix="/students/groups", tags=["Student Groups"])
ELIGIBLE_STATUSES = ("ACTIVE", "REPEATING")


class StudentGroupCreate(BaseModel):
    academic_year_id: int = Field(gt=0)
    program_id: int = Field(gt=0)
    study_year: int = Field(ge=1, le=8)
    name: str = Field(min_length=1, max_length=40)
    capacity: int | None = Field(default=None, gt=0)


class StudentGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    capacity: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class StudentGroupAssignmentBatch(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=500)
    reason: str | None = Field(default=None, max_length=240)


def _is_director(db: Session, user: User) -> bool:
    role = db.get(Role, user.role_id)
    return role is not None and role.name == "AcademicDirector"


def _director_department_id(db: Session, user: User) -> int:
    director = db.scalar(select(AcademicDirector).where(AcademicDirector.user_id == user.id))
    if director is None:
        raise HTTPException(status_code=403, detail="Academic director profile is not assigned to a department.")
    return director.department_id


def _ensure_program_scope(db: Session, user: User, program: StudyProgram) -> None:
    if _is_director(db, user) and program.department_id != _director_department_id(db, user):
        raise HTTPException(status_code=403, detail="You can manage groups only within your department.")


def _get_group(db: Session, group_id: int, user: User) -> StudentGroup:
    group = db.get(StudentGroup, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Student group not found.")
    program = db.get(StudyProgram, group.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study programme not found.")
    _ensure_program_scope(db, user, program)
    return group


def _serialize_group(group: StudentGroup, academic_year: str, program_name: str, student_count: int) -> dict:
    return {
        "id": group.id,
        "academic_year_id": group.academic_year_id,
        "academic_year": academic_year,
        "program_id": group.program_id,
        "program_name": program_name,
        "study_year": group.study_year,
        "name": group.name,
        "capacity": group.capacity,
        "student_count": student_count,
        "is_active": group.is_active,
        "created_at": group.created_at,
    }


@router.get("/options")
def get_group_options(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    years = db.scalars(select(AcademicYear).order_by(AcademicYear.label.desc())).all()
    program_query = select(StudyProgram, Department).join(Department, Department.id == StudyProgram.department_id)
    if _is_director(db, current_user):
        program_query = program_query.where(Department.id == _director_department_id(db, current_user))
    programs = db.execute(program_query.order_by(Department.name, StudyProgram.name)).all()
    return {
        "academic_years": [
            {"id": year.id, "label": year.label, "is_current": year.is_current}
            for year in years
        ],
        "programs": [
            {
                "id": program.id,
                "name": program.name,
                "degree_level": program.degree_level,
                "duration_years": program.duration_years,
                "department_id": department.id,
                "department_name": department.name,
            }
            for program, department in programs
        ],
    }


@router.get("")
def list_student_groups(
    academic_year_id: int | None = Query(default=None, gt=0),
    program_id: int | None = Query(default=None, gt=0),
    study_year: int | None = Query(default=None, ge=1, le=8),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    query = (
        select(
            StudentGroup,
            AcademicYear.label.label("academic_year"),
            StudyProgram.name.label("program_name"),
            func.count(StudentAcademicYear.id).label("student_count"),
        )
        .join(AcademicYear, AcademicYear.id == StudentGroup.academic_year_id)
        .join(StudyProgram, StudyProgram.id == StudentGroup.program_id)
        .outerjoin(
            StudentAcademicYear,
            StudentAcademicYear.group_id == StudentGroup.id,
        )
    )
    if academic_year_id is not None:
        query = query.where(StudentGroup.academic_year_id == academic_year_id)
    if program_id is not None:
        query = query.where(StudentGroup.program_id == program_id)
    if study_year is not None:
        query = query.where(StudentGroup.study_year == study_year)
    if _is_director(db, current_user):
        query = query.where(StudyProgram.department_id == _director_department_id(db, current_user))
    rows = db.execute(
        query.group_by(StudentGroup, AcademicYear.label, StudyProgram.name)
        .order_by(AcademicYear.label.desc(), StudyProgram.name, StudentGroup.study_year, StudentGroup.name)
    ).all()
    return [
        _serialize_group(group, year_label, program_name, count)
        for group, year_label, program_name, count in rows
    ]


def _eligible_students_query(
    academic_year_id: int,
    program_id: int,
    study_year: int,
    include_all_statuses: bool = False,
):
    query = (
        select(
            StudentAcademicYear.id.label("student_academic_year_id"),
            Student.id.label("student_id"),
            Student.student_number,
            User.full_name,
            User.email,
            StudentAcademicYear.status,
            StudentAcademicYear.group_id,
            StudentGroup.name.label("group_name"),
        )
        .join(Student, Student.id == StudentAcademicYear.student_id)
        .join(User, User.id == Student.user_id)
        .outerjoin(StudentGroup, StudentGroup.id == StudentAcademicYear.group_id)
        .where(
            StudentAcademicYear.academic_year_id == academic_year_id,
            StudentAcademicYear.program_id == program_id,
            StudentAcademicYear.study_year == study_year,
        )
    )
    if not include_all_statuses:
        query = query.where(StudentAcademicYear.status.in_(ELIGIBLE_STATUSES))
    return query


@router.get("/eligible-students")
def list_eligible_students(
    academic_year_id: int = Query(gt=0),
    program_id: int = Query(gt=0),
    study_year: int = Query(ge=1, le=8),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    program = db.get(StudyProgram, program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study programme not found.")
    _ensure_program_scope(db, current_user, program)
    academic_year = db.get(AcademicYear, academic_year_id)
    if academic_year is None:
        raise HTTPException(status_code=404, detail="Academic year not found.")
    rows = db.execute(
        _eligible_students_query(academic_year_id, program_id, study_year)
        .order_by(User.full_name, Student.student_number)
    ).mappings().all()
    return [dict(row) for row in rows]


@router.get("/{group_id}/students")
def list_group_students(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    group = _get_group(db, group_id, current_user)
    rows = db.execute(
        _eligible_students_query(
            group.academic_year_id, group.program_id, group.study_year, include_all_statuses=True
        ).where(StudentAcademicYear.group_id == group.id)
        .order_by(User.full_name, Student.student_number)
    ).mappings().all()
    return [dict(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_student_group(
    payload: StudentGroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Group name cannot be empty.")
    academic_year = db.get(AcademicYear, payload.academic_year_id)
    if academic_year is None:
        raise HTTPException(status_code=404, detail="Academic year not found.")
    program = db.get(StudyProgram, payload.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study programme not found.")
    _ensure_program_scope(db, current_user, program)
    if program.duration_years is not None and payload.study_year > program.duration_years:
        raise HTTPException(status_code=422, detail="Study year exceeds the duration of this programme.")
    group = StudentGroup(
        academic_year_id=academic_year.id,
        program_id=program.id,
        study_year=payload.study_year,
        name=name,
        capacity=payload.capacity,
        created_by_user_id=current_user.id,
    )
    db.add(group)
    try:
        db.commit()
        db.refresh(group)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A group with this name already exists for the selected programme, year and academic year.") from exc
    return _serialize_group(group, academic_year.label, program.name, 0)


@router.patch("/{group_id}")
def update_student_group(
    group_id: int,
    payload: StudentGroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    group = _get_group(db, group_id, current_user)
    changes = payload.model_fields_set
    if "name" in changes:
        name = (payload.name or "").strip()
        if not name:
            raise HTTPException(status_code=422, detail="Group name cannot be empty.")
        group.name = name
    if "capacity" in changes:
        current_count = db.scalar(
            select(func.count(StudentAcademicYear.id)).where(StudentAcademicYear.group_id == group.id)
        ) or 0
        if payload.capacity is not None and payload.capacity < current_count:
            raise HTTPException(status_code=409, detail="Group capacity cannot be lower than its current student count.")
        group.capacity = payload.capacity
    if "is_active" in changes:
        if payload.is_active is False:
            current_count = db.scalar(
                select(func.count(StudentAcademicYear.id)).where(StudentAcademicYear.group_id == group.id)
            ) or 0
            if current_count:
                raise HTTPException(status_code=409, detail="Move students out of this group before archiving it.")
        group.is_active = bool(payload.is_active)
    try:
        db.commit()
        db.refresh(group)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A group with this name already exists for this programme, year and academic year.") from exc
    program = db.get(StudyProgram, group.program_id)
    year = db.get(AcademicYear, group.academic_year_id)
    count = db.scalar(select(func.count(StudentAcademicYear.id)).where(StudentAcademicYear.group_id == group.id)) or 0
    return _serialize_group(group, year.label, program.name, count)


@router.post("/{group_id}/assignments")
def assign_students_to_group(
    group_id: int,
    payload: StudentGroupAssignmentBatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    group = _get_group(db, group_id, current_user)
    if not group.is_active:
        raise HTTPException(status_code=409, detail="This group is archived and cannot receive students.")
    if len(payload.student_ids) != len(set(payload.student_ids)):
        raise HTTPException(status_code=422, detail="The selected student list contains duplicate IDs.")
    rows = db.scalars(
        select(StudentAcademicYear).where(
            StudentAcademicYear.student_id.in_(payload.student_ids),
            StudentAcademicYear.academic_year_id == group.academic_year_id,
            StudentAcademicYear.program_id == group.program_id,
            StudentAcademicYear.study_year == group.study_year,
            StudentAcademicYear.status.in_(ELIGIBLE_STATUSES),
        )
    ).all()
    found_ids = {row.student_id for row in rows}
    missing_ids = set(payload.student_ids) - found_ids
    if missing_ids:
        raise HTTPException(status_code=422, detail="Some selected students do not have an active academic record for this group's academic year, programme and study year.")
    current_count = db.scalar(
        select(func.count(StudentAcademicYear.id)).where(StudentAcademicYear.group_id == group.id)
    ) or 0
    incoming_count = sum(1 for row in rows if row.group_id != group.id)
    if group.capacity is not None and current_count + incoming_count > group.capacity:
        raise HTTPException(status_code=409, detail="The selected students exceed this group's capacity.")
    changed = []
    try:
        for row in rows:
            if row.group_id == group.id:
                continue
            previous_group_id = row.group_id
            db.add(StudentGroupHistory(
                student_academic_year_id=row.id,
                previous_group_id=previous_group_id,
                new_group_id=group.id,
                changed_by_user_id=current_user.id,
                reason=(payload.reason or "Student assigned to a group").strip() or None,
            ))
            row.group_id = group.id
            changed.append(row.student_id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Group assignment could not be saved. No students were moved.") from exc
    return {"assigned": len(changed), "student_ids": changed, "group_id": group.id}


@router.delete("/{group_id}/students/{student_id}")
def remove_student_from_group(
    group_id: int,
    student_id: int,
    reason: str | None = Query(default=None, max_length=240),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    group = _get_group(db, group_id, current_user)
    row = db.scalar(
        select(StudentAcademicYear).where(
            StudentAcademicYear.student_id == student_id,
            StudentAcademicYear.academic_year_id == group.academic_year_id,
            StudentAcademicYear.program_id == group.program_id,
            StudentAcademicYear.study_year == group.study_year,
            StudentAcademicYear.group_id == group.id,
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Student is not assigned to this group.")
    db.add(StudentGroupHistory(
        student_academic_year_id=row.id,
        previous_group_id=group.id,
        new_group_id=None,
        changed_by_user_id=current_user.id,
        reason=(reason or "Student removed from group").strip() or None,
    ))
    row.group_id = None
    db.commit()
    return {"removed": True, "student_id": student_id, "group_id": group.id}


@router.get("/{group_id}/history")
def get_group_assignment_history(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "AcademicDirector")),
):
    group = _get_group(db, group_id, current_user)
    previous_group = aliased(StudentGroup)
    next_group = aliased(StudentGroup)
    rows = db.execute(
        select(
            StudentGroupHistory.id,
            Student.student_number,
            User.full_name,
            StudentGroupHistory.previous_group_id,
            previous_group.name.label("previous_group_name"),
            StudentGroupHistory.new_group_id,
            next_group.name.label("new_group_name"),
            StudentGroupHistory.reason,
            StudentGroupHistory.changed_at,
            StudentGroupHistory.changed_by_user_id,
        )
        .join(StudentAcademicYear, StudentAcademicYear.id == StudentGroupHistory.student_academic_year_id)
        .join(Student, Student.id == StudentAcademicYear.student_id)
        .join(User, User.id == Student.user_id)
        .outerjoin(previous_group, previous_group.id == StudentGroupHistory.previous_group_id)
        .outerjoin(next_group, next_group.id == StudentGroupHistory.new_group_id)
        .where(
            StudentAcademicYear.academic_year_id == group.academic_year_id,
            or_(
                StudentGroupHistory.previous_group_id == group.id,
                StudentGroupHistory.new_group_id == group.id,
            ),
        )
        .order_by(StudentGroupHistory.changed_at.desc())
    ).mappings().all()
    return [dict(row) for row in rows]
