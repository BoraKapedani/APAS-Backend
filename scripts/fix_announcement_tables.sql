/*
  APAS - repair missing announcement-related tables
  Run this script in the APAS database using SQL Server Management Studio.
  It is safe to run more than once.
*/

IF OBJECT_ID(N'dbo.AcademicAnnouncements', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicAnnouncements
    (
        id INT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_AcademicAnnouncements PRIMARY KEY,
        title VARCHAR(180) NOT NULL,
        body VARCHAR(4000) NOT NULL,
        author_user_id INT NOT NULL,
        course_id INT NULL,
        priority VARCHAR(20) NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_Priority DEFAULT ('NORMAL'),
        published_at DATETIME NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_PublishedAt DEFAULT (GETDATE()),
        is_active BIT NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_IsActive DEFAULT (1),

        CONSTRAINT FK_AcademicAnnouncements_Users
            FOREIGN KEY (author_user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_AcademicAnnouncements_Courses
            FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT CK_AcademicAnnouncements_Priority
            CHECK (priority IN ('NORMAL', 'IMPORTANT'))
    );
END;
GO

-- Professors' course filtering depends on this table.
IF OBJECT_ID(N'dbo.CourseAssignments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CourseAssignments
    (
        id INT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_CourseAssignments PRIMARY KEY,
        professor_id INT NOT NULL,
        course_id INT NOT NULL,
        semester_id INT NOT NULL,

        CONSTRAINT FK_CourseAssignments_Professors
            FOREIGN KEY (professor_id) REFERENCES dbo.Professors(id),
        CONSTRAINT FK_CourseAssignments_Courses
            FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT FK_CourseAssignments_Semesters
            FOREIGN KEY (semester_id) REFERENCES dbo.Semesters(id),
        CONSTRAINT UQ_CourseAssignments_Professor_Course_Semester
            UNIQUE (professor_id, course_id, semester_id)
    );
END;
GO
