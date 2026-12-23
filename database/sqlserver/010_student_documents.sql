/* APAS - Student documents. Creates metadata only; uploaded PDF files are stored by the API. */
SET NOCOUNT ON;
IF OBJECT_ID(N'dbo.StudentDocuments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.StudentDocuments (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StudentDocuments PRIMARY KEY,
        student_id INT NOT NULL,
        title NVARCHAR(160) NOT NULL,
        category NVARCHAR(40) NOT NULL,
        description NVARCHAR(500) NULL,
        original_filename NVARCHAR(255) NOT NULL,
        stored_filename NVARCHAR(80) NOT NULL,
        file_size INT NOT NULL,
        uploaded_by_user_id INT NOT NULL,
        is_active BIT NOT NULL CONSTRAINT DF_StudentDocuments_IsActive DEFAULT (1),
        created_at DATETIME2 NOT NULL CONSTRAINT DF_StudentDocuments_CreatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT FK_StudentDocuments_Students FOREIGN KEY (student_id) REFERENCES dbo.Students(id),
        CONSTRAINT FK_StudentDocuments_Users FOREIGN KEY (uploaded_by_user_id) REFERENCES dbo.Users(id),
        CONSTRAINT UQ_StudentDocuments_StoredFilename UNIQUE (stored_filename),
        CONSTRAINT CK_StudentDocuments_FileSize CHECK (file_size BETWEEN 1 AND 10485760)
    );
    CREATE INDEX IX_StudentDocuments_Student_Active ON dbo.StudentDocuments(student_id, is_active, created_at DESC);
END;
