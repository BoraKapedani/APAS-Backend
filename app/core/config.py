from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "APAS API"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = ""
    SQL_SERVER: str = ""
    SQL_DATABASE: str = "APAS"
    ODBC_DRIVER: str = "ODBC Driver 17 for SQL Server"
    SQL_TRUSTED_CONNECTION: bool = True
    SQL_TRUST_SERVER_CERTIFICATE: bool = True

    JWT_SECRET_KEY: str = "development-only-change-this-secret"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    MFA_ENCRYPTION_KEY: str = ""
    MFA_ISSUER: str = "APAS"
    MFA_REQUIRED_ROLES: str = "Administrator,AcademicDirector"
    MFA_CHALLENGE_EXPIRE_MINUTES: int = 3
    MFA_MAX_FAILED_CODES: int = 5
    MFA_LOCK_MINUTES: int = 10

    CORS_ORIGINS: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def mfa_required_roles(self) -> set[str]:
        return {role.strip() for role in self.MFA_REQUIRED_ROLES.split(",") if role.strip()}

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.APP_ENV.strip().lower() == "production":
            if len(self.JWT_SECRET_KEY) < 32 or self.JWT_SECRET_KEY == "development-only-change-this-secret":
                raise ValueError("JWT_SECRET_KEY must be a unique random value of at least 32 characters in production.")
            if not self.MFA_ENCRYPTION_KEY:
                raise ValueError("MFA_ENCRYPTION_KEY is required when APP_ENV=production.")
        return self


settings = Settings()
