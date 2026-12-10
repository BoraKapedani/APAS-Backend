from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Enrollment(Base):
    __tablename__ = "Enrollments"
    __table_args__ = (UniqueConstraint("student_id", "course_id", "semester_id", name="UQ_Enrollments_Student_Course_Semester"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("Courses.id"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("Semesters.id"), nullable=False)


class CourseAssignment(Base):
    __tablename__ = "CourseAssignments"
    __table_args__ = (UniqueConstraint("professor_id", "course_id", "semester_id", name="UQ_CourseAssignments_Professor_Course_Semester"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    professor_id: Mapped[int] = mapped_column(ForeignKey("Professors.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("Courses.id"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("Semesters.id"), nullable=False)


class Grade(Base):
    __tablename__ = "Grades"
    __table_args__ = (
        UniqueConstraint("enrollment_id", name="UQ_Grades_Enrollment"),
        CheckConstraint("value >= 4 AND value <= 10", name="CK_Grades_Value_Range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("Enrollments.id"), nullable=False)
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_by: Mapped[int] = mapped_column(ForeignKey("Professors.id"), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class GradeHistory(Base):
    __tablename__ = "GradeHistory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("Grades.id"), nullable=False)
    previous_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_value: Mapped[int] = mapped_column(Integer, nullable=False)
    changed_by: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    changed_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)



class AcademicAlert(Base):
    __tablename__ = "AcademicAlerts"
    __table_args__ = (
        CheckConstraint("severity IN ('INFO', 'WARNING')", name="CK_AcademicAlerts_Severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    semester_id: Mapped[int | None] = mapped_column(ForeignKey("Semesters.id"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)
    is_read: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class AcademicAnnouncement(Base):
    __tablename__ = "AcademicAnnouncements"
    __table_args__ = (
        CheckConstraint("priority IN ('NORMAL', 'IMPORTANT')", name="CK_AcademicAnnouncements_Priority"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(String(4000), nullable=False)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("Courses.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL", nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
