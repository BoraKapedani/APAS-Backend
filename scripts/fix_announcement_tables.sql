/*
 APAS - Safe repair for the academic announcements module.
 Run against the APAS database in SQL Server Management Studio.
 This script does not delete or alter existing announcement data.
*/

IF OBJECT_ID(N'dbo.AcademicAnnouncements', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicAnnouncements (
        id INT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_AcademicAnnouncements PRIMARY KEY,
        title NVARCHAR(180) NOT NULL,
        body NVARCHAR(4000) NOT NULL,
        author_user_id INT NOT NULL,
        course_id INT NULL,
        priority NVARCHAR(20) NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_Priority DEFAULT (N'NORMAL'),
        published_at DATETIME NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_PublishedAt DEFAULT (GETDATE()),
        is_active BIT NOT NULL
            CONSTRAINT DF_AcademicAnnouncements_IsActive DEFAULT (1),
        CONSTRAINT FK_AcademicAnnouncements_Users
            FOREIGN KEY (author_user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_AcademicAnnouncements_Courses
            FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT CK_AcademicAnnouncements_Priority
            CHECK (priority IN (N'NORMAL', N'IMPORTANT'))
    );
END;
GO

IF OBJECT_ID(N'dbo.AcademicAnnouncements', N'U') IS NOT NULL
   AND NOT EXISTS (
       SELECT 1 FROM sys.indexes
       WHERE name = N'IX_AcademicAnnouncements_PublishedAt'
         AND object_id = OBJECT_ID(N'dbo.AcademicAnnouncements')
   )
BEGIN
    CREATE INDEX IX_AcademicAnnouncements_PublishedAt
      ON dbo.AcademicAnnouncements(is_active, published_at DESC);
END;
GO

-- CourseAssignments is already part of the APAS initial schema.
-- Create it only on installations where that table is genuinely missing.
IF OBJECT_ID(N'dbo.CourseAssignments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.CourseAssignments (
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
