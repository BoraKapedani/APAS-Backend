/*
 APAS - Group-based academic planning and announcements.
 Adds optional group targeting while preserving existing ungrouped assignments and notices.
 Run after 012_student_groups.sql.
*/
USE APAS;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CourseAssignments', N'U') IS NULL
        THROW 51301, 'CourseAssignments table is missing.', 1;
    IF OBJECT_ID(N'dbo.StudentGroups', N'U') IS NULL
        THROW 51302, 'StudentGroups table is missing. Run migration 012 first.', 1;
    IF OBJECT_ID(N'dbo.AcademicAnnouncements', N'U') IS NULL
        THROW 51303, 'AcademicAnnouncements table is missing.', 1;

    IF COL_LENGTH(N'dbo.CourseAssignments', N'group_id') IS NULL
        ALTER TABLE dbo.CourseAssignments ADD group_id INT NULL;

    IF NOT EXISTS (
        SELECT 1 FROM sys.foreign_keys
        WHERE name = N'FK_CourseAssignments_StudentGroups'
          AND parent_object_id = OBJECT_ID(N'dbo.CourseAssignments')
    )
        ALTER TABLE dbo.CourseAssignments
        ADD CONSTRAINT FK_CourseAssignments_StudentGroups
        FOREIGN KEY (group_id) REFERENCES dbo.StudentGroups(id);

    IF EXISTS (
        SELECT 1 FROM sys.key_constraints
        WHERE name = N'UQ_CourseAssignments_Professor_Course_Semester'
          AND parent_object_id = OBJECT_ID(N'dbo.CourseAssignments')
    )
        ALTER TABLE dbo.CourseAssignments
        DROP CONSTRAINT UQ_CourseAssignments_Professor_Course_Semester;

    IF NOT EXISTS (
        SELECT 1 FROM sys.key_constraints
        WHERE name = N'UQ_CourseAssignments_Professor_Course_Semester_Group'
          AND parent_object_id = OBJECT_ID(N'dbo.CourseAssignments')
    )
        ALTER TABLE dbo.CourseAssignments
        ADD CONSTRAINT UQ_CourseAssignments_Professor_Course_Semester_Group
        UNIQUE (professor_id, course_id, semester_id, group_id);

    IF NOT EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE name = N'IX_CourseAssignments_GroupId'
          AND object_id = OBJECT_ID(N'dbo.CourseAssignments')
    )
        CREATE INDEX IX_CourseAssignments_GroupId
        ON dbo.CourseAssignments(group_id, semester_id);

    IF COL_LENGTH(N'dbo.AcademicAnnouncements', N'group_id') IS NULL
        ALTER TABLE dbo.AcademicAnnouncements ADD group_id INT NULL;

    IF NOT EXISTS (
        SELECT 1 FROM sys.foreign_keys
        WHERE name = N'FK_AcademicAnnouncements_StudentGroups'
          AND parent_object_id = OBJECT_ID(N'dbo.AcademicAnnouncements')
    )
        ALTER TABLE dbo.AcademicAnnouncements
        ADD CONSTRAINT FK_AcademicAnnouncements_StudentGroups
        FOREIGN KEY (group_id) REFERENCES dbo.StudentGroups(id);

    IF NOT EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE name = N'IX_AcademicAnnouncements_Group_Active'
          AND object_id = OBJECT_ID(N'dbo.AcademicAnnouncements')
    )
        CREATE INDEX IX_AcademicAnnouncements_Group_Active
        ON dbo.AcademicAnnouncements(group_id, is_active, published_at DESC);

    COMMIT TRANSACTION;
    PRINT 'APAS group-based academic planning migration completed successfully.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    PRINT 'Migration failed. Transaction rolled back.';
    THROW;
END CATCH;
GO

SELECT
    COL_LENGTH(N'dbo.CourseAssignments', N'group_id') AS course_assignment_group_id_column,
    COL_LENGTH(N'dbo.AcademicAnnouncements', N'group_id') AS announcement_group_id_column;
GO
