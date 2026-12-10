/*
 APAS migration: persist the selected student profile avatar.
 Run once against the existing APAS database in SSMS.
*/
IF COL_LENGTH(N'dbo.Students', N'profile_avatar_key') IS NULL
BEGIN
    ALTER TABLE dbo.Students
    ADD profile_avatar_key NVARCHAR(40) NULL;
END;
