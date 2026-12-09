-- APAS: profili i drejtuesit akademik
-- Ekzekutoje një herë në databazën APAS përpara se të përdorësh rolin AcademicDirector.

IF OBJECT_ID(N'dbo.AcademicDirectors', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AcademicDirectors (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        user_id INT NOT NULL UNIQUE,
        department_id INT NOT NULL,
        CONSTRAINT FK_AcademicDirectors_Users
            FOREIGN KEY (user_id) REFERENCES dbo.Users(id),
        CONSTRAINT FK_AcademicDirectors_Departments
            FOREIGN KEY (department_id) REFERENCES dbo.Departments(id)
    );
END;
