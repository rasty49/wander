"""Settings from environment variables or a ``.env`` file here or one folder up."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WANDER_", env_file=("../.env", ".env"), extra="ignore"
    )

    database_url: str = ""
    """PostgreSQL address. Without it everything works except saving adventures."""
