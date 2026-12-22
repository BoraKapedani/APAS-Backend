# APAS Backend

Backend service for **APAS – Academic Performance Analytics System**.

## Technology
- Python 3.12+
- FastAPI
- SQLAlchemy 2
- Microsoft SQL Server
- REST API

## Local setup
1. Install Python 3.12+ and Microsoft ODBC Driver 18 for SQL Server.
2. Create a virtual environment: `python -m venv .venv`.
3. Activate it.
4. Install dependencies: `pip install -r requirements-dev.txt`.
5. Copy `.env.example` to `.env` and configure the SQL Server connection.
6. Start the API: `uvicorn app.main:app --reload`.
7. Open `http://127.0.0.1:8000/docs` for interactive API documentation.

## SQL Server database initialization
1. In SQL Server Management Studio (SSMS), create an empty database named `APAS`.
2. Open `database/sqlserver/001_initial_schema.sql`.
3. Select the `APAS` database and execute the script.
4. The script creates the initial relational schema and inserts the four role names. It does **not** create users or default passwords.
5. Set `DATABASE_URL` in your local `.env` file. Example for SQL Server Authentication:

```env
DATABASE_URL=mssql+pyodbc://YOUR_USER:YOUR_PASSWORD@localhost/APAS?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

If your SQL Server instance is named, include it in the host portion as appropriate for your local setup. URL-encode special characters in the username or password. Do not commit the real `.env` file.

## Initial API
- `GET /` – API status
- `GET /health` – health check

## Database notes
- SQL Server is the source of truth; the frontend must never connect directly to it.
- The grade scale is constrained to integer values from 4 through 10.
- A single final grade is currently modeled per enrollment. A formal resit/repeated-course policy should be agreed before implementing multiple attempts.
- The schema script is an initial baseline for a new database. It is not a migration framework and should not be rerun as a substitute for versioned migrations after schema changes.

## Architecture
The backend owns business rules, authorization and all database access. The React frontend communicates with it through versioned REST endpoints under `/api/v1`.

Never commit real passwords, tokens, or database credentials. Use environment variables for local configuration.


## Authentication and security controls

After the initial database schema, apply the versioned SQL Server migrations in order:
- `database/sqlserver/007_authenticator_mfa.sql` – MFA enrollment and recovery-code storage.
- `database/sqlserver/008_login_sessions_audit.sql` – login throttling, revocable sessions and security audit events.

The MFA encryption key must remain private in the local `.env` file. Keep the same key for the lifetime of the encrypted MFA secrets.

Password login is rate-limited using hashed account and account/IP identifiers. Defaults allow up to 10 failed attempts per account and 5 failed attempts for an account/IP pair within 15 minutes. Old attempt records are pruned after the configured retention period.

Each successful login creates a server-side session associated with a unique token identifier. Protected API requests reject expired or revoked sessions. Users can inspect their active sessions through `GET /api/v1/auth/sessions`, revoke one of their sessions through `DELETE /api/v1/auth/sessions/{session_id}`, and end the current session through `POST /api/v1/auth/logout`.

Security events are stored in `SecurityAuditLogs`. The administrator-only `GET /api/v1/auth/audit-events` endpoint returns the most recent events. Passwords, authenticator codes, recovery codes and raw login identifiers are never written to the audit log.
