"""CORS_ORIGINS must load from any form a hosting dashboard value takes, never stop the server.

On Render the first deploy failed with "error parsing value for field CORS_ORIGINS": pydantic-settings
expected a JSON list, and the dashboard value was not one.
"""
import pytest

from app.core.config import DEFAULT_CORS_ORIGINS, Settings

VERCEL = "https://agrisense-xyz.vercel.app"


@pytest.mark.parametrize(
    "raw, expected",
    [
        (f'["{VERCEL}"]', [VERCEL]),  # JSON list, as documented
        (VERCEL, [VERCEL]),  # one plain address
        (f"{VERCEL}/", [VERCEL]),  # trailing slash would never match the browser's Origin
        (f"{VERCEL}, http://localhost:5173", [VERCEL, "http://localhost:5173"]),  # comma-separated
        (f'["{VERCEL}", "http://localhost:5173"]', [VERCEL, "http://localhost:5173"]),
        (f"['{VERCEL}']", [VERCEL]),  # single quotes (not valid JSON)
        (f"[“{VERCEL}”]", [VERCEL]),  # typographic quotes from a pasted document
        (f'"{VERCEL}"', [VERCEL]),  # quoted single address
        (f"{VERCEL},{VERCEL}", [VERCEL]),  # duplicates dropped
        ("", list(DEFAULT_CORS_ORIGINS)),  # empty: local development origins
        ("[]", list(DEFAULT_CORS_ORIGINS)),
    ],
)
def test_cors_origins_from_environment(monkeypatch, raw, expected):
    monkeypatch.setenv("CORS_ORIGINS", raw)
    assert Settings().CORS_ORIGINS == expected


def test_cors_origins_default_without_environment(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    settings = Settings(_env_file=None)
    assert settings.CORS_ORIGINS == list(DEFAULT_CORS_ORIGINS)
