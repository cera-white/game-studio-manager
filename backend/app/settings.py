from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # DATA_DIR, OPENAI_API_KEY, etc.
        case_sensitive=False,
    )

    data_dir: Path = Path(__file__).resolve().parent.parent.parent / "data"
    """Directory for session logs and metadata (created if missing)."""

    default_git_repo: Path | None = None
    """Optional default game repo path from env."""

    git_base_branch: str = "main"

    llm_provider: Literal["openai", "anthropic"] = "openai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"

    max_tool_rounds: int = 16


@lru_cache
def get_settings() -> Settings:
    return Settings()
