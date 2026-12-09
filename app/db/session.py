
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


engine = None
SessionLocal = None

if settings.SQL_SERVER:
    connection_url = URL.create(
        "mssql+pyodbc",
        host=settings.SQL_SERVER,
        database=settings.SQL_DATABASE,
        query={
            "driver": settings.ODBC_DRIVER,
            "trusted_connection": (
                "yes" if settings.SQL_TRUSTED_CONNECTION else "no"
            ),
            "TrustServerCertificate": (
                "yes" if settings.SQL_TRUST_SERVER_CERTIFICATE else "no"
            ),
        },
    )

    engine = create_engine(
        connection_url,
        pool_pre_ping=True,
        pool_recycle=1800,
    )

    SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )


def get_db():
    if SessionLocal is None:
        raise RuntimeError(
            "Database is not configured. Check SQL_SERVER in your .env file."
        )

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
