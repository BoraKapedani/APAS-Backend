from app.models.academic import AcademicAlert, AcademicAnnouncement, AcademicExam, AcademicSchedule, CourseAssignment, Enrollment, Grade, GradeHistory
from app.models.auth import UserMFA
from app.models.entities import AcademicYear, Course, Department, Faculty, Professor, Role, Semester, Student, StudyProgram, User

__all__ = [
    "AcademicAlert", "AcademicAnnouncement", "AcademicExam", "AcademicSchedule", "AcademicYear", "Course", "CourseAssignment", "Department", "Enrollment",
    "Faculty", "Grade", "GradeHistory", "Professor", "Role", "Semester",
    "Student", "StudyProgram", "User", "UserMFA",
]
