"""Base settings for the process and for a single module."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseProcessSettings(BaseSettings):
    """Settings of the HTTP process. Owned by the composition root."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "app"
    environment: Literal["dev", "test", "prod"] = "dev"
    debug: bool = True
    log_level: str = "INFO"
    log_json: bool = False
    host: str = "127.0.0.1"
    port: int = 8000


class BaseModuleSettings(BaseSettings):
    """Settings of one bounded-context module. No process bind fields."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
