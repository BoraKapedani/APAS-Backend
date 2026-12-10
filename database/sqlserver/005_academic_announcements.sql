/*
 APAS migration 005: Academic announcements.
 Run once against the existing APAS database in SSMS.
*/
IF OBJECT_ID(N'dbo.AcademicAnnouncements', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicAnnouncements (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AcademicAnnouncements PRIMARY KEY,
        title NVARCHAR(180) NOT NULL,
        body NVARCHAR(4000) NOT NULL,
        author_user_id INT NOT NULL,
        course_id INT NULL,
        priority NVARCHAR(20) NOT NULL CONSTRAINT DF_AcademicAnnouncements_Priority DEFAULT N'NORMAL',
        published_at DATETIME NOT NULL CONSTRAINT DF_AcademicAnnouncements_PublishedAt DEFAULT GETDATE(),
        is_active BIT NOT NULL CONSTRAINT DF_AcademicAnnouncements_IsActive DEFAULT 1,
        CONSTRAINT FK_AcademicAnnouncements_Users FOREIGN KEY (author_user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_AcademicAnnouncements_Courses FOREIGN KEY (course_id) REFERENCES dbo.Courses(id),
        CONSTRAINT CK_AcademicAnnouncements_Priority CHECK (priority IN (N'NORMAL', N'IMPORTANT'))
    );
    CREATE INDEX IX_AcademicAnnouncements_PublishedAt
      ON dbo.AcademicAnnouncements(is_active, published_at DESC);
END;
GO
