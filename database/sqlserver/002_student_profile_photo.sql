/*
 APAS migration: persist student profile photo filename.
 Run once against the existing APAS database in SSMS.
*/
IF COL_LENGTH(N'dbo.Students', N'profile_photo_path') IS NULL
BEGIN
    ALTER TABLE dbo.Students
    ADD profile_photo_path NVARCHAR(255) NULL;
END;
