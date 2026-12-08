from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Enrollment(Base):
    __tablename__ = "Enrollments"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", "semester_id", name="UQ_Enrollments_Student_Course_Semester"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("Courses.id"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("Semesters.id"), nullable=False)


class CourseAssignment(Base):
    __tablename__ = "CourseAssignments"
    __table_args__ = (
        UniqueConstraint("professor_id", "course_id", "semester_id", name="UQ_CourseAssignments_Professor_Course_Semester"),
    )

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
    recorded_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class GradeHistory(Base):
    __tablename__ = "GradeHistory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("Grades.id"), nullable=False)
    previous_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_value: Mapped[int] = mapped_column(Integer, nullable=False)
    changed_by: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    changed_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    reason: Mapped[str | None] = mapped_column(Numeric(10, 2), nullable=True)
