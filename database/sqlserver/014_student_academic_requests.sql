/*
    APAS - Student Academic Requests
    Creates the workflow table for student requests for official academic documents.
    Safe to execute more than once.
*/
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.StudentAcademicRequests', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.StudentAcademicRequests
        (
            id INT IDENTITY(1,1) NOT NULL,
            student_id INT NOT NULL,
            request_type VARCHAR(40) NOT NULL,
            details NVARCHAR(500) NULL,
            status VARCHAR(20) NOT NULL
                CONSTRAINT DF_StudentAcademicRequests_Status DEFAULT ('SUBMITTED'),
            admin_note NVARCHAR(1000) NULL,
            reviewed_by_user_id INT NULL,
            reviewed_at DATETIME2(0) NULL,
            requested_at DATETIME2(0) NOT NULL
                CONSTRAINT DF_StudentAcademicRequests_RequestedAt DEFAULT (SYSUTCDATETIME()),
            updated_at DATETIME2(0) NOT NULL
                CONSTRAINT DF_StudentAcademicRequests_UpdatedAt DEFAULT (SYSUTCDATETIME()),

            CONSTRAINT PK_StudentAcademicRequests PRIMARY KEY CLUSTERED (id),
            CONSTRAINT FK_StudentAcademicRequests_Students
                FOREIGN KEY (student_id) REFERENCES dbo.Students(id),
            CONSTRAINT FK_StudentAcademicRequests_ReviewedBy
                FOREIGN KEY (reviewed_by_user_id) REFERENCES dbo.Users(id),
            CONSTRAINT CK_StudentAcademicRequests_Type CHECK
                (request_type IN ('ENROLLMENT_CERTIFICATE', 'TRANSCRIPT', 'STUDENT_STATUS', 'OTHER')),
            CONSTRAINT CK_StudentAcademicRequests_Status CHECK
                (status IN ('SUBMITTED', 'IN_REVIEW', 'APPROVED', 'REJECTED', 'COMPLETED'))
        );
    END;

    IF NOT EXISTS
    (
        SELECT 1 FROM sys.indexes
        WHERE name = N'IX_StudentAcademicRequests_Student_RequestedAt'
          AND object_id = OBJECT_ID(N'dbo.StudentAcademicRequests')
    )
    BEGIN
        CREATE INDEX IX_StudentAcademicRequests_Student_RequestedAt
            ON dbo.StudentAcademicRequests(student_id, requested_at DESC);
    END;

    IF NOT EXISTS
    (
        SELECT 1 FROM sys.indexes
        WHERE name = N'IX_StudentAcademicRequests_Status_RequestedAt'
          AND object_id = OBJECT_ID(N'dbo.StudentAcademicRequests')
    )
    BEGIN
        CREATE INDEX IX_StudentAcademicRequests_Status_RequestedAt
            ON dbo.StudentAcademicRequests(status, requested_at DESC);
    END;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
