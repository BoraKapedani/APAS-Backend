# APAS Academic Planning – Role and Process Flow

## Purpose

The academic planning module adds timetable and exam management without replacing the existing student dashboard, grades, academic analytics, profiles, or announcements.

## Role permissions

| Role | Course assignments | Timetable | Exams |
|---|---|---|---|
| Administrator | Create and view all assignments | Create, view, and remove schedules system-wide | Create, view, publish, and cancel |
| AcademicDirector | Create and view assignments only within the assigned department | Create, view, and remove schedules within the assigned department | Create, view, publish, and cancel within the assigned department |
| Professor | View own assignments | View own assigned-course schedule | Create and edit own draft exams; cannot publish |
| Student | No access to assignment management | View schedules only for courses and semesters in their enrollments | View only published exams for their enrolled courses |

The API applies authorization and department/enrollment filters on the server. Hiding a navigation item is not treated as an authorization boundary.

## Recommended operational workflow

1. Administrator or AcademicDirector creates/maintains users, study programs, courses, academic years, and semesters using the existing modules.
2. Administrator or AcademicDirector creates a course assignment that links one professor, one course, and one semester.
3. Administrator or AcademicDirector uses the assignment to create the recurring weekly timetable session (lecture, seminar, or lab).
4. Professor views their own assigned courses and timetable. The professor can submit an exam date as a draft.
5. Administrator or AcademicDirector checks the proposed exam, then publishes it. A published exam is visible to students.
6. Student sees only timetable sessions and published exams for the exact courses and semesters in their enrollments.
7. When a schedule changes, the administrator/director removes the old schedule entry and adds the corrected one. Cancelled exams remain recorded for audit/history.

## Semester mapping

`Courses.semester_number` represents the position of a course in the study programme (for example 1 through 6). `Semesters.number` represents the term within one academic year and is therefore 1 or 2. The mapping is:

- Curriculum semesters 1, 3, 5, ... map to academic-year semester 1.
- Curriculum semesters 2, 4, 6, ... map to academic-year semester 2.

The same mapping is applied when creating course assignments and student enrollments, and in their frontend selectors.

## Conflict validation

When a schedule or exam is created or edited, the API checks for overlapping periods in the same semester:
- Room conflicts.
- Professor conflicts.
- Student conflicts for students enrolled in both courses.

An overlap produces HTTP 409 rather than silently saving a conflicting event.

## API endpoints

- `GET /api/v1/planning/options` – administrative selection data, filtered to a director's department.
- `GET /api/v1/planning/assignments` – visible course assignments by role.
- `POST /api/v1/planning/assignments` – create an assignment (Administrator/AcademicDirector).
- `DELETE /api/v1/planning/assignments/{id}` – delete only if no schedule or exam is linked.
- `GET /api/v1/planning/schedule` – role-filtered timetable.
- `POST /api/v1/planning/schedule` – create a timetable session (Administrator/AcademicDirector).
- `PUT /api/v1/planning/schedule/{id}` – update a timetable session (Administrator/AcademicDirector).
- `DELETE /api/v1/planning/schedule/{id}` – deactivate a timetable session (Administrator/AcademicDirector).
- `GET /api/v1/planning/exams` – role-filtered exams; students receive published exams only.
- `POST /api/v1/planning/exams` – create an exam draft.
- `PUT /api/v1/planning/exams/{id}` – update an exam; professors may edit only their own drafts.
- `PATCH /api/v1/planning/exams/{id}/status` – publish/cancel (Administrator/AcademicDirector).

## Database migration

After pulling the backend changes, execute `database/sqlserver/006_academic_planning.sql` once in SSMS against the APAS database. The script uses existence checks and does not remove existing records. It creates:

- `dbo.AcademicSchedules`
- `dbo.AcademicExams`

The migration references the existing `dbo.CourseAssignments` and `dbo.Users` tables. Back up the database before applying schema changes in a production environment.

## Notes

- The original APAS modules remain in place.
- Announcements remain available through their existing route and are fetched only when the user opens the Announcements page, so an announcements API error does not block dashboard loading.
- The first version includes create/remove schedule controls; the backend also exposes schedule update and exam update endpoints for later inline editing UI.
