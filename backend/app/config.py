"""Environment-based application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration loaded from environment variables and the root .env file."""

    model_config = SettingsConfigDict(
        env_prefix="FCB_",
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_path: Path = Path("./data/fcb.sqlite3")
    regulations_path: Path = Path(__file__).resolve().parents[2] / "regulations"
    review_provider: Literal["openai"] = "openai"
    review_model: str = Field(default="gpt-4o-mini", min_length=1)
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    review_timeout_seconds: float = Field(default=60, gt=0, le=300)
    review_max_retries: int = Field(default=2, ge=0, le=3)
    review_temperature: float | None = Field(default=None, ge=0, le=2)
    low_confidence_threshold: float = Field(default=0.7, ge=0, le=1)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator("openai_api_key", "openai_base_url", "review_temperature", mode="before")
    @classmethod
    def empty_optional_setting(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    """Return settings for the running application."""
    return Settings()
