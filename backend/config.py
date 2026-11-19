"""Validated application configuration loaded from environment variables."""

import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from dotenv import load_dotenv


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOTENV_PATH = PROJECT_ROOT / ".env"


def load_backend_environment(
    dotenv_path: Path = DOTENV_PATH,
    *,
    require_file: bool = False,
) -> bool:
    """Load project environment values before backend modules initialize."""
    if not dotenv_path.is_file():
        if require_file:
            raise RuntimeError(
                f"Missing required environment file: {dotenv_path}"
            )
        return False

    load_dotenv(dotenv_path=dotenv_path, override=False)
    return True


ENV_FILE_LOADED = load_backend_environment()


class EudapolisConfig(BaseModel):
    """Configure the playable grid, interface language, and backend services."""

    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)

    grid_width: int = Field(default=15, ge=15, le=30)
    grid_height: int = Field(default=12, ge=12, le=30)
    default_language: str = "vi"
    cache_static_assets: bool = False
    query_cache_ttl: int = Field(default=60, ge=1, le=86400)
    log_directory: Path = Field(default=Path("./logs"))
    log_to_stderr: bool = False
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normalize the configured log level."""
        return value.lower() if isinstance(value, str) else value

    @field_validator("default_language")
    @classmethod
    def validate_language_files(cls, value: str) -> str:
        """Require a valid language code with both locale and guide files."""
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", value):
            raise ValueError("Invalid default language code")
        if not (DATA_DIR / "locales" / f"{value}.json").is_file():
            raise ValueError(f"Locale file not found for default language: {value}")
        if not (DATA_DIR / "game_rules" / f"{value}.md").is_file():
            raise ValueError(f"Game rules file not found for default language: {value}")
        return value

    @classmethod
    def from_environment(cls) -> "EudapolisConfig":
        """Read and validate explicitly configured environment values."""
        values = {
            field: os.environ[name]
            for name, field in (
                ("GRID_WIDTH", "grid_width"),
                ("GRID_HEIGHT", "grid_height"),
                ("DEFAULT_LANGUAGE", "default_language"),
                ("CACHE_STATIC_ASSETS", "cache_static_assets"),
                ("QUERY_CACHE_TTL", "query_cache_ttl"),
                ("LOG_DIRECTORY", "log_directory"),
                ("LOG_TO_STDERR", "log_to_stderr"),
                ("LOG_LEVEL", "log_level"),
            )
            if name in os.environ
        }
        return cls.model_validate(values)


config = EudapolisConfig.from_environment()
