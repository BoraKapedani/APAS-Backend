/*
 APAS - Login throttling, revocable sessions and security audit trail.
 Run once against the existing APAS database using SSMS.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF OBJECT_ID(N'dbo.LoginAttempts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.LoginAttempts (
        id BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_LoginAttempts PRIMARY KEY,
        bucket_type NVARCHAR(20) NOT NULL,
        bucket_hash NVARCHAR(64) NOT NULL,
        attempted_at DATETIME2 NOT NULL CONSTRAINT DF_LoginAttempts_AttemptedAt DEFAULT SYSUTCDATETIME()
    );
    CREATE INDEX IX_LoginAttempts_Bucket_Time
        ON dbo.LoginAttempts(bucket_hash, attempted_at);
END;

IF OBJECT_ID(N'dbo.UserSessions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserSessions (
        session_id NVARCHAR(64) NOT NULL CONSTRAINT PK_UserSessions PRIMARY KEY,
        token_jti_hash NVARCHAR(64) NOT NULL,
        user_id INT NOT NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_UserSessions_CreatedAt DEFAULT SYSUTCDATETIME(),
        expires_at DATETIME2 NOT NULL,
        revoked_at DATETIME2 NULL,
        ip_address NVARCHAR(45) NULL,
        user_agent NVARCHAR(512) NULL,
        CONSTRAINT FK_UserSessions_Users FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT UQ_UserSessions_TokenJtiHash UNIQUE (token_jti_hash)
    );
    CREATE INDEX IX_UserSessions_User_Active
        ON dbo.UserSessions(user_id, revoked_at, expires_at);
END;

IF OBJECT_ID(N'dbo.SecurityAuditLogs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SecurityAuditLogs (
        id BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_SecurityAuditLogs PRIMARY KEY,
        user_id INT NULL,
        event_type NVARCHAR(80) NOT NULL,
        success BIT NOT NULL,
        ip_address NVARCHAR(45) NULL,
        user_agent NVARCHAR(512) NULL,
        details_json NVARCHAR(MAX) NULL,
        created_at DATETIME2 NOT NULL CONSTRAINT DF_SecurityAuditLogs_CreatedAt DEFAULT SYSUTCDATETIME()
    );
    CREATE INDEX IX_SecurityAuditLogs_CreatedAt
        ON dbo.SecurityAuditLogs(created_at DESC);
    CREATE INDEX IX_SecurityAuditLogs_User_CreatedAt
        ON dbo.SecurityAuditLogs(user_id, created_at DESC);
END;
