
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "APAS API"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    # Database configuration
    DATABASE_URL: str = ""
    SQL_SERVER: str = ""
    SQL_DATABASE: str = "APAS"
    ODBC_DRIVER: str = "ODBC Driver 17 for SQL Server"
    SQL_TRUSTED_CONNECTION: bool = True
    SQL_TRUST_SERVER_CERTIFICATE: bool = True

    # Authentication
    JWT_SECRET_KEY: str = "development-only-change-this-secret"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]


settings = Settings()
