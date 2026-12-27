/*
 APAS - Student group management
 Adds a concrete group for each programme, study year and academic year.
 StudentAcademicYears keeps the current group; StudentGroupHistory preserves every transfer.
 Run after 009_student_academic_history.sql.
*/

USE APAS;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;

IF OBJECT_ID(N'dbo.StudentGroups', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.StudentGroups (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StudentGroups PRIMARY KEY,
        academic_year_id INT NOT NULL,
        program_id INT NOT NULL,
        study_year INT NOT NULL,
        name NVARCHAR(40) NOT NULL,
        capacity INT NULL,
        is_active BIT NOT NULL CONSTRAINT DF_StudentGroups_IsActive DEFAULT (1),
        created_by_user_id INT NOT NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_StudentGroups_CreatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_StudentGroups_Academic_Program_Year_Name UNIQUE (academic_year_id, program_id, study_year, name),
        CONSTRAINT CK_StudentGroups_StudyYear CHECK (study_year BETWEEN 1 AND 8),
        CONSTRAINT CK_StudentGroups_Capacity CHECK (capacity IS NULL OR capacity > 0),
        CONSTRAINT FK_StudentGroups_AcademicYears FOREIGN KEY (academic_year_id) REFERENCES dbo.AcademicYears(id),
        CONSTRAINT FK_StudentGroups_Programs FOREIGN KEY (program_id) REFERENCES dbo.StudyPrograms(id),
        CONSTRAINT FK_StudentGroups_Creator FOREIGN KEY (created_by_user_id) REFERENCES dbo.Users(id)
    );
END;

IF COL_LENGTH(N'dbo.StudentAcademicYears', N'group_id') IS NULL
    ALTER TABLE dbo.StudentAcademicYears ADD group_id INT NULL;

IF NOT EXISTS (
    SELECT 1 FROM sys.foreign_keys
    WHERE name = N'FK_StudentAcademicYears_StudentGroups'
      AND parent_object_id = OBJECT_ID(N'dbo.StudentAcademicYears')
)
    ALTER TABLE dbo.StudentAcademicYears
    ADD CONSTRAINT FK_StudentAcademicYears_StudentGroups
    FOREIGN KEY (group_id) REFERENCES dbo.StudentGroups(id);

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_StudentAcademicYears_GroupId'
      AND object_id = OBJECT_ID(N'dbo.StudentAcademicYears')
)
    CREATE INDEX IX_StudentAcademicYears_GroupId
    ON dbo.StudentAcademicYears(group_id, academic_year_id, program_id, study_year)
    INCLUDE (student_id, status);

IF OBJECT_ID(N'dbo.StudentGroupHistory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.StudentGroupHistory (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StudentGroupHistory PRIMARY KEY,
        student_academic_year_id INT NOT NULL,
        previous_group_id INT NULL,
        new_group_id INT NULL,
        changed_by_user_id INT NOT NULL,
        reason NVARCHAR(240) NULL,
        changed_at DATETIME2 NOT NULL CONSTRAINT DF_StudentGroupHistory_ChangedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT FK_StudentGroupHistory_StudentAcademicYears FOREIGN KEY (student_academic_year_id) REFERENCES dbo.StudentAcademicYears(id),
        CONSTRAINT FK_StudentGroupHistory_PreviousGroup FOREIGN KEY (previous_group_id) REFERENCES dbo.StudentGroups(id),
        CONSTRAINT FK_StudentGroupHistory_NewGroup FOREIGN KEY (new_group_id) REFERENCES dbo.StudentGroups(id),
        CONSTRAINT FK_StudentGroupHistory_ChangedBy FOREIGN KEY (changed_by_user_id) REFERENCES dbo.Users(id)
    );

END;

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_StudentGroupHistory_StudentYear'
      AND object_id = OBJECT_ID(N'dbo.StudentGroupHistory')
)
    CREATE INDEX IX_StudentGroupHistory_StudentYear
        ON dbo.StudentGroupHistory(student_academic_year_id, changed_at DESC);

SELECT
    (SELECT COUNT(*) FROM dbo.StudentGroups) AS groups_created,
    (SELECT COUNT(*) FROM dbo.StudentAcademicYears WHERE group_id IS NOT NULL) AS students_assigned;
