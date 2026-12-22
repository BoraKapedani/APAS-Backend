/*
 APAS - Authenticator-based multi-factor authentication
 Run once against the existing APAS database using SSMS.
 TOTP secrets are encrypted by the API before they are stored here.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF OBJECT_ID(N'dbo.UserMFA', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserMFA (
        user_id INT NOT NULL CONSTRAINT PK_UserMFA PRIMARY KEY,
        secret_encrypted NVARCHAR(512) NULL,
        pending_secret_encrypted NVARCHAR(512) NULL,
        is_enabled BIT NOT NULL CONSTRAINT DF_UserMFA_IsEnabled DEFAULT (0),
        last_used_timecode BIGINT NULL,
        recovery_code_hashes NVARCHAR(MAX) NOT NULL CONSTRAINT DF_UserMFA_RecoveryCodes DEFAULT (N'[]'),
        failed_attempts INT NOT NULL CONSTRAINT DF_UserMFA_FailedAttempts DEFAULT (0),
        locked_until DATETIME2 NULL,
        challenge_jti_hash NVARCHAR(64) NULL,
        CONSTRAINT FK_UserMFA_Users FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT CK_UserMFA_FailedAttempts CHECK (failed_attempts >= 0),
        CONSTRAINT CK_UserMFA_EnabledSecret CHECK (is_enabled = 0 OR secret_encrypted IS NOT NULL)
    );
END;
