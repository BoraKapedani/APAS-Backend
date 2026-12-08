# APAS Backend

Backend service for **APAS – Academic Performance Analytics System**.

## Technology
- Python 3.12+
- FastAPI
- SQLAlchemy 2
- Microsoft SQL Server
- REST API

## Local setup
1. Create a virtual environment: `python -m venv .venv`.
2. Activate it.
3. Install dependencies: `pip install -r requirements-dev.txt`.
4. Copy `.env.example` to `.env` and configure the SQL Server connection.
5. Start the API: `uvicorn app.main:app --reload`.
6. Open `http://127.0.0.1:8000/docs` for interactive API documentation.

## Initial API
- `GET /` – API status
- `GET /health` – health check

## Architecture
The backend owns business rules, authorization and all database access. The React frontend communicates with it through versioned REST endpoints under `/api/v1`.

Never commit real passwords, tokens, or database credentials. Use environment variables for local configuration.
