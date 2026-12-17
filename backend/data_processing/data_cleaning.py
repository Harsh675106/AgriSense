"""Small, explicit cleaning helpers shared by the dataset builders.

Missing values stay missing: they are written as empty cells, never as 0 or a default.
"""
from __future__ import annotations

import csv
import math
import pathlib
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Sequence

MISSING_SENTINELS = {"", "na", "n/a", "nan", "none", "null", "-", "--", "-999", "-999.0", "-99", "-9999"}
TODAY = date.today().isoformat()


def clean_number(value: Any, digits: Optional[int] = None, sentinels: Iterable[float] = (-999.0, -99.0, -9999.0)) -> Optional[float]:
    """Number or None. Known 'missing' sentinels (e.g. NASA POWER's -999) become None; real zeros stay 0."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.replace(",", "").strip()
        if text.lower() in MISSING_SENTINELS:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num) or num in set(sentinels):
        return None
    return round(num, digits) if digits is not None else num


def clean_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = " ".join(str(value).replace(" ", " ").split())
    return None if text.lower() in MISSING_SENTINELS else text


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        text = f"{value:.6f}".rstrip("0").rstrip(".")
        return "0" if text in ("-0", "") else text
    return str(value)


def write_csv(path: pathlib.Path, columns: Sequence[str], rows: List[Dict[str, Any]]) -> int:
    """Write rows with exactly `columns` (unknown keys are an error, so a typo cannot drop data)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    allowed = set(columns)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for row in rows:
            extra = set(row) - allowed
            if extra:
                raise KeyError(f"{path.name}: unexpected columns {sorted(extra)}")
            writer.writerow([_cell(row.get(c)) for c in columns])
    return len(rows)


def read_csv(path: pathlib.Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))
