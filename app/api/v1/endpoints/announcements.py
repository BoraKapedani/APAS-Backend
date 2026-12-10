from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.academic import AcademicAnnouncement, CourseAssignment, Enrollment
from app.models.entities import Course, Professor, Role, Student, User
from app.schemas.announcements import AnnouncementCreate, AnnouncementResponse

router = APIRouter(prefix="/announcements", tags=["Academic Announcements"])


def _response(db: Session, item: AcademicAnnouncement) -> AnnouncementResponse:
    author = db.get(User, item.author_user_id)
    course = db.get(Course, item.course_id) if item.course_id else None
    return AnnouncementResponse(
        id=item.id, title=item.title, body=item.body, course_id=item.course_id,
        course_name=course.name if course else None, priority=item.priority,
        author_name=author.full_name if author else "APAS",
        published_at=item.published_at,
    )


@router.get("", response_model=list[AnnouncementResponse])
def list_announcements(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = db.scalar(select(Role).where(Role.id == current_user.role_id))
    query = select(AcademicAnnouncement).where(AcademicAnnouncement.is_active.is_(True))
    if role is None:
        raise HTTPException(status_code=403, detail="Role not found.")
    if role.name == "Student":
        student = db.scalar(select(Student).where(Student.user_id == current_user.id))
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        course_ids = select(Enrollment.course_id).where(Enrollment.student_id == student.id)
        query = query.where(or_(AcademicAnnouncement.course_id.is_(None), AcademicAnnouncement.course_id.in_(course_ids)))
    elif role.name == "Professor":
        professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
        if professor is None:
            raise HTTPException(status_code=404, detail="Professor profile not found.")
        course_ids = select(CourseAssignment.course_id).where(CourseAssignment.professor_id == professor.id)
        query = query.where(or_(AcademicAnnouncement.course_id.is_(None), AcademicAnnouncement.course_id.in_(course_ids)))
    elif role.name not in {"Administrator", "AcademicDirector"}:
        raise HTTPException(status_code=403, detail="You do not have permission to view announcements.")
    items = db.scalars(query.order_by(AcademicAnnouncement.published_at.desc())).all()
    return [_response(db, item) for item in items]


@router.post("", response_model=AnnouncementResponse, status_code=201)
def create_announcement(
    payload: AnnouncementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Professor", "Administrator", "AcademicDirector")),
):
    role = db.scalar(select(Role).where(Role.id == current_user.role_id))
    if payload.course_id is not None:
        course = db.get(Course, payload.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        if role and role.name == "Professor":
            professor = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
            assigned = db.scalar(select(CourseAssignment.id).where(
                CourseAssignment.professor_id == professor.id,
                CourseAssignment.course_id == payload.course_id,
            )) if professor else None
            if assigned is None:
                raise HTTPException(status_code=403, detail="You can publish only to courses assigned to you.")
    item = AcademicAnnouncement(
        title=payload.title.strip(), body=payload.body.strip(),
        author_user_id=current_user.id, course_id=payload.course_id,
        priority=payload.priority,
    )
    if not item.title or not item.body:
        raise HTTPException(status_code=422, detail="Title and message are required.")
    db.add(item)
    db.commit()
    db.refresh(item)
    return _response(db, item)
