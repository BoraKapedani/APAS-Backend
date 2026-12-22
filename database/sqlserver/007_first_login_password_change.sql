/*
 APAS - First-login password change for provisioned student and professor accounts.
 Safe to run more than once.
*/
IF COL_LENGTH('dbo.Users', 'must_change_password') IS NULL
BEGIN
    ALTER TABLE dbo.Users
    ADD must_change_password BIT NOT NULL
        CONSTRAINT DF_Users_MustChangePassword DEFAULT (0);
END;
