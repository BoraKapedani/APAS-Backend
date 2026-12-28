from datetime import date, datetime, time

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Time, UniqueConstraint, func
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
    __table_args__ = (
        UniqueConstraint(
            "professor_id", "course_id", "semester_id", "group_id",
            name="UQ_CourseAssignments_Professor_Course_Semester_Group",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    professor_id: Mapped[int] = mapped_column(ForeignKey("Professors.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("Courses.id"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("Semesters.id"), nullable=False)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("StudentGroups.id"), nullable=True)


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
    group_id: Mapped[int | None] = mapped_column(ForeignKey("StudentGroups.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL", nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)



class AcademicSchedule(Base):
    __tablename__ = "AcademicSchedules"
    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 1 AND 7", name="CK_AcademicSchedules_Day"),
        CheckConstraint("start_time < end_time", name="CK_AcademicSchedules_TimeRange"),
        CheckConstraint(
            "session_type IN ('LECTURE', 'SEMINAR', 'LAB')",
            name="CK_AcademicSchedules_Type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_assignment_id: Mapped[int] = mapped_column(
        ForeignKey("CourseAssignments.id"), nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    room: Mapped[str] = mapped_column(String(100), nullable=False)
    session_type: Mapped[str] = mapped_column(String(20), default="LECTURE", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class AcademicExam(Base):
    __tablename__ = "AcademicExams"
    __table_args__ = (
        CheckConstraint(
            "exam_type IN ('MIDTERM', 'FINAL', 'MAKEUP', 'OTHER')",
            name="CK_AcademicExams_Type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'CANCELLED')",
            name="CK_AcademicExams_Status",
        ),
        CheckConstraint("start_time < end_time", name="CK_AcademicExams_TimeRange"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_assignment_id: Mapped[int] = mapped_column(
        ForeignKey("CourseAssignments.id"), nullable=False
    )
    exam_type: Mapped[str] = mapped_column(String(20), nullable=False)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    room: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class StudentGroup(Base):
    __tablename__ = "StudentGroups"
    __table_args__ = (
        UniqueConstraint(
            "academic_year_id", "program_id", "study_year", "name",
            name="UQ_StudentGroups_Academic_Program_Year_Name",
        ),
        CheckConstraint("study_year BETWEEN 1 AND 8", name="CK_StudentGroups_StudyYear"),
        CheckConstraint("capacity IS NULL OR capacity > 0", name="CK_StudentGroups_Capacity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("AcademicYears.id"), nullable=False)
    program_id: Mapped[int] = mapped_column(ForeignKey("StudyPrograms.id"), nullable=False)
    study_year: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class StudentAcademicYear(Base):
    __tablename__ = "StudentAcademicYears"
    __table_args__ = (
        UniqueConstraint("student_id", "academic_year_id", name="UQ_StudentAcademicYears_Student_Year"),
        CheckConstraint("study_year BETWEEN 1 AND 8", name="CK_StudentAcademicYears_StudyYear"),
        CheckConstraint(
            "status IN ('ACTIVE', 'REPEATING', 'INTERRUPTED', 'GRADUATED', 'WITHDRAWN')",
            name="CK_StudentAcademicYears_Status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("AcademicYears.id"), nullable=False)
    program_id: Mapped[int] = mapped_column(ForeignKey("StudyPrograms.id"), nullable=False)
    study_year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("StudentGroups.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class StudentGroupHistory(Base):
    __tablename__ = "StudentGroupHistory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_academic_year_id: Mapped[int] = mapped_column(ForeignKey("StudentAcademicYears.id"), nullable=False)
    previous_group_id: Mapped[int | None] = mapped_column(ForeignKey("StudentGroups.id"), nullable=True)
    new_group_id: Mapped[int | None] = mapped_column(ForeignKey("StudentGroups.id"), nullable=True)
    changed_by_user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class StudentDocument(Base):
    __tablename__ = "StudentDocuments"
    __table_args__ = (
        CheckConstraint("file_size BETWEEN 1 AND 10485760", name="CK_StudentDocuments_FileSize"),
        CheckConstraint("is_active IN (0, 1)", name="CK_StudentDocuments_IsActive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by_user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

class StudentAcademicRequest(Base):
    __tablename__ = "StudentAcademicRequests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('ENROLLMENT_CERTIFICATE', 'TRANSCRIPT', 'STUDENT_STATUS', 'OTHER')",
            name="CK_StudentAcademicRequests_Type",
        ),
        CheckConstraint(
            "status IN ('SUBMITTED', 'IN_REVIEW', 'APPROVED', 'REJECTED', 'COMPLETED')",
            name="CK_StudentAcademicRequests_Status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Students.id"), nullable=False)
    request_type: Mapped[str] = mapped_column(String(40), nullable=False)
    details: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="SUBMITTED", nullable=False)
    admin_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("Users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.sysutcdatetime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.sysutcdatetime(), onupdate=func.sysutcdatetime(), nullable=False)
