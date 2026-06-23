"""
Centralized application configuration.

Everything is loaded from environment variables (see .env.example). Using
pydantic-settings means a missing/garbage value fails fast at startup with a
clear error instead of surfacing as a confusing bug three layers deep in a
Celery task at 2am.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- App ---
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "change-me-in-production"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:3000"

    # --- Database ---
    DATABASE_URL: str = "sqlite:///./storage/app.db"

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # --- Storage ---
    STORAGE_BACKEND: str = "local"
    STORAGE_ROOT: str = "./storage"
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""

    # --- AI providers ---
    LLM_PROVIDER: str = "anthropic"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-6"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"

    # --- Transcription ---
    TRANSCRIPTION_BACKEND: str = "faster_whisper"
    WHISPER_MODEL_SIZE: str = "small"

    # --- Clip tuning ---
    MIN_CLIP_SECONDS: int = 30
    MAX_CLIP_SECONDS: int = 60
    OUTPUT_WIDTH: int = 1080
    OUTPUT_HEIGHT: int = 1920

    @field_validator("STORAGE_ROOT")
    @classmethod
    def _ensure_storage_dirs(cls, v: str) -> str:
        root = Path(v)
        for sub in ("uploads", "processed", "subtitles"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        return v

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def uploads_dir(self) -> Path:
        return Path(self.STORAGE_ROOT) / "uploads"

    @property
    def processed_dir(self) -> Path:
        return Path(self.STORAGE_ROOT) / "processed"

    @property
    def subtitles_dir(self) -> Path:
        return Path(self.STORAGE_ROOT) / "subtitles"


@lru_cache
def get_settings() -> Settings:
    """Settings are cached so we parse the environment exactly once per process."""
    return Settings()


settings = get_settings()
