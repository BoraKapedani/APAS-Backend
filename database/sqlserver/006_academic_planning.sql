/*
 APAS - Academic planning module
 Adds timetable sessions and exam scheduling.
 Safe to run repeatedly against an existing APAS database.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRANSACTION;

IF OBJECT_ID(N'dbo.AcademicSchedules', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicSchedules (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AcademicSchedules PRIMARY KEY,
        course_assignment_id INT NOT NULL,
        day_of_week INT NOT NULL,
        start_time TIME(0) NOT NULL,
        end_time TIME(0) NOT NULL,
        room NVARCHAR(100) NOT NULL,
        session_type NVARCHAR(20) NOT NULL CONSTRAINT DF_AcademicSchedules_Type DEFAULT (N'LECTURE'),
        is_active BIT NOT NULL CONSTRAINT DF_AcademicSchedules_IsActive DEFAULT (1),
        created_at DATETIME2 NOT NULL CONSTRAINT DF_AcademicSchedules_CreatedAt DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_AcademicSchedules_CourseAssignments
            FOREIGN KEY (course_assignment_id) REFERENCES dbo.CourseAssignments(id),
        CONSTRAINT CK_AcademicSchedules_Day CHECK (day_of_week BETWEEN 1 AND 7),
        CONSTRAINT CK_AcademicSchedules_TimeRange CHECK (start_time < end_time),
        CONSTRAINT CK_AcademicSchedules_Type CHECK (session_type IN (N'LECTURE', N'SEMINAR', N'LAB'))
    );
    CREATE INDEX IX_AcademicSchedules_Day_Time
        ON dbo.AcademicSchedules(day_of_week, start_time, end_time)
        INCLUDE (course_assignment_id, room, is_active);
END;

IF OBJECT_ID(N'dbo.AcademicExams', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicExams (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AcademicExams PRIMARY KEY,
        course_assignment_id INT NOT NULL,
        exam_type NVARCHAR(20) NOT NULL,
        exam_date DATE NOT NULL,
        start_time TIME(0) NOT NULL,
        end_time TIME(0) NOT NULL,
        room NVARCHAR(100) NOT NULL,
        notes NVARCHAR(1000) NULL,
        status NVARCHAR(20) NOT NULL CONSTRAINT DF_AcademicExams_Status DEFAULT (N'DRAFT'),
        created_by_user_id INT NOT NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_AcademicExams_CreatedAt DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_AcademicExams_CourseAssignments
            FOREIGN KEY (course_assignment_id) REFERENCES dbo.CourseAssignments(id),
        CONSTRAINT FK_AcademicExams_Users
            FOREIGN KEY (created_by_user_id) REFERENCES dbo.Users(id),
        CONSTRAINT CK_AcademicExams_Type
            CHECK (exam_type IN (N'MIDTERM', N'FINAL', N'MAKEUP', N'OTHER')),
        CONSTRAINT CK_AcademicExams_Status
            CHECK (status IN (N'DRAFT', N'PUBLISHED', N'CANCELLED')),
        CONSTRAINT CK_AcademicExams_TimeRange CHECK (start_time < end_time)
    );
    CREATE INDEX IX_AcademicExams_Date_Time
        ON dbo.AcademicExams(exam_date, start_time, end_time)
        INCLUDE (course_assignment_id, room, status);
END;

COMMIT TRANSACTION;
