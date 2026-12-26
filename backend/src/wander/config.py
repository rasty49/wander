"""Settings from environment variables or a ``.env`` file in the start folder."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WANDER_", env_file=".env", extra="ignore")

    database_url: str = ""
    """PostgreSQL address. Without it everything works except saving adventures."""
