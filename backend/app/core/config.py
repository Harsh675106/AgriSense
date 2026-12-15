import logging
import os
import secrets
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Many services read GEE/Bhoonidhi settings with os.getenv(). Load backend/.env into the
# process environment by absolute path: python-dotenv's automatic search falls back to the
# current folder inside uvicorn's --reload worker on Windows, so starting the server from
# the project root silently left GEE_PROJECT_ID and the Bhoonidhi login unset.
load_dotenv(BASE_DIR / ".env")


class Settings(BaseSettings):
    PROJECT_NAME: str = "AgriSense AI Irrigation Advisor"
    API_V1_STR: str = "/api"

    # Set it in backend/.env. No real secret lives in source code (see the fallback below).
    JWT_SECRET: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    DATABASE_URL: str = f"sqlite:///{BASE_DIR}/agrisense.db"

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    GEE_PROJECT_ID: str | None = None
    GEE_CROP_TRAINING_ASSET: str | None = None
    CROP_TRAINING_CSV_PATH: str | None = None
    BHOONIDHI_USER_ID: str | None = None
    BHOONIDHI_PASSWORD: str | None = None
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_CONFIDENCE_THRESHOLD: float = 0.5

    model_config = SettingsConfigDict(
        env_file=[str(BASE_DIR / ".env"), ".env"],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()

if not settings.JWT_SECRET:
    # Fallback for a missing JWT_SECRET: a random key for this process only. The app still
    # works, but logins end whenever the server restarts, so set JWT_SECRET in backend/.env.
    settings.JWT_SECRET = secrets.token_urlsafe(48)
    logging.getLogger("agrisense.config").warning(
        "JWT_SECRET is not set in backend/.env; using a temporary random secret "
        "(users are logged out whenever the server restarts)."
    )

