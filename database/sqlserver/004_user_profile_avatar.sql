/*
 APAS migration: make profile avatars available to every user role.
 Run once against the existing APAS database in SSMS.
*/
IF COL_LENGTH(N'dbo.Users', N'profile_avatar_key') IS NULL
BEGIN
    ALTER TABLE dbo.Users
    ADD profile_avatar_key NVARCHAR(40) NULL;
END;
GO

IF COL_LENGTH(N'dbo.Students', N'profile_avatar_key') IS NOT NULL
BEGIN
    UPDATE u
    SET u.profile_avatar_key = s.profile_avatar_key
    FROM dbo.Users AS u
    INNER JOIN dbo.Students AS s ON s.user_id = u.id
    WHERE u.profile_avatar_key IS NULL
      AND s.profile_avatar_key IS NOT NULL;
END;
GO
