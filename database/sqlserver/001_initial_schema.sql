/*
 APAS - SQL Server initial schema
 Run this script once against an empty APAS database using SSMS.
 The database itself should be created beforehand.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRANSACTION;

IF OBJECT_ID(N'dbo.Roles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Roles (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Roles PRIMARY KEY,
        name NVARCHAR(40) NOT NULL CONSTRAINT UQ_Roles_Name UNIQUE
    );
END;

IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Users (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Users PRIMARY KEY,
        full_name NVARCHAR(120) NOT NULL,
        email NVARCHAR(160) NOT NULL,
        password_hash NVARCHAR(255) NOT NULL,
        role_id INT NOT NULL,
        is_active BIT NOT NULL CONSTRAINT DF_Users_IsActive DEFAULT (1),
        CONSTRAINT UQ_Users_Email UNIQUE (email),
        CONSTRAINT FK_Users_Roles FOREIGN KEY (role_id) REFERENCES dbo.Roles(id)
    );
END;

IF OBJECT_ID(N'dbo.Faculties', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Faculties (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Faculties PRIMARY KEY,
        name NVARCHAR(120) NOT NULL CONSTRAINT UQ_Faculties_Name UNIQUE
    );
END;

IF OBJECT_ID(N'dbo.Departments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Departments (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Departments PRIMARY KEY,
        faculty_id INT NOT NULL,
        name NVARCHAR(120) NOT NULL,
        CONSTRAINT UQ_Departments_Faculty_Name UNIQUE (faculty_id, name),
        CONSTRAINT FK_Departments_Faculties FOREIGN KEY (faculty_id) REFERENCES dbo.Faculties(id)
    );
END;

IF OBJECT_ID(N'dbo.StudyPrograms', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.StudyPrograms (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StudyPrograms PRIMARY KEY,
        department_id INT NOT NULL,
        name NVARCHAR(140) NOT NULL,
        degree_level NVARCHAR(40) NOT NULL,
        CONSTRAINT FK_StudyPrograms_Departments FOREIGN KEY (department_id) REFERENCES dbo.Departments(id)
    );
END;

IF OBJECT_ID(N'dbo.Students', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Students (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Students PRIMARY KEY,
        user_id INT NOT NULL,
        program_id INT NOT NULL,
        student_number NVARCHAR(30) NOT NULL,
        enrollment_year INT NOT NULL,
        CONSTRAINT UQ_Students_User UNIQUE (user_id),
        CONSTRAINT UQ_Students_Number UNIQUE (student_number),
        CONSTRAINT FK_Students_Users FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_Students_StudyPrograms FOREIGN KEY (program_id) REFERENCES dbo.StudyPrograms(id)
    );
END;

IF OBJECT_ID(N'dbo.Professors', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Professors (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Professors PRIMARY KEY,
        user_id INT NOT NULL,
        department_id INT NOT NULL,
        CONSTRAINT UQ_Professors_User UNIQUE (user_id),
        CONSTRAINT FK_Professors_Users FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_Professors_Departments FOREIGN KEY (department_id) REFERENCES dbo.Departments(id)
    );
END;

IF OBJECT_ID(N'dbo.Courses', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Courses (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Courses PRIMARY KEY,
        program_id INT NOT NULL,
        code NVARCHAR(25) NOT NULL,
        name NVARCHAR(140) NOT NULL,
        credits INT NOT NULL,
        semester_number INT NOT NULL,
        CONSTRAINT UQ_Courses_Program_Code UNIQUE (program_id, code),
        CONSTRAINT CK_Courses_Credits_Positive CHECK (credits > 0),
        CONSTRAINT CK_Courses_Semester_Positive CHECK (semester_number > 0),
        CONSTRAINT FK_Courses_StudyPrograms FOREIGN KEY (program_id) REFERENCES dbo.StudyPrograms(id)
    );
END;

IF OBJECT_ID(N'dbo.AcademicYears', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicYears (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AcademicYears PRIMARY KEY,
        label NVARCHAR(20) NOT NULL CONSTRAINT UQ_AcademicYears_Label UNIQUE,
        is_current BIT NOT NULL CONSTRAINT DF_AcademicYears_IsCurrent DEFAULT (0)
    );
END;

IF OBJECT_ID(N'dbo.Semesters', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Semesters (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Semesters PRIMARY KEY,
        academic_year_id INT NOT NULL,
        number INT NOT NULL,
        CONSTRAINT UQ_Semesters_Year_Number UNIQUE (academic_year_id, number),
        CONSTRAINT CK_Semesters_Number CHECK (number IN (1, 2)),
        CONSTRAINT FK_Semesters_AcademicYears FOREIGN KEY (academic_year_id) REFERENCES dbo.AcademicYears(id)
    );
END;

IF OBJECT_ID(N'dbo.Enrollments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Enrollments (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Enrollments PRIMARY KEY,
        student_id INT NOT NULL,
        course_id INT NOT NULL,
        semester_id INT NOT NULL,
        CONSTRAINT UQ_Enrollments_Student_Course_Semester UNIQUE (student_id, course_id, semester_id),
        CONSTRAINT FK_Enrollments_Students FOREIGN KEY (student_id) REFERENCES dbo.Students(id),
        CONSTRAINT FK_Enrollments_Courses FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT FK_Enrollments_Semesters FOREIGN KEY (semester_id) REFERENCES dbo.Semesters(id)
    );
END;

IF OBJECT_ID(N'dbo.CourseAssignments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CourseAssignments (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_CourseAssignments PRIMARY KEY,
        professor_id INT NOT NULL,
        course_id INT NOT NULL,
        semester_id INT NOT NULL,
        CONSTRAINT UQ_CourseAssignments_Professor_Course_Semester UNIQUE (professor_id, course_id, semester_id),
        CONSTRAINT FK_CourseAssignments_Professors FOREIGN KEY (professor_id) REFERENCES dbo.Professors(id),
        CONSTRAINT FK_CourseAssignments_Courses FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT FK_CourseAssignments_Semesters FOREIGN KEY (semester_id) REFERENCES dbo.Semesters(id)
    );
END;

IF OBJECT_ID(N'dbo.Grades', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Grades (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Grades PRIMARY KEY,
        enrollment_id INT NOT NULL,
        value INT NOT NULL,
        recorded_by INT NOT NULL,
        recorded_at DATETIME2 NOT NULL CONSTRAINT DF_Grades_RecordedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_Grades_Enrollment UNIQUE (enrollment_id),
        CONSTRAINT CK_Grades_Value_Range CHECK (value BETWEEN 4 AND 10),
        CONSTRAINT FK_Grades_Enrollments FOREIGN KEY (enrollment_id) REFERENCES dbo.Enrollments(id),
        CONSTRAINT FK_Grades_Professors FOREIGN KEY (recorded_by) REFERENCES dbo.Professors(id)
    );
END;

IF OBJECT_ID(N'dbo.GradeHistory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.GradeHistory (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_GradeHistory PRIMARY KEY,
        grade_id INT NOT NULL,
        previous_value INT NULL,
        new_value INT NOT NULL,
        changed_by INT NOT NULL,
        changed_at DATETIME2 NOT NULL CONSTRAINT DF_GradeHistory_ChangedAt DEFAULT (SYSUTCDATETIME()),
        reason NVARCHAR(500) NULL,
        CONSTRAINT CK_GradeHistory_NewValue CHECK (new_value BETWEEN 4 AND 10),
        CONSTRAINT CK_GradeHistory_PreviousValue CHECK (previous_value IS NULL OR previous_value BETWEEN 4 AND 10),
        CONSTRAINT FK_GradeHistory_Grades FOREIGN KEY (grade_id) REFERENCES dbo.Grades(id),
        CONSTRAINT FK_GradeHistory_Users FOREIGN KEY (changed_by) REFERENCES dbo.Users(id)
    );
END;

IF OBJECT_ID(N'dbo.AcademicAlerts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicAlerts (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AcademicAlerts PRIMARY KEY,
        student_id INT NOT NULL,
        semester_id INT NULL,
        alert_type NVARCHAR(40) NOT NULL,
        message NVARCHAR(500) NOT NULL,
        severity NVARCHAR(20) NOT NULL CONSTRAINT DF_AcademicAlerts_Severity DEFAULT (N'INFO'),
        is_read BIT NOT NULL CONSTRAINT DF_AcademicAlerts_IsRead DEFAULT (0),
        created_at DATETIME2 NOT NULL CONSTRAINT DF_AcademicAlerts_CreatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT CK_AcademicAlerts_Severity CHECK (severity IN (N'INFO', N'WARNING')),
        CONSTRAINT FK_AcademicAlerts_Students FOREIGN KEY (student_id) REFERENCES dbo.Students(id),
        CONSTRAINT FK_AcademicAlerts_Semesters FOREIGN KEY (semester_id) REFERENCES dbo.Semesters(id)
    );
END;

-- Seed only role names. No user accounts or default passwords are created.
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE name = N'Administrator')
    INSERT INTO dbo.Roles (name) VALUES (N'Administrator');
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE name = N'Professor')
    INSERT INTO dbo.Roles (name) VALUES (N'Professor');
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE name = N'Student')
    INSERT INTO dbo.Roles (name) VALUES (N'Student');
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE name = N'AcademicDirector')
    INSERT INTO dbo.Roles (name) VALUES (N'AcademicDirector');

COMMIT TRANSACTION;
