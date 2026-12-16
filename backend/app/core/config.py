import logging
import os
import secrets
from typing import Annotated, Any, List
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Many services read GEE/Bhoonidhi settings with os.getenv(). Load backend/.env into the
# process environment by absolute path: python-dotenv's automatic search falls back to the
# current folder inside uvicorn's --reload worker on Windows, so starting the server from
# the project root silently left GEE_PROJECT_ID and the Bhoonidhi login unset.
load_dotenv(BASE_DIR / ".env")

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
# Straight and typographic quotes that a pasted value may carry around each address
_QUOTES = "\"'\u201c\u201d\u2018\u2019` "


def parse_cors_origins(value: Any) -> List[str]:
    """Allowed browser origins from CORS_ORIGINS, in any of the forms people type:
    ["https://a.vercel.app", "http://localhost:5173"]  (JSON list, as in .env.example)
    https://a.vercel.app,http://localhost:5173         (comma-separated)
    https://a.vercel.app                               (one address)
    A trailing slash is removed, because a browser's Origin header never has one and the
    origin would silently not match. An empty value keeps the local development origins.
    """
    if value is None:
        return list(DEFAULT_CORS_ORIGINS)
    items = value if isinstance(value, (list, tuple)) else str(value).strip().strip("[]").split(",")
    origins = []
    for item in items:
        origin = str(item).strip().strip(_QUOTES).rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    return origins or list(DEFAULT_CORS_ORIGINS)


class Settings(BaseSettings):
    PROJECT_NAME: str = "AgriSense AI Irrigation Advisor"
    API_V1_STR: str = "/api"

    # Set it in backend/.env. No real secret lives in source code (see the fallback below).
    JWT_SECRET: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    DATABASE_URL: str = f"sqlite:///{BASE_DIR}/agrisense.db"

    # NoDecode: read the raw text and parse it below, so a hosting dashboard value such as
    # https://agrisense.vercel.app (no JSON brackets) no longer stops the server at startup.
    CORS_ORIGINS: Annotated[List[str], NoDecode] = list(DEFAULT_CORS_ORIGINS)

    GEE_PROJECT_ID: str | None = None
    BHOONIDHI_USER_ID: str | None = None
    BHOONIDHI_PASSWORD: str | None = None
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_CONFIDENCE_THRESHOLD: float = 0.5

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> List[str]:
        return parse_cors_origins(value)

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

