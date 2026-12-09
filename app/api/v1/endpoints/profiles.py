from fastapi import APIRouter, Depends, HTTPException, Query, status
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
    StudentResponse,
    StudentUpdate,
    StudentProfileMeResponse,
)

router = APIRouter(tags=["Academic Profiles"])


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
    )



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
