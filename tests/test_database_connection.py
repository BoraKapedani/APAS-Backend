
from sqlalchemy import text
from app.db.session import engine


def test_database_connection():
    assert engine is not None

    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT DB_NAME()")
        ).scalar_one()

    assert result == "APAS"
