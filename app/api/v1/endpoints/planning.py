from datetime import date, time
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from app.api.v1.deps import get_current_user, require_roles
from app.core.academic import academic_term_number
from app.db.session import get_db
from app.models.academic import (
    AcademicExam,
    AcademicSchedule,
    CourseAssignment,
    Enrollment,
    StudentAcademicYear,
    StudentGroup,
)
from app.models.entities import (
    AcademicDirector,
    AcademicYear,
    Course,
    Department,
    Professor,
    Role,
    Semester,
    Student,
    StudyProgram,
    User,
)
from app.schemas.planning import (
    AssignmentCreate,
    AssignmentResponse,
    ExamCreate,
    ExamResponse,
    ExamStatusUpdate,
    ExamUpdate,
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
)

router = APIRouter(prefix="/planning", tags=["Academic Planning"])
logger = logging.getLogger(__name__)

DAYS = {
    1: "E Hënë",
    2: "E Martë",
    3: "E Mërkurë",
    4: "E Enjte",
    5: "E Premte",
    6: "E Shtunë",
    7: "E Diel",
}


def _role_name(db: Session, user: User) -> str:
    role = db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="User role was not found.")
    return role.name


def _professor(db: Session, user: User) -> Professor:
    professor = db.scalar(select(Professor).where(Professor.user_id == user.id))
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor profile not found.")
    return professor


def _director(db: Session, user: User) -> AcademicDirector:
    director = db.scalar(
        select(AcademicDirector).where(AcademicDirector.user_id == user.id)
    )
    if director is None:
        raise HTTPException(
            status_code=403,
            detail="Academic Director profile is not assigned to a department.",
        )
    return director


def _assignment_query():
    has_schedule = (
        select(AcademicSchedule.id)
        .where(AcademicSchedule.course_assignment_id == CourseAssignment.id)
        .exists()
    )
    has_exam = (
        select(AcademicExam.id)
        .where(AcademicExam.course_assignment_id == CourseAssignment.id)
        .exists()
    )
    return (
        select(
            CourseAssignment,
            Professor,
            User,
            Course,
            Semester,
            AcademicYear,
            StudentGroup,
            case((has_schedule, 1), else_=0).label("has_schedule_records"),
            case((has_exam, 1), else_=0).label("has_exam_records"),
        )
        .join(Professor, Professor.id == CourseAssignment.professor_id)
        .join(User, User.id == Professor.user_id)
        .join(Course, Course.id == CourseAssignment.course_id)
        .join(Semester, Semester.id == CourseAssignment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(StudentGroup, StudentGroup.id == CourseAssignment.group_id)
    )


def _assignment_response(row) -> AssignmentResponse:
    (
        assignment, professor, user, course, semester, year, group,
        has_schedule_records, has_exam_records,
    ) = row
    return AssignmentResponse(
        id=assignment.id,
        professor_id=professor.id,
        professor_name=user.full_name,
        course_id=course.id,
        course_code=course.code,
        course_name=course.name,
        semester_id=semester.id,
        semester_number=semester.number,
        academic_year=year.label,
        group_id=group.id if group else None,
        group_name=group.name if group else None,
        has_linked_records=bool(has_schedule_records or has_exam_records),
    )


def _get_assignment(db: Session, assignment_id: int) -> CourseAssignment:
    assignment = db.get(CourseAssignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Course assignment not found.")
    return assignment


def _ensure_assignment_scope(
    db: Session, user: User, assignment: CourseAssignment, role_name: str | None = None
) -> None:
    role_name = role_name or _role_name(db, user)
    if role_name == "Administrator":
        return
    course = db.get(Course, assignment.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    program = db.get(StudyProgram, course.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Study program not found.")

    if role_name == "AcademicDirector":
        director = _director(db, user)
        if program.department_id != director.department_id:
            raise HTTPException(
                status_code=403,
                detail="This course is outside your department.",
            )
        return
    if role_name == "Professor":
        professor = _professor(db, user)
        if assignment.professor_id != professor.id:
            raise HTTPException(
                status_code=403,
                detail="This assignment does not belong to you.",
            )
        return
    raise HTTPException(status_code=403, detail="You cannot access this assignment.")


def _schedule_query():
    return (
        select(
            AcademicSchedule,
            CourseAssignment,
            Course,
            Professor,
            User,
            Semester,
            AcademicYear,
            StudentGroup,
        )
        .join(
            CourseAssignment,
            CourseAssignment.id == AcademicSchedule.course_assignment_id,
        )
        .join(Course, Course.id == CourseAssignment.course_id)
        .join(Professor, Professor.id == CourseAssignment.professor_id)
        .join(User, User.id == Professor.user_id)
        .join(Semester, Semester.id == CourseAssignment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(StudentGroup, StudentGroup.id == CourseAssignment.group_id)
    )


def _schedule_response(row) -> ScheduleResponse:
    schedule, assignment, course, professor, user, semester, year, group = row
    return ScheduleResponse(
        id=schedule.id,
        assignment_id=assignment.id,
        course_id=course.id,
        course_code=course.code,
        course_name=course.name,
        professor_name=user.full_name,
        semester_id=semester.id,
        semester_number=semester.number,
        academic_year=year.label,
        group_id=group.id if group else None,
        group_name=group.name if group else None,
        day_of_week=schedule.day_of_week,
        start_time=schedule.start_time,
        end_time=schedule.end_time,
        room=schedule.room,
        session_type=schedule.session_type,
    )


def _exam_query():
    return (
        select(
            AcademicExam,
            CourseAssignment,
            Course,
            Professor,
            User,
            Semester,
            AcademicYear,
            StudentGroup,
        )
        .join(
            CourseAssignment,
            CourseAssignment.id == AcademicExam.course_assignment_id,
        )
        .join(Course, Course.id == CourseAssignment.course_id)
        .join(Professor, Professor.id == CourseAssignment.professor_id)
        .join(User, User.id == Professor.user_id)
        .join(Semester, Semester.id == CourseAssignment.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .outerjoin(StudentGroup, StudentGroup.id == CourseAssignment.group_id)
    )


def _exam_response(row) -> ExamResponse:
    exam, assignment, course, professor, user, semester, year, group = row
    return ExamResponse(
        id=exam.id,
        assignment_id=assignment.id,
        course_id=course.id,
        course_code=course.code,
        course_name=course.name,
        professor_name=user.full_name,
        semester_id=semester.id,
        semester_number=semester.number,
        academic_year=year.label,
        group_id=group.id if group else None,
        group_name=group.name if group else None,
        exam_type=exam.exam_type,
        exam_date=exam.exam_date,
        start_time=exam.start_time,
        end_time=exam.end_time,
        room=exam.room,
        notes=exam.notes,
        status=exam.status,
    )


def _has_time_overlap(
    db: Session,
    model,
    assignment: CourseAssignment,
    event_date: date | None,
    day_of_week: int | None,
    start_time: time,
    end_time: time,
    room: str,
    exclude_id: int | None = None,
) -> bool:
    query = (
        select(model.id)
        .join(
            CourseAssignment,
            CourseAssignment.id == model.course_assignment_id,
        )
        .where(
            CourseAssignment.semester_id == assignment.semester_id,
            model.start_time < end_time,
            model.end_time > start_time,
        )
    )
    if model is AcademicSchedule:
        query = query.where(
            model.is_active == True,
            model.day_of_week == day_of_week,
        )
    else:
        query = query.where(
            model.exam_date == event_date,
            model.status != "CANCELLED",
        )
    if exclude_id is not None:
        query = query.where(model.id != exclude_id)

    # A room and a professor cannot be double-booked, regardless of group.
    if db.scalar(query.where(model.room == room).limit(1)) is not None:
        return True
    if db.scalar(
        query.where(CourseAssignment.professor_id == assignment.professor_id).limit(1)
    ) is not None:
        return True

    # Resolve the target class membership from its group when available.
    academic_year_id = db.scalar(
        select(Semester.academic_year_id).where(Semester.id == assignment.semester_id)
    )
    target_student_ids = (
        select(StudentAcademicYear.student_id).where(
            StudentAcademicYear.group_id == assignment.group_id,
            StudentAcademicYear.academic_year_id == academic_year_id,
        )
        if assignment.group_id is not None
        else select(Enrollment.student_id).where(
            Enrollment.course_id == assignment.course_id,
            Enrollment.semester_id == assignment.semester_id,
        )
    )

    other_assignment = aliased(CourseAssignment)
    other_group_member = (
        select(StudentAcademicYear.id)
        .where(
            StudentAcademicYear.student_id.in_(target_student_ids),
            StudentAcademicYear.group_id == other_assignment.group_id,
            StudentAcademicYear.academic_year_id == academic_year_id,
        )
        .exists()
    )
    other_course_enrollment = (
        select(Enrollment.id)
        .where(
            Enrollment.student_id.in_(target_student_ids),
            Enrollment.course_id == other_assignment.course_id,
            Enrollment.semester_id == other_assignment.semester_id,
        )
        .exists()
    )

    student_conflicts = (
        select(model.id)
        .join(other_assignment, other_assignment.id == model.course_assignment_id)
        .where(
            other_assignment.semester_id == assignment.semester_id,
            model.start_time < end_time,
            model.end_time > start_time,
            or_(
                and_(other_assignment.group_id.is_(None), other_course_enrollment),
                and_(other_assignment.group_id.is_not(None), other_group_member),
            ),
        )
    )
    if model is AcademicSchedule:
        student_conflicts = student_conflicts.where(
            model.is_active == True,
            model.day_of_week == day_of_week,
        )
    else:
        student_conflicts = student_conflicts.where(
            model.exam_date == event_date,
            model.status != "CANCELLED",
        )
    if exclude_id is not None:
        student_conflicts = student_conflicts.where(model.id != exclude_id)
    return db.scalar(student_conflicts.limit(1)) is not None

def _validate_assignment_payload(
    db: Session, professor_id: int, course_id: int, semester_id: int
) -> tuple[Professor, Course, Semester]:
    professor = db.get(Professor, professor_id)
    course = db.get(Course, course_id)
    semester = db.get(Semester, semester_id)
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor not found.")
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    if semester is None:
        raise HTTPException(status_code=404, detail="Semester not found.")
    expected_term = academic_term_number(course.semester_number)
    if semester.number != expected_term:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Course curriculum semester {course.semester_number} belongs "
                f"to academic-year semester {expected_term}, not {semester.number}."
            ),
        )
    return professor, course, semester


@router.get("/options")
def get_planning_options(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    role = _role_name(db, current_user)

    # Keep each query separate so one missing/incompatible table does not
    # hide which part of the planning options failed.
    def load_rows(stage: str, statement):
        try:
            return db.execute(statement).all()
        except SQLAlchemyError as exc:
            logger.exception("Failed loading planning options stage: %s", stage)
            raise HTTPException(
                status_code=500,
                detail=f"Planning options could not load {stage}. Check the backend log.",
            ) from exc

    professors_query = (
        select(Professor.id, User.full_name, Professor.department_id)
        .join(User, User.id == Professor.user_id)
        .where(User.is_active == True)
    )
    courses_query = (
        select(
            Course.id,
            Course.program_id,
            StudyProgram.name,
            StudyProgram.department_id,
            Course.code,
            Course.name,
            Course.credits,
            Course.semester_number,
        )
        .join(StudyProgram, StudyProgram.id == Course.program_id)
    )
    semesters_query = (
        select(
            Semester.id,
            Semester.academic_year_id,
            AcademicYear.label,
            Semester.number,
            AcademicYear.is_current,
        )
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
    )

    groups_query = (
        select(
            StudentGroup.id,
            StudentGroup.academic_year_id,
            AcademicYear.label,
            StudentGroup.program_id,
            StudyProgram.name,
            StudentGroup.study_year,
            StudentGroup.name,
        )
        .join(AcademicYear, AcademicYear.id == StudentGroup.academic_year_id)
        .join(StudyProgram, StudyProgram.id == StudentGroup.program_id)
        .where(StudentGroup.is_active == True)
    )

    if role == "AcademicDirector":
        director = _director(db, current_user)
        professors_query = professors_query.where(
            Professor.department_id == director.department_id
        )
        courses_query = courses_query.where(
            StudyProgram.department_id == director.department_id
        )
        groups_query = groups_query.where(
            StudyProgram.department_id == director.department_id
        )

    professors = load_rows(
        "professors", professors_query.order_by(User.full_name)
    )
    courses = load_rows(
        "courses",
        courses_query.order_by(
            StudyProgram.name, Course.semester_number, Course.name
        ),
    )
    semesters = load_rows(
        "semesters",
        semesters_query.order_by(AcademicYear.label.desc(), Semester.number),
    )
    groups = load_rows(
        "student groups",
        groups_query.order_by(AcademicYear.label.desc(), StudyProgram.name, StudentGroup.study_year, StudentGroup.name),
    )

    return {
        "professors": [
            {
                "id": professor_id,
                "full_name": full_name,
                "department_id": department_id,
            }
            for professor_id, full_name, department_id in professors
        ],
        "courses": [
            {
                "id": course_id,
                "program_id": program_id,
                "program_name": program_name,
                "department_id": department_id,
                "code": code,
                "name": course_name,
                "credits": credits,
                "semester_number": semester_number,
            }
            for (
                course_id,
                program_id,
                program_name,
                department_id,
                code,
                course_name,
                credits,
                semester_number,
            ) in courses
        ],
        "semesters": [
            {
                "id": semester_id,
                "academic_year_id": academic_year_id,
                "academic_year": academic_year,
                "number": semester_number,
                "is_current": is_current,
            }
            for (
                semester_id,
                academic_year_id,
                academic_year,
                semester_number,
                is_current,
            ) in semesters
        ],
        "groups": [
            {
                "id": group_id,
                "academic_year_id": academic_year_id,
                "academic_year": academic_year,
                "program_id": program_id,
                "program_name": program_name,
                "study_year": study_year,
                "name": group_name,
            }
            for (
                group_id,
                academic_year_id,
                academic_year,
                program_id,
                program_name,
                study_year,
                group_name,
            ) in groups
        ],
    }

@router.get("/assignments", response_model=list[AssignmentResponse])
def list_assignments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _role_name(db, current_user)
    query = _assignment_query()
    if role == "Professor":
        professor = _professor(db, current_user)
        query = query.where(CourseAssignment.professor_id == professor.id)
    elif role == "AcademicDirector":
        director = _director(db, current_user)
        department_programs = select(StudyProgram.id).where(
            StudyProgram.department_id == director.department_id
        )
        query = query.where(Course.program_id.in_(department_programs))
    elif role != "Administrator":
        raise HTTPException(status_code=403, detail="You cannot view course assignments.")

    rows = db.execute(
        query.order_by(AcademicYear.label.desc(), Semester.number, Course.name)
    ).all()
    return [_assignment_response(row) for row in rows]


@router.post(
    "/assignments",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_assignment(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    role = _role_name(db, current_user)
    professor, course, semester = _validate_assignment_payload(
        db, payload.professor_id, payload.course_id, payload.semester_id
    )
    if role == "AcademicDirector":
        director = _director(db, current_user)
        program = db.get(StudyProgram, course.program_id)
        if program is None or program.department_id != director.department_id:
            raise HTTPException(
                status_code=403,
                detail="You can assign courses only within your department.",
            )
        if professor.department_id != director.department_id:
            raise HTTPException(
                status_code=403,
                detail="You can assign only professors from your department.",
            )

    group = None
    if payload.group_id is not None:
        group = db.get(StudentGroup, payload.group_id)
        if group is None:
            raise HTTPException(status_code=404, detail="Student group not found.")
        if not group.is_active:
            raise HTTPException(status_code=409, detail="Cannot assign a course to an archived group.")
        if group.program_id != course.program_id:
            raise HTTPException(status_code=422, detail="The selected group belongs to a different study programme.")
        if group.academic_year_id != semester.academic_year_id:
            raise HTTPException(status_code=422, detail="The selected group belongs to a different academic year.")

    existing = db.scalar(
        select(CourseAssignment).where(
            CourseAssignment.professor_id == professor.id,
            CourseAssignment.course_id == course.id,
            CourseAssignment.semester_id == semester.id,
            CourseAssignment.group_id == payload.group_id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="This professor is already assigned to this course and semester.")

    assignment = CourseAssignment(
        professor_id=professor.id,
        course_id=course.id,
        semester_id=semester.id,
        group_id=payload.group_id,
    )
    db.add(assignment)
    try:
        db.commit()
        db.refresh(assignment)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The course assignment already exists.")
    row = db.execute(
        _assignment_query().where(CourseAssignment.id == assignment.id)
    ).one()
    return _assignment_response(row)


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    assignment = _get_assignment(db, assignment_id)
    _ensure_assignment_scope(db, current_user, assignment)
    has_schedule = db.scalar(
        select(AcademicSchedule.id).where(
            AcademicSchedule.course_assignment_id == assignment.id
        ).limit(1)
    )
    has_exam = db.scalar(
        select(AcademicExam.id).where(
            AcademicExam.course_assignment_id == assignment.id
        ).limit(1)
    )
    if has_schedule is not None or has_exam is not None:
        raise HTTPException(
            status_code=409,
            detail="This assignment has linked timetable or exam records and cannot be deleted. Linked records are retained to preserve academic history.",
        )
    db.delete(assignment)
    db.commit()
    return None


@router.get("/schedule", response_model=list[ScheduleResponse])
def list_schedule(
    semester_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _role_name(db, current_user)
    query = _schedule_query().where(AcademicSchedule.is_active == True)
    if semester_id is not None:
        query = query.where(CourseAssignment.semester_id == semester_id)

    if role == "Student":
        student = db.scalar(select(Student).where(Student.user_id == current_user.id))
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        enrollment_filter = select(Enrollment.id).where(
            Enrollment.student_id == student.id,
            Enrollment.course_id == CourseAssignment.course_id,
            Enrollment.semester_id == CourseAssignment.semester_id,
        )
        group_membership = select(StudentAcademicYear.id).where(
            StudentAcademicYear.student_id == student.id,
            StudentAcademicYear.group_id == CourseAssignment.group_id,
            StudentAcademicYear.academic_year_id == Semester.academic_year_id,
        )
        query = query.where(
            or_(
                and_(CourseAssignment.group_id.is_not(None), group_membership.exists()),
                and_(CourseAssignment.group_id.is_(None), enrollment_filter.exists()),
            )
        )
    elif role == "Professor":
        professor = _professor(db, current_user)
        query = query.where(CourseAssignment.professor_id == professor.id)
    elif role == "AcademicDirector":
        director = _director(db, current_user)
        program_ids = select(StudyProgram.id).where(
            StudyProgram.department_id == director.department_id
        )
        query = query.where(Course.program_id.in_(program_ids))
    elif role != "Administrator":
        raise HTTPException(status_code=403, detail="You cannot view the timetable.")

    rows = db.execute(
        query.order_by(AcademicYear.label.desc(), Semester.number, AcademicSchedule.day_of_week, AcademicSchedule.start_time)
    ).all()
    return [_schedule_response(row) for row in rows]


@router.post(
    "/schedule",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    assignment = _get_assignment(db, payload.assignment_id)
    _ensure_assignment_scope(db, current_user, assignment)
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time.")
    if _has_time_overlap(
        db, AcademicSchedule, assignment, None, payload.day_of_week,
        payload.start_time, payload.end_time, payload.room.strip()
    ):
        raise HTTPException(
            status_code=409,
            detail="The room or professor already has a timetable session during this time.",
        )

    schedule = AcademicSchedule(
        course_assignment_id=assignment.id,
        day_of_week=payload.day_of_week,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room.strip(),
        session_type=payload.session_type,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    row = db.execute(
        _schedule_query().where(AcademicSchedule.id == schedule.id)
    ).one()
    return _schedule_response(row)


@router.put("/schedule/{schedule_id}", response_model=ScheduleResponse)
def update_schedule(
    schedule_id: int,
    payload: ScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    schedule = db.get(AcademicSchedule, schedule_id)
    if schedule is None or not schedule.is_active:
        raise HTTPException(status_code=404, detail="Schedule session not found.")
    assignment = _get_assignment(db, schedule.course_assignment_id)
    _ensure_assignment_scope(db, current_user, assignment)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is not None:
            setattr(schedule, field, value)
    if schedule.end_time <= schedule.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time.")
    if _has_time_overlap(
        db, AcademicSchedule, assignment, None, schedule.day_of_week,
        schedule.start_time, schedule.end_time, schedule.room, schedule.id
    ):
        raise HTTPException(
            status_code=409,
            detail="The room or professor already has a timetable session during this time.",
        )
    db.commit()
    db.refresh(schedule)
    row = db.execute(
        _schedule_query().where(AcademicSchedule.id == schedule.id)
    ).one()
    return _schedule_response(row)


@router.delete("/schedule/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    schedule = db.get(AcademicSchedule, schedule_id)
    if schedule is None or not schedule.is_active:
        raise HTTPException(status_code=404, detail="Schedule session not found.")
    assignment = _get_assignment(db, schedule.course_assignment_id)
    _ensure_assignment_scope(db, current_user, assignment)
    schedule.is_active = False
    db.commit()
    return None


@router.get("/exams", response_model=list[ExamResponse])
def list_exams(
    semester_id: int | None = Query(default=None, gt=0),
    from_date: date | None = None,
    to_date: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _role_name(db, current_user)
    query = _exam_query()
    if semester_id is not None:
        query = query.where(CourseAssignment.semester_id == semester_id)
    if from_date is not None:
        query = query.where(AcademicExam.exam_date >= from_date)
    if to_date is not None:
        query = query.where(AcademicExam.exam_date <= to_date)
    if from_date is not None and to_date is not None and to_date < from_date:
        raise HTTPException(status_code=422, detail="to_date must not be earlier than from_date.")

    if role == "Student":
        student = db.scalar(select(Student).where(Student.user_id == current_user.id))
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        enrollment_filter = select(Enrollment.id).where(
            Enrollment.student_id == student.id,
            Enrollment.course_id == CourseAssignment.course_id,
            Enrollment.semester_id == CourseAssignment.semester_id,
        )
        group_membership = select(StudentAcademicYear.id).where(
            StudentAcademicYear.student_id == student.id,
            StudentAcademicYear.group_id == CourseAssignment.group_id,
            StudentAcademicYear.academic_year_id == Semester.academic_year_id,
        )
        query = query.where(
            or_(
                and_(CourseAssignment.group_id.is_not(None), group_membership.exists()),
                and_(CourseAssignment.group_id.is_(None), enrollment_filter.exists()),
            ),
            AcademicExam.status == "PUBLISHED",
        )
    elif role == "Professor":
        professor = _professor(db, current_user)
        query = query.where(
            CourseAssignment.professor_id == professor.id,
            AcademicExam.status != "CANCELLED",
        )
    elif role == "AcademicDirector":
        director = _director(db, current_user)
        program_ids = select(StudyProgram.id).where(
            StudyProgram.department_id == director.department_id
        )
        query = query.where(Course.program_id.in_(program_ids))
    elif role != "Administrator":
        raise HTTPException(status_code=403, detail="You cannot view exams.")

    rows = db.execute(
        query.order_by(AcademicExam.exam_date, AcademicExam.start_time, Course.name)
    ).all()
    return [_exam_response(row) for row in rows]


@router.post(
    "/exams",
    response_model=ExamResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_exam(
    payload: ExamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    assignment = _get_assignment(db, payload.assignment_id)
    role = _role_name(db, current_user)
    _ensure_assignment_scope(db, current_user, assignment, role)
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time.")
    if payload.exam_date < date.today():
        raise HTTPException(status_code=422, detail="Exam date cannot be in the past.")
    if _has_time_overlap(
        db, AcademicExam, assignment, payload.exam_date, None,
        payload.start_time, payload.end_time, payload.room.strip()
    ):
        raise HTTPException(
            status_code=409,
            detail="The room or professor already has an exam during this time.",
        )

    exam = AcademicExam(
        course_assignment_id=assignment.id,
        exam_type=payload.exam_type,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        status="DRAFT",
        created_by_user_id=current_user.id,
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    row = db.execute(_exam_query().where(AcademicExam.id == exam.id)).one()
    return _exam_response(row)


@router.put("/exams/{exam_id}", response_model=ExamResponse)
def update_exam(
    exam_id: int,
    payload: ExamUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = _role_name(db, current_user)
    if role not in {"Professor", "Administrator", "AcademicDirector"}:
        raise HTTPException(status_code=403, detail="You cannot edit exams.")
    exam = db.get(AcademicExam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found.")
    assignment = _get_assignment(db, exam.course_assignment_id)
    _ensure_assignment_scope(db, current_user, assignment, role)
    if role == "Professor" and exam.status != "DRAFT":
        raise HTTPException(status_code=403, detail="You can edit only your draft exams.")
    if exam.status == "CANCELLED":
        raise HTTPException(status_code=409, detail="A cancelled exam cannot be edited.")

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(exam, field, value.strip() if field in {"room", "notes"} and value else value)
    if exam.end_time <= exam.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time.")
    if exam.exam_date < date.today():
        raise HTTPException(status_code=422, detail="Exam date cannot be in the past.")
    if _has_time_overlap(
        db, AcademicExam, assignment, exam.exam_date, None,
        exam.start_time, exam.end_time, exam.room, exam.id
    ):
        raise HTTPException(
            status_code=409,
            detail="The room or professor already has an exam during this time.",
        )
    db.commit()
    db.refresh(exam)
    row = db.execute(_exam_query().where(AcademicExam.id == exam.id)).one()
    return _exam_response(row)


@router.patch("/exams/{exam_id}/status", response_model=ExamResponse)
def update_exam_status(
    exam_id: int,
    payload: ExamStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    exam = db.get(AcademicExam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found.")
    assignment = _get_assignment(db, exam.course_assignment_id)
    _ensure_assignment_scope(db, current_user, assignment)
    if exam.status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Exam is already cancelled.")
    exam.status = payload.status
    db.commit()
    db.refresh(exam)
    row = db.execute(_exam_query().where(AcademicExam.id == exam.id)).one()
    return _exam_response(row)
