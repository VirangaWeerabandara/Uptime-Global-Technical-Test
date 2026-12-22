from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Task Management API"
    # No default: starting against the wrong database is worse than failing fast.
    database_url: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
