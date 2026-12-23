from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Role(Base):
    __tablename__ = "Roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)


class User(Base):
    __tablename__ = "Users"
    __table_args__ = (UniqueConstraint("email", name="UQ_Users_Email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("Roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="0")
    profile_avatar_key: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Faculty(Base):
    __tablename__ = "Faculties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)


class Department(Base):
    __tablename__ = "Departments"
    __table_args__ = (UniqueConstraint("faculty_id", "name", name="UQ_Departments_Faculty_Name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("Faculties.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class StudyProgram(Base):
    __tablename__ = "StudyPrograms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("Departments.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    degree_level: Mapped[str] = mapped_column(String(40), nullable=False)
    duration_years: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Student(Base):
    __tablename__ = "Students"
    __table_args__ = (UniqueConstraint("student_number", name="UQ_Students_Number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), unique=True, nullable=False)
    program_id: Mapped[int] = mapped_column(ForeignKey("StudyPrograms.id"), nullable=False)
    student_number: Mapped[str] = mapped_column(String(30), nullable=False)
    enrollment_year: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    profile_avatar_key: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Professor(Base):
    __tablename__ = "Professors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), unique=True, nullable=False)
    department_id: Mapped[int] = mapped_column(ForeignKey("Departments.id"), nullable=False)


class Course(Base):
    __tablename__ = "Courses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("StudyPrograms.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(25), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)
    semester_number: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("program_id", "code", name="UQ_Courses_Program_Code"),
        CheckConstraint("credits > 0", name="CK_Courses_Credits_Positive"),
        CheckConstraint("semester_number > 0", name="CK_Courses_Semester_Positive"),
    )


class AcademicYear(Base):
    __tablename__ = "AcademicYears"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    label: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Semester(Base):
    __tablename__ = "Semesters"
    __table_args__ = (
        UniqueConstraint("academic_year_id", "number", name="UQ_Semesters_Year_Number"),
        CheckConstraint("number IN (1, 2)", name="CK_Semesters_Number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("AcademicYears.id"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)


class AcademicDirector(Base):
    __tablename__ = "AcademicDirectors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), unique=True, nullable=False)
    department_id: Mapped[int] = mapped_column(ForeignKey("Departments.id"), nullable=False)
