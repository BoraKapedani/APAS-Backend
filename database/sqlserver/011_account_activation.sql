/*
 APAS - Individual account activation.
 Stores only hashed activation tokens.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF OBJECT_ID(N'dbo.AccountActivationTokens', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AccountActivationTokens (
        id BIGINT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_AccountActivationTokens PRIMARY KEY,
        user_id INT NOT NULL,
        token_hash NVARCHAR(64) NOT NULL,
        created_at DATETIME2 NOT NULL
            CONSTRAINT DF_AccountActivationTokens_CreatedAt DEFAULT SYSUTCDATETIME(),
        expires_at DATETIME2 NOT NULL,
        used_at DATETIME2 NULL,
        revoked_at DATETIME2 NULL,
        CONSTRAINT FK_AccountActivationTokens_Users
            FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT UQ_AccountActivationTokens_TokenHash
            UNIQUE (token_hash)
    );

    CREATE INDEX IX_AccountActivationTokens_User_Status
        ON dbo.AccountActivationTokens(user_id, used_at, revoked_at, expires_at);
END;
