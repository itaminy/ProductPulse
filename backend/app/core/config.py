from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: SecretStr | None = None
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    cors_allow_credentials: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    development: bool = False
    db_pool_size: int = Field(5, ge=1, le=40)
    db_max_overflow: int = Field(2, ge=0, le=40)
    db_pool_timeout: float = Field(5, gt=0, le=60)
    db_connect_timeout: int = Field(3, ge=1, le=60)
    db_statement_timeout_ms: int = Field(15_000, ge=100, le=120_000)

    @model_validator(mode="after")
    def check_configuration(self):
        if "*" in self.cors_origins and self.cors_allow_credentials:
            raise ValueError("Wildcard CORS cannot be combined with credentials.")
        if self.database_url:
            try:
                driver = make_url(self.database_url.get_secret_value()).drivername
            except ArgumentError:
                raise ValueError("DATABASE_URL must be a valid PostgreSQL URL.") from None
            if driver != "postgresql+psycopg":
                raise ValueError("DATABASE_URL must use postgresql+psycopg.")
        return self
