from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import require_roles
from app.db.session import get_db
from app.models.entities import AcademicDirector, Department, Faculty, Professor, Role, Student, StudyProgram, User
from app.schemas.profiles import (
    AcademicDirectorCreate,
    AcademicDirectorResponse,
    AcademicDirectorUpdate,
    ProfessorCreate,
    ProfessorResponse,
    ProfessorUpdate,
    StudentCreate,
    StudentAvatarUpdate,
    StudentResponse,
    StudentUpdate,
    StudentProfileMeResponse,
    UserProfileMeResponse,
)

router = APIRouter(tags=["Academic Profiles"])

PROFILE_PHOTO_DIR = Path("uploads") / "student_profiles"
MAX_PROFILE_PHOTO_SIZE = 5 * 1024 * 1024
PROFILE_PHOTO_TYPES = {
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\\xff\\xd8\\xff")),
    "image/png": (".png", lambda data: data.startswith(b"\\x89PNG\\r\\n\\x1a\\n")),
    "image/webp": (".webp", lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP"),
}


def _profile_photo_file(filename: str) -> Path:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.startswith("student_"):
        raise HTTPException(status_code=404, detail="Profile photo not found.")
    return (PROFILE_PHOTO_DIR / safe_name).resolve()


@router.get("/students", response_model=list[StudentResponse])
def list_students(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    rows = db.execute(
        select(Student, User)
        .join(User, Student.user_id == User.id)
        .order_by(Student.id)
        .offset(skip)
        .limit(limit)
    ).all()
    return [
        StudentResponse(
            id=student.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            program_id=student.program_id,
            student_number=student.student_number,
            enrollment_year=student.enrollment_year,
        )
        for student, user in rows
    ]


@router.post("/students", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    role = db.get(Role, user.role_id)
    if role is None or role.name != "Student":
        raise HTTPException(status_code=400, detail="The selected user must have the Student role.")
    if db.scalar(select(Student).where(Student.user_id == user.id)):
        raise HTTPException(status_code=409, detail="This user already has a student profile.")
    if db.get(StudyProgram, payload.program_id) is None:
        raise HTTPException(status_code=404, detail="Study program not found.")

    student = Student(
        user_id=user.id,
        program_id=payload.program_id,
        student_number=payload.student_number.strip(),
        enrollment_year=payload.enrollment_year,
    )
    if not student.student_number:
        raise HTTPException(status_code=422, detail="Student number is required.")
    db.add(student)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A student with this user or student number already exists.")
    db.refresh(student)
    return StudentResponse(
        id=student.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        program_id=student.program_id,
        student_number=student.student_number,
        enrollment_year=student.enrollment_year,
    )


@router.get("/professors", response_model=list[ProfessorResponse])
def list_professors(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    rows = db.execute(
        select(Professor, User)
        .join(User, Professor.user_id == User.id)
        .order_by(Professor.id)
        .offset(skip)
        .limit(limit)
    ).all()
    return [
        ProfessorResponse(
            id=professor.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            department_id=professor.department_id,
        )
        for professor, user in rows
    ]


@router.post("/professors", response_model=ProfessorResponse, status_code=status.HTTP_201_CREATED)
def create_professor(
    payload: ProfessorCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    role = db.get(Role, user.role_id)
    if role is None or role.name != "Professor":
        raise HTTPException(status_code=400, detail="The selected user must have the Professor role.")
    if db.scalar(select(Professor).where(Professor.user_id == user.id)):
        raise HTTPException(status_code=409, detail="This user already has a professor profile.")
    if db.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=404, detail="Department not found.")

    professor = Professor(user_id=user.id, department_id=payload.department_id)
    db.add(professor)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This user already has a professor profile.")
    db.refresh(professor)
    return ProfessorResponse(
        id=professor.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        department_id=professor.department_id,
    )



@router.put("/students/{student_id}", response_model=StudentResponse)
def update_student(
    student_id: int,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    if db.get(StudyProgram, payload.program_id) is None:
        raise HTTPException(status_code=404, detail="Study program not found.")
    student.program_id = payload.program_id
    student.student_number = payload.student_number.strip()
    student.enrollment_year = payload.enrollment_year
    if not student.student_number:
        raise HTTPException(status_code=422, detail="Student number is required.")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A student with this student number already exists.")
    db.refresh(student)
    user = db.get(User, student.user_id)
    return StudentResponse(
        id=student.id, user_id=user.id, full_name=user.full_name, email=user.email,
        program_id=student.program_id, student_number=student.student_number,
        enrollment_year=student.enrollment_year,
    )


@router.put("/professors/{professor_id}", response_model=ProfessorResponse)
def update_professor(
    professor_id: int,
    payload: ProfessorUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    professor = db.get(Professor, professor_id)
    if professor is None:
        raise HTTPException(status_code=404, detail="Professor profile not found.")
    if db.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=404, detail="Department not found.")
    professor.department_id = payload.department_id
    db.commit()
    db.refresh(professor)
    user = db.get(User, professor.user_id)
    return ProfessorResponse(
        id=professor.id, user_id=user.id, full_name=user.full_name, email=user.email,
        department_id=professor.department_id,
    )


@router.get("/students/me/profile", response_model=StudentProfileMeResponse)
def get_my_student_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    row = db.execute(
        select(Student, StudyProgram, Department, Faculty)
        .join(StudyProgram, StudyProgram.id == Student.program_id)
        .join(Department, Department.id == StudyProgram.department_id)
        .join(Faculty, Faculty.id == Department.faculty_id)
        .where(Student.user_id == current_user.id)
    ).first()

    if row is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    student, program, department, faculty = row
    return StudentProfileMeResponse(
        id=student.id,
        full_name=current_user.full_name,
        email=current_user.email,
        student_number=student.student_number,
        enrollment_year=student.enrollment_year,
        program_name=program.name,
        degree_level=program.degree_level,
        department_name=department.name,
        faculty_name=faculty.name,
        profile_photo_url=(
            f"/api/v1/students/me/profile/photo" if student.profile_photo_path else None
        ),
        profile_avatar_key=current_user.profile_avatar_key,
    )


@router.get("/users/me/profile", response_model=UserProfileMeResponse)
def get_my_user_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student", "Professor", "AcademicDirector", "Administrator")),
):
    role = db.get(Role, current_user.role_id)
    department_name = None
    if role and role.name == "Professor":
        profile = db.scalar(select(Professor).where(Professor.user_id == current_user.id))
        department = db.get(Department, profile.department_id) if profile else None
        department_name = department.name if department else None
    elif role and role.name == "AcademicDirector":
        profile = db.scalar(select(AcademicDirector).where(AcademicDirector.user_id == current_user.id))
        department = db.get(Department, profile.department_id) if profile else None
        department_name = department.name if department else None
    return UserProfileMeResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        role_name=role.name if role else "User",
        profile_avatar_key=current_user.profile_avatar_key,
        department_name=department_name,
    )


@router.put("/users/me/profile/avatar")
def update_my_user_profile_avatar(
    payload: StudentAvatarUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student", "Professor", "AcademicDirector", "Administrator")),
):
    allowed_avatar_keys = {
        "blue", "violet", "teal", "amber", "rose", "slate",
        "scholar", "reader", "analyst", "graduate",
    }
    if payload.avatar_key is not None and payload.avatar_key not in allowed_avatar_keys:
        raise HTTPException(status_code=422, detail="Invalid avatar selection.")
    current_user.profile_avatar_key = payload.avatar_key
    db.commit()
    return {"profile_avatar_key": current_user.profile_avatar_key}


@router.put("/students/me/profile/avatar")
def update_my_student_profile_avatar(
    payload: StudentAvatarUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    allowed_avatar_keys = {
        "blue", "violet", "teal", "amber", "rose", "slate",
        "scholar", "reader", "analyst", "graduate",
    }
    if payload.avatar_key is not None and payload.avatar_key not in allowed_avatar_keys:
        raise HTTPException(status_code=422, detail="Invalid avatar selection.")

    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    current_user.profile_avatar_key = payload.avatar_key
    db.commit()
    return {"profile_avatar_key": current_user.profile_avatar_key}


@router.post("/students/me/profile/photo", status_code=status.HTTP_200_OK)
async def upload_my_student_profile_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    photo_type = PROFILE_PHOTO_TYPES.get(file.content_type or "")
    if photo_type is None:
        raise HTTPException(status_code=415, detail="Only JPG, PNG, and WEBP images are allowed.")

    content = await file.read(MAX_PROFILE_PHOTO_SIZE + 1)
    if len(content) > MAX_PROFILE_PHOTO_SIZE:
        raise HTTPException(status_code=413, detail="Profile photo must not exceed 5 MB.")
    extension, signature_check = photo_type
    if not signature_check(content):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid image.")

    PROFILE_PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"student_{student.id}{extension}"
    destination = _profile_photo_file(filename)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    old_filename = student.profile_photo_path

    try:
        temporary.write_bytes(content)
        temporary.replace(destination)
        student.profile_photo_path = filename
        db.commit()
    except Exception:
        db.rollback()
        temporary.unlink(missing_ok=True)
        raise

    if old_filename and old_filename != filename:
        _profile_photo_file(old_filename).unlink(missing_ok=True)

    return {"profile_photo_url": "/api/v1/students/me/profile/photo"}


@router.get("/students/me/profile/photo")
def get_my_student_profile_photo(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None or not student.profile_photo_path:
        raise HTTPException(status_code=404, detail="Profile photo not found.")

    photo_path = _profile_photo_file(student.profile_photo_path)
    if not photo_path.is_file():
        raise HTTPException(status_code=404, detail="Profile photo file is missing.")

    media_type = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(photo_path.suffix.lower(), "application/octet-stream")
    return FileResponse(photo_path, media_type=media_type)


@router.delete("/students/me/profile/photo", status_code=status.HTTP_200_OK)
def delete_my_student_profile_photo(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Student")),
):
    student = db.scalar(select(Student).where(Student.user_id == current_user.id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    if not student.profile_photo_path:
        raise HTTPException(status_code=404, detail="No profile photo is set.")

    old_filename = student.profile_photo_path
    student.profile_photo_path = None
    db.commit()
    _profile_photo_file(old_filename).unlink(missing_ok=True)
    return {"profile_photo_url": None}



@router.get("/academic-directors", response_model=list[AcademicDirectorResponse])
def list_academic_directors(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    rows = db.execute(
        select(AcademicDirector, User)
        .join(User, AcademicDirector.user_id == User.id)
        .order_by(AcademicDirector.id)
        .offset(skip)
        .limit(limit)
    ).all()
    return [
        AcademicDirectorResponse(
            id=director.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            department_id=director.department_id,
        )
        for director, user in rows
    ]


@router.post(
    "/academic-directors",
    response_model=AcademicDirectorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_academic_director(
    payload: AcademicDirectorCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    role = db.get(Role, user.role_id)
    if role is None or role.name != "AcademicDirector":
        raise HTTPException(
            status_code=400,
            detail="The selected user must have the AcademicDirector role.",
        )
    if db.scalar(
        select(AcademicDirector).where(AcademicDirector.user_id == user.id)
    ):
        raise HTTPException(
            status_code=409,
            detail="This user already has an academic director profile.",
        )
    if db.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=404, detail="Department not found.")

    director = AcademicDirector(
        user_id=user.id,
        department_id=payload.department_id,
    )
    db.add(director)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This user already has an academic director profile.",
        )
    db.refresh(director)
    return AcademicDirectorResponse(
        id=director.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        department_id=director.department_id,
    )


@router.put(
    "/academic-directors/{director_id}",
    response_model=AcademicDirectorResponse,
)
def update_academic_director(
    director_id: int,
    payload: AcademicDirectorUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("Administrator")),
):
    director = db.get(AcademicDirector, director_id)
    if director is None:
        raise HTTPException(
            status_code=404,
            detail="Academic director profile not found.",
        )
    if db.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=404, detail="Department not found.")

    director.department_id = payload.department_id
    db.commit()
    db.refresh(director)
    user = db.get(User, director.user_id)
    return AcademicDirectorResponse(
        id=director.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        department_id=director.department_id,
    )
