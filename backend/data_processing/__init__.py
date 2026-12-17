"""Punjab agricultural dataset tooling: paths, district mapping, cleaning, validation and quality reports.

Run the tools from `backend/` (e.g. `python -m data_processing.validate_csv`).
"""
from __future__ import annotations

import os
import pathlib

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent


def datasets_dir() -> pathlib.Path:
    """Folder holding the Punjab CSVs: $PUNJAB_DATASETS_DIR, else backend/data (the app's one data folder)."""
    override = os.getenv("PUNJAB_DATASETS_DIR")
    if override:
        path = pathlib.Path(override)
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()
    return BACKEND_DIR / "data"


def cache_dir() -> pathlib.Path:
    """Raw downloads (git-ignored); rebuilt by the fetch scripts."""
    return datasets_dir() / ".cache"
