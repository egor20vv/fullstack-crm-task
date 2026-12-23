"""Process settings. Module settings live next to each module."""

from pydantic_settings import SettingsConfigDict

from kernel.core.settings import BaseProcessSettings


class AppSettings(BaseProcessSettings):
    """Settings loaded from environment variables with prefix ``APP_``."""

    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://127.0.0.1:5432/crm"
