# Student Groups

Student Groups provides concrete group sections for each combination of academic year, study programme and study year (for example, Group A and Group B for first-year students).

## Database migration

Prerequisite: the APAS database must already contain the `StudentAcademicYears` table from `009_student_academic_history.sql`.

Run `database/sqlserver/012_student_groups.sql` once in SSMS against the APAS database. The migration is safe to run more than once. It:

- creates `StudentGroups` with its academic year, programme, study year, name and optional capacity;
- adds nullable `group_id` to `StudentAcademicYears`;
- creates `StudentGroupHistory` to record initial assignments, transfers and removals;
- adds an index for group membership lookups.

The migration does not create sample groups or assign existing students. Existing accounts and academic history are left unchanged.

## How group membership works

A group belongs to one academic year, one study programme and one study year. A student is assigned through their `StudentAcademicYears` record, rather than directly on the permanent `Students` profile. This lets the student's group differ across academic years without overwriting earlier years.

Only students with an annual record in the selected academic year/programme/study year and status `ACTIVE` or `REPEATING` can be assigned. Before assigning students, create/import their annual academic history.

Moving a student to another group updates the current `group_id` and appends a row to `StudentGroupHistory`. Removing a student from a group also appends a history row. Groups with students cannot be archived; empty groups can be archived without deleting history.

Group capacity is optional. When configured, the API rejects assignments that would exceed it.

## API

All group-management endpoints require Administrator or AcademicDirector authentication. AcademicDirector access is restricted to the department on the director's profile.

- `GET /api/v1/students/groups/options` – academic years and programmes available to the current role.
- `GET /api/v1/students/groups` – list groups, optionally filtered by academic year, programme and study year.
- `POST /api/v1/students/groups` – create a group.
- `PATCH /api/v1/students/groups/{group_id}` – rename, change capacity or archive an empty group.
- `GET /api/v1/students/groups/eligible-students` – list students with eligible annual records; includes their current group.
- `GET /api/v1/students/groups/{group_id}/students` – list the group's students.
- `POST /api/v1/students/groups/{group_id}/assignments` – assign or transfer a batch of students (up to 500 per request).
- `DELETE /api/v1/students/groups/{group_id}/students/{student_id}` – remove a student's current group assignment.
- `GET /api/v1/students/groups/{group_id}/history` – view the assignment/transfer history involving that group.

## Current scope

The module currently manages programme/year group membership and its history. Timetable sessions remain attached to course assignments, not individual student groups. Linking seminars/laboratories and timetable slots to particular groups is a separate follow-up extension.
