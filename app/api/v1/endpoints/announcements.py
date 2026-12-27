import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.academic import AcademicAnnouncement, CourseAssignment, Enrollment, StudentAcademicYear, StudentGroup
from app.models.entities import AcademicDirector, AcademicYear, Course, Professor, Role, StudyProgram, Student, User
from app.schemas.announcements import (
    AnnouncementCreate,
    AnnouncementResponse,
    AnnouncementUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/announcements", tags=["Academic Announcements"])

ANNOUNCEMENT_TABLES = (
    "AcademicAnnouncements",
    "Users",
    "Roles",
    "Courses",
    "Students",
    "Professors",
    "Enrollments",
    "CourseAssignments",
    "StudentGroups",
    "StudentAcademicYears",
)


def _response(db: Session, item: AcademicAnnouncement) -> AnnouncementResponse:
    author = db.get(User, item.author_user_id)
    course = db.get(Course, item.course_id) if item.course_id else None
    group = db.get(StudentGroup, item.group_id) if item.group_id else None
    return AnnouncementResponse(
        id=item.id,
        title=item.title,
        body=item.body,
        course_id=item.course_id,
        course_name=course.name if course else None,
        group_id=item.group_id,
        group_name=group.name if group else None,
        priority=item.priority,
        author_name=author.full_name if author else "APAS",
        published_at=item.published_at,
    )


def _get_role(db: Session, user: User) -> Role:
    role = db.scalar(select(Role).where(Role.id == user.role_id))
    if role is None:
        raise HTTPException(status_code=403, detail="User role was not found.")
    return role


def _ensure_course_access(
    db: Session, user: User, course_id: int, role_name: str
) -> None:
    if role_name == "Professor":
        professor = db.scalar(select(Professor).where(Professor.user_id == user.id))
        if professor is None:
            raise HTTPException(status_code=404, detail="Professor profile not found.")

        assigned = db.scalar(
            select(CourseAssignment.id).where(
                CourseAssignment.professor_id == professor.id,
                CourseAssignment.course_id == course_id,
            )
        )
        if assigned is None:
            raise HTTPException(
                status_code=403,
                detail="You can publish only to courses assigned to you.",
            )

    elif role_name == "AcademicDirector":
        director = db.scalar(
            select(AcademicDirector).where(AcademicDirector.user_id == user.id)
        )
        if director is None:
            raise HTTPException(
                status_code=403,
                detail="AcademicDirector profile is not assigned to a department.",
            )

        course_department_id = db.scalar(
            select(StudyProgram.department_id)
            .join(Course, Course.program_id == StudyProgram.id)
            .where(Course.id == course_id)
        )
        if course_department_id != director.department_id:
            raise HTTPException(
                status_code=403,
                detail="You can publish only to courses in your department.",
            )


def _ensure_group_access(
    db: Session, user: User, course_id: int, group_id: int, role_name: str
) -> StudentGroup:
    group = db.get(StudentGroup, group_id)
    course = db.get(Course, course_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Student group not found.")
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    if not group.is_active:
        raise HTTPException(status_code=409, detail="Cannot target an archived student group.")
    if group.program_id != course.program_id:
        raise HTTPException(status_code=422, detail="The selected group does not belong to this course's study programme.")

    if role_name == "Professor":
        professor = db.scalar(select(Professor).where(Professor.user_id == user.id))
        assigned = db.scalar(
            select(CourseAssignment.id).where(
                CourseAssignment.professor_id == professor.id,
                CourseAssignment.course_id == course_id,
                CourseAssignment.group_id == group_id,
            ).limit(1)
        ) if professor is not None else None
        if assigned is None:
            raise HTTPException(
                status_code=403,
                detail="You can publish to a group only when you are assigned to teach that group.",
            )
    elif role_name == "AcademicDirector":
        _ensure_course_access(db, user, course_id, role_name)
    elif role_name != "Administrator":
        raise HTTPException(status_code=403, detail="You cannot publish to this student group.")
    return group


@router.get("/diagnostics", response_model=dict)
def announcement_diagnostics(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Administrator", "AcademicDirector")
    ),
):
    """Check the database objects required by the announcements module."""
    try:
        existing = set(
            db.execute(
                text(
                    "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                    "WHERE TABLE_TYPE = 'BASE TABLE'"
                )
            ).scalars().all()
        )
        return {
            "database": "connected",
            "required_tables": {
                table: table in existing for table in ANNOUNCEMENT_TABLES
            },
        }
    except SQLAlchemyError as exc:
        logger.exception("Announcements database diagnostics failed")
        raise HTTPException(
            status_code=503,
            detail="Could not inspect the APAS database. Check the backend log.",
        ) from exc


@router.get("/options/courses", response_model=list[dict])
def announcement_course_options(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    """Return only the courses the current publisher is allowed to target."""
    role = _get_role(db, current_user)
    query = select(Course.id, Course.code, Course.name)

    if role.name == "Professor":
        professor = db.scalar(
            select(Professor).where(Professor.user_id == current_user.id)
        )
        if professor is None:
            raise HTTPException(status_code=404, detail="Professor profile not found.")
        query = (
            query.join(CourseAssignment, CourseAssignment.course_id == Course.id)
            .where(CourseAssignment.professor_id == professor.id)
            .distinct()
        )
    elif role.name == "AcademicDirector":
        director = db.scalar(
            select(AcademicDirector).where(AcademicDirector.user_id == current_user.id)
        )
        if director is None:
            raise HTTPException(
                status_code=403,
                detail="AcademicDirector profile is not assigned to a department.",
            )
        query = (
            query.join(StudyProgram, StudyProgram.id == Course.program_id)
            .where(StudyProgram.department_id == director.department_id)
        )

    rows = db.execute(query.order_by(Course.name, Course.code)).all()
    return [{"id": row.id, "code": row.code, "name": row.name} for row in rows]


@router.get("/options/groups", response_model=list[dict])
def announcement_group_options(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    role = _get_role(db, current_user)
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")
    _ensure_course_access(db, current_user, course_id, role.name)

    query = (
        select(
            StudentGroup.id,
            StudentGroup.name,
            StudentGroup.study_year,
            AcademicYear.label,
        )
        .join(AcademicYear, AcademicYear.id == StudentGroup.academic_year_id)
        .where(
            StudentGroup.program_id == course.program_id,
            StudentGroup.is_active == True,
        )
    )
    if role.name == "Professor":
        professor = db.scalar(
            select(Professor).where(Professor.user_id == current_user.id)
        )
        query = query.join(
            CourseAssignment,
            CourseAssignment.group_id == StudentGroup.id,
        ).where(
            CourseAssignment.professor_id == professor.id,
            CourseAssignment.course_id == course_id,
        ).distinct()
    rows = db.execute(
        query.order_by(AcademicYear.label.desc(), StudentGroup.study_year, StudentGroup.name)
    ).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "study_year": row.study_year,
            "academic_year": row.label,
        }
        for row in rows
    ]


@router.get("", response_model=list[AnnouncementResponse])
def list_announcements(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Keep the failing operation visible in the server log. The public response
    # remains generic and does not expose database details to API clients.
    stage = "load user role"
    try:
        role = _get_role(db, current_user)
        query = select(AcademicAnnouncement).where(
            AcademicAnnouncement.is_active == True
        )

        if role.name == "Student":
            stage = "load student profile"
            student = db.scalar(
                select(Student).where(Student.user_id == current_user.id)
            )
            if student is None:
                raise HTTPException(
                    status_code=404, detail="Student profile not found."
                )
            stage = "build student course and group filter"
            course_ids = select(Enrollment.course_id).where(
                Enrollment.student_id == student.id
            )
            group_membership = select(StudentAcademicYear.id).where(
                StudentAcademicYear.student_id == student.id,
                StudentAcademicYear.group_id == AcademicAnnouncement.group_id,
            ).exists()
            course_visibility = or_(
                AcademicAnnouncement.course_id.is_(None),
                AcademicAnnouncement.course_id.in_(course_ids),
            )
            query = query.where(
                or_(
                    and_(AcademicAnnouncement.group_id.is_(None), course_visibility),
                    and_(AcademicAnnouncement.group_id.is_not(None), group_membership),
                )
            )
        elif role.name == "Professor":
            stage = "load professor profile"
            professor = db.scalar(
                select(Professor).where(Professor.user_id == current_user.id)
            )
            if professor is None:
                raise HTTPException(
                    status_code=404, detail="Professor profile not found."
                )
            stage = "build professor course and group filter"
            course_ids = select(CourseAssignment.course_id).where(
                CourseAssignment.professor_id == professor.id
            )
            taught_group_notice = select(CourseAssignment.id).where(
                CourseAssignment.professor_id == professor.id,
                CourseAssignment.course_id == AcademicAnnouncement.course_id,
                CourseAssignment.group_id == AcademicAnnouncement.group_id,
            ).exists()
            query = query.where(
                or_(
                    AcademicAnnouncement.author_user_id == current_user.id,
                    and_(
                        AcademicAnnouncement.group_id.is_(None),
                        or_(
                            AcademicAnnouncement.course_id.is_(None),
                            AcademicAnnouncement.course_id.in_(course_ids),
                        ),
                    ),
                    and_(
                        AcademicAnnouncement.group_id.is_not(None),
                        taught_group_notice,
                    ),
                )
            )
        elif role.name == "AcademicDirector":
            stage = "load academic director profile"
            director = db.scalar(
                select(AcademicDirector).where(
                    AcademicDirector.user_id == current_user.id
                )
            )
            if director is None:
                raise HTTPException(
                    status_code=403,
                    detail="AcademicDirector profile is not assigned to a department.",
                )
            stage = "build department course filter"
            course_ids = (
                select(Course.id)
                .join(StudyProgram, StudyProgram.id == Course.program_id)
                .where(StudyProgram.department_id == director.department_id)
            )
            query = query.where(
                or_(
                    AcademicAnnouncement.course_id.is_(None),
                    AcademicAnnouncement.course_id.in_(course_ids),
                )
            )
        elif role.name != "Administrator":
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to view announcements.",
            )

        stage = "query active announcements"
        items = db.scalars(
            query.order_by(AcademicAnnouncement.published_at.desc())
        ).all()

        stage = "serialize announcement authors and courses"
        return [_response(db, item) for item in items]
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception(
            "Failed to list academic announcements at stage '%s' "
            "(user_id=%s, error_type=%s)",
            stage,
            current_user.id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "Announcements database operation failed. "
                "Check the backend log for the failing stage."
            ),
        ) from exc


@router.post(
    "",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_announcement(
    payload: AnnouncementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    role = _get_role(db, current_user)

    if role.name == "Professor" and payload.course_id is None:
        raise HTTPException(
            status_code=422,
            detail="Choose one of your assigned courses for this announcement.",
        )

    if payload.course_id is not None:
        course = db.get(Course, payload.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        _ensure_course_access(
            db, current_user, payload.course_id, role.name
        )
    if payload.group_id is not None:
        if payload.course_id is None:
            raise HTTPException(status_code=422, detail="A group announcement must be linked to a course.")
        _ensure_group_access(
            db, current_user, payload.course_id, payload.group_id, role.name
        )

    title = payload.title.strip()
    body = payload.body.strip()
    if not title or not body:
        raise HTTPException(
            status_code=422, detail="Title and message are required."
        )

    item = AcademicAnnouncement(
        title=title,
        body=body,
        author_user_id=current_user.id,
        course_id=payload.course_id,
        group_id=payload.group_id,
        priority=payload.priority,
    )
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
        return _response(db, item)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to create academic announcement")
        raise HTTPException(
            status_code=503,
            detail="Could not save the announcement. Check the backend log.",
        ) from exc


@router.put("/{announcement_id}", response_model=AnnouncementResponse)
def update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    role = _get_role(db, current_user)
    item = db.get(AcademicAnnouncement, announcement_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="Announcement not found.")

    if role.name == "Professor" and item.author_user_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="You can edit only your own announcements."
        )

    if role.name == "AcademicDirector" and item.course_id is not None:
        _ensure_course_access(db, current_user, item.course_id, role.name)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No changes were provided.")

    if "title" in changes:
        if changes["title"] is None or not changes["title"].strip():
            raise HTTPException(status_code=422, detail="Title cannot be empty.")
        item.title = changes["title"].strip()

    if "body" in changes:
        if changes["body"] is None or not changes["body"].strip():
            raise HTTPException(status_code=422, detail="Message cannot be empty.")
        item.body = changes["body"].strip()

    if "priority" in changes and changes["priority"] is not None:
        item.priority = changes["priority"]

    next_course_id = changes.get("course_id", item.course_id)
    next_group_id = changes.get("group_id", item.group_id)
    if role.name == "Professor" and next_course_id is None:
        raise HTTPException(
            status_code=422,
            detail="A professor announcement must target one of your assigned courses.",
        )
    if next_course_id is not None:
        if db.get(Course, next_course_id) is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        _ensure_course_access(db, current_user, next_course_id, role.name)
    if next_group_id is not None:
        if next_course_id is None:
            raise HTTPException(status_code=422, detail="A group announcement must be linked to a course.")
        _ensure_group_access(db, current_user, next_course_id, next_group_id, role.name)
    item.course_id = next_course_id
    item.group_id = next_group_id

    try:
        db.commit()
        db.refresh(item)
        return _response(db, item)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to update academic announcement %s", announcement_id)
        raise HTTPException(
            status_code=503,
            detail="Could not update the announcement. Check the backend log.",
        ) from exc


@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_announcement(
    announcement_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("Professor", "Administrator", "AcademicDirector")
    ),
):
    role = _get_role(db, current_user)
    item = db.get(AcademicAnnouncement, announcement_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="Announcement not found.")

    if role.name == "Professor" and item.author_user_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="You can delete only your own announcements."
        )

    if role.name == "AcademicDirector" and item.course_id is not None:
        _ensure_course_access(db, current_user, item.course_id, role.name)

    item.is_active = False
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to delete academic announcement %s", announcement_id)
        raise HTTPException(
            status_code=503,
            detail="Could not delete the announcement. Check the backend log.",
        ) from exc
    return None
