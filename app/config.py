"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Server-side configuration settings."""

    gemini_api_key: str
    gemini_model: str
    database_path: str


def get_settings() -> Settings:
    """Read current environment configuration dynamically."""
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip() or "gemini-3.1-flash-lite",
        database_path=os.getenv("DATABASE_PATH", "./socratic_companion.db").strip() or "./socratic_companion.db",
    )
