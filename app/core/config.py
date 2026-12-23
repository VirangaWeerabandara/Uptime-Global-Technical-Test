from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Task Management API"
    # No default: starting against the wrong database is worse than failing fast.
    # SecretStr keeps the password out of reprs, logs and tracebacks.
    database_url: SecretStr


@lru_cache
def get_settings() -> Settings:
    return Settings()
