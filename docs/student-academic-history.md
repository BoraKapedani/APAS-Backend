# Student academic history (2024-2027)

Run `database/sqlserver/009_student_academic_history.sql` once in SSMS against the APAS database before deploying the updated backend.

The migration:
- creates academic years `2024-2025`, `2025-2026`, and `2026-2027`, each with semesters 1 and 2;
- marks `2026-2027` as the current academic year;
- adds nullable `StudyPrograms.duration_years`, setting Bachelor programs to 3 years and Master programs to 2 years;
- creates `StudentAcademicYears` to preserve each student's program, study year, and status for each academic year.

It intentionally does not fabricate progression rows for existing students. Import only verified university records.

## CSV format

Use `database/templates/student_academic_history_template.csv`.

Required columns:
- `student_number`: existing APAS student number;
- `academic_year`: exact label, e.g. `2024-2025`;
- `program_id`: existing StudyPrograms.id;
- `study_year`: 1-3 for Bachelor or 1-2 for Master;
- `status`: ACTIVE, REPEATING, INTERRUPTED, GRADUATED, or WITHDRAWN.

A student may have one row per academic year. Duplicate student/year pairs are rejected. The import is transactional: if validation fails, no rows are inserted. The upload limit is 5,000 rows and 2 MB.

## API

All endpoints require Administrator or AcademicDirector authentication:
- `GET /api/v1/students/academic-groups` — grouped counts by year, program, study year, and status. AcademicDirector is restricted to their department.
- `GET /api/v1/students/{student_id}/academic-history` — a student's yearly history.
- `POST /api/v1/students/academic-history` — create one progression record.
- `POST /api/v1/students/academic-history/import` — import the CSV file.

The current student profile continues to hold the student's current program and admission year. `StudentAcademicYears` stores historical progression snapshots.
