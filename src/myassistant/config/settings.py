"""Validated application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings shared by the API, CLI, and future desktop runtime."""

    model_config = SettingsConfigDict(
        env_prefix="MYASSISTANT_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    ollama_host: str = "http://127.0.0.1:11434"
    default_model: str = Field(default="llama3.2", min_length=1)
    max_context_messages: int = Field(default=40, ge=2, le=200)
    max_context_tokens: int = Field(default=8_192, ge=512, le=262_144)
    reserved_output_tokens: int = Field(default=1_024, ge=128, le=65_536)
    request_timeout_seconds: float = Field(default=180.0, gt=0, le=3600)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_base_delay_seconds: float = Field(default=0.25, gt=0, le=5)
    max_request_body_bytes: int = Field(default=262_144, ge=1_024, le=10_485_760)
    max_concurrent_generations: int = Field(default=2, ge=1, le=8)
    api_token: SecretStr | None = None
    allow_tauri_origin: bool = False
    persistence_mode: Literal["ephemeral", "local"] | None = None
    persistence_settings_path: Path = Path("~/.myassistant/settings.json")
    database_path: Path = Path("~/.myassistant/history.sqlite3")
    memory_database_path: Path = Path("~/.myassistant/memory.sqlite3")

    @field_validator("ollama_host")
    @classmethod
    def validate_ollama_host(cls, value: str) -> str:
        """Catch common configuration mistakes before the provider is started."""
        normalized = value.strip().rstrip("/")
        if not normalized.startswith(("http://", "https://")):
            raise ValueError("ollama_host must start with http:// or https://")
        return normalized

    @field_validator("database_path", "memory_database_path", "persistence_settings_path")
    @classmethod
    def expand_user_paths(cls, value: Path) -> Path:
        """Expand home-directory shorthands without creating local files."""
        return value.expanduser()

    @field_validator("api_token")
    @classmethod
    def validate_api_token(cls, value: SecretStr | None) -> SecretStr | None:
        """Require a strong, header-safe token when one is configured."""
        if value is None:
            return value
        token = value.get_secret_value()
        if len(token.encode("utf-8")) < 32:
            raise ValueError("api_token must contain at least 32 bytes.")
        if not token.isascii() or any(character.isspace() for character in token):
            raise ValueError("api_token must contain only non-whitespace ASCII characters.")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return one validated settings object for the current process."""
    return Settings()
