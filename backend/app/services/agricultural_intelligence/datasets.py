"""Read-only access to the Punjab CSVs in backend/data (see backend/data/README.md).

Files are read once and kept in memory until they change on disk. If the folder or a file is missing
(for example on a server deployed without the datasets) DatasetUnavailable is raised and the API answers
503 with that message; nothing is replaced by defaults.
"""
from __future__ import annotations

import csv
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from data_processing import datasets_dir

CSV_FILES = (
    "punjab_crop_growth_calendar.csv",
    "punjab_district_crop_statistics.csv",
    "crop_satellite_thresholds.csv",
    "crop_water_requirements.csv",
    "soil_properties.csv",
    "weather_observations.csv",
    "crop_ground_truth.csv",
    "crop_prediction_history.csv",
)

_lock = threading.Lock()
_cache: Dict[str, Tuple[float, Any]] = {}


class DatasetUnavailable(RuntimeError):
    """A Punjab dataset file is missing or unreadable."""


def _path(name: str) -> Path:
    return datasets_dir() / name


def _load(name: str, reader) -> Any:
    path = _path(name)
    try:
        mtime = path.stat().st_mtime
    except OSError as exc:
        raise DatasetUnavailable(f"The Punjab dataset file {name} is not available on this server.") from exc
    with _lock:
        hit = _cache.get(name)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        data = reader(path)
    except (OSError, ValueError) as exc:
        raise DatasetUnavailable(f"The Punjab dataset file {name} could not be read: {exc}") from exc
    with _lock:
        _cache[name] = (mtime, data)
    return data


def rows(name: str) -> List[Dict[str, str]]:
    """All records of a CSV as dicts of strings ('' = not available)."""
    def read(path: Path) -> List[Dict[str, str]]:
        with path.open(encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))
    return _load(name, read)


def json_file(name: str) -> Any:
    def read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))
    return _load(name, read)


def num(value: Optional[str]) -> Optional[float]:
    """CSV text -> float; '' (not available) stays None, a real 0 stays 0."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def status() -> Dict[str, Any]:
    """Which files are present on this server (no contents)."""
    out = {}
    for name in CSV_FILES:
        path = _path(name)
        out[name] = {"available": path.exists(), "bytes": path.stat().st_size if path.exists() else None}
    return {"folder": "backend/data", "files": out}
