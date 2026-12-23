/*
 APAS - Student academic history and cohort structure
 Adds configurable program duration and yearly student progression records.
 Safe to run repeatedly. Seeds academic years 2024-2027 and their semesters.
 Does not fabricate student history; historical cohort rows must be imported/confirmed.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
BEGIN TRANSACTION;

IF COL_LENGTH(N'dbo.StudyPrograms', N'duration_years') IS NULL
    ALTER TABLE dbo.StudyPrograms ADD duration_years INT NULL;

GO

IF NOT EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE name = N'CK_StudyPrograms_DurationYears'
      AND parent_object_id = OBJECT_ID(N'dbo.StudyPrograms')
)
    ALTER TABLE dbo.StudyPrograms
    ADD CONSTRAINT CK_StudyPrograms_DurationYears
    CHECK (duration_years IS NULL OR duration_years BETWEEN 1 AND 8);

-- Set known defaults only. Other degree types remain NULL until configured.
UPDATE dbo.StudyPrograms
SET duration_years = CASE
    WHEN LOWER(LTRIM(RTRIM(degree_level))) LIKE N'%bachelor%' THEN 3
    WHEN LOWER(LTRIM(RTRIM(degree_level))) LIKE N'%master%' THEN 2
    ELSE duration_years
END
WHERE duration_years IS NULL
  AND (
      LOWER(LTRIM(RTRIM(degree_level))) LIKE N'%bachelor%'
      OR LOWER(LTRIM(RTRIM(degree_level))) LIKE N'%master%'
  );

IF OBJECT_ID(N'dbo.StudentAcademicYears', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.StudentAcademicYears (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StudentAcademicYears PRIMARY KEY,
        student_id INT NOT NULL,
        academic_year_id INT NOT NULL,
        program_id INT NOT NULL,
        study_year INT NOT NULL,
        status NVARCHAR(20) NOT NULL CONSTRAINT DF_StudentAcademicYears_Status DEFAULT (N'ACTIVE'),
        created_at DATETIME2 NOT NULL CONSTRAINT DF_StudentAcademicYears_CreatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_StudentAcademicYears_Student_Year UNIQUE (student_id, academic_year_id),
        CONSTRAINT FK_StudentAcademicYears_Students FOREIGN KEY (student_id) REFERENCES dbo.Students(id),
        CONSTRAINT FK_StudentAcademicYears_AcademicYears FOREIGN KEY (academic_year_id) REFERENCES dbo.AcademicYears(id),
        CONSTRAINT FK_StudentAcademicYears_Programs FOREIGN KEY (program_id) REFERENCES dbo.StudyPrograms(id),
        CONSTRAINT CK_StudentAcademicYears_StudyYear CHECK (study_year BETWEEN 1 AND 8),
        CONSTRAINT CK_StudentAcademicYears_Status CHECK (status IN (N'ACTIVE', N'REPEATING', N'INTERRUPTED', N'GRADUATED', N'WITHDRAWN'))
    );

    CREATE INDEX IX_StudentAcademicYears_Group
        ON dbo.StudentAcademicYears(academic_year_id, program_id, study_year, status)
        INCLUDE (student_id);
END;

-- Establish the academic-year calendar requested for APAS.
DECLARE @Years TABLE (label NVARCHAR(20) NOT NULL);
INSERT INTO @Years(label) VALUES (N'2024-2025'), (N'2025-2026'), (N'2026-2027');

INSERT INTO dbo.AcademicYears(label, is_current)
SELECT y.label, CASE WHEN y.label = N'2026-2027' THEN 1 ELSE 0 END
FROM @Years AS y
WHERE NOT EXISTS (SELECT 1 FROM dbo.AcademicYears AS ay WHERE ay.label = y.label);

-- This release targets 2026-2027 as the current academic year.
UPDATE dbo.AcademicYears SET is_current = 0 WHERE is_current = 1;
UPDATE dbo.AcademicYears SET is_current = 1 WHERE label = N'2026-2027';

INSERT INTO dbo.Semesters(academic_year_id, number)
SELECT ay.id, s.number
FROM dbo.AcademicYears AS ay
CROSS JOIN (VALUES (1), (2)) AS s(number)
WHERE ay.label IN (N'2024-2025', N'2025-2026', N'2026-2027')
  AND NOT EXISTS (
      SELECT 1 FROM dbo.Semesters AS existing
      WHERE existing.academic_year_id = ay.id AND existing.number = s.number
  );

COMMIT TRANSACTION;

SELECT ay.id, ay.label, ay.is_current, COUNT(s.id) AS semester_count
FROM dbo.AcademicYears AS ay
LEFT JOIN dbo.Semesters AS s ON s.academic_year_id = ay.id
WHERE ay.label IN (N'2024-2025', N'2025-2026', N'2026-2027')
GROUP BY ay.id, ay.label, ay.is_current
ORDER BY ay.label;
