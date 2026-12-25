"""Application settings loaded from environment variables and an optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Each of these is printed in this repository, so anyone can sign a token with it.
PUBLISHED_SECRETS = {
    "change-me-in-production-please-use-a-long-random-string",
    "replace-me-with-a-long-random-string-at-least-32-chars",
    "dev-only-secret-key-change-me-before-deploying",
}


class Settings(BaseSettings):
    # hide_input_in_errors: a setting that fails its check must not end up in the logs.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    app_name: str = "FastAPI Starter"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Database: SQLite by default, PostgreSQL via DATABASE_URL.
    database_url: str = "sqlite:///./app.db"

    # Security
    secret_key: str = Field(default="change-me-in-production-please-use-a-long-random-string", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_minutes: int = 60 * 24 * 7

    # CORS
    cors_origins: list[str] = ["http://localhost:3000"]

    # Logging
    log_level: str = "INFO"
    log_json: bool = False

    # Optional bootstrap admin, created on startup if both are set.
    first_admin_email: str | None = None
    first_admin_password: str | None = None

    @field_validator("database_url")
    @classmethod
    def _normalise_postgres_scheme(cls, value: str) -> str:
        # Some hosts hand out postgres:// URLs, which SQLAlchemy 2 no longer accepts.
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg2://", 1)
        return value

    @model_validator(mode="after")
    def _refuse_a_published_secret(self) -> "Settings":
        if self.environment == "production" and self.secret_key in PUBLISHED_SECRETS:
            raise ValueError(
                "SECRET_KEY is still an example from the repository. Make your own with: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
