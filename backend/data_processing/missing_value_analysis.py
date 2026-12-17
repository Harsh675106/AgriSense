"""Missing-value analysis: share of empty cells per column and overall (empty = not available, never zero)."""
from __future__ import annotations

from typing import Dict, List


def missing_by_column(rows: List[Dict[str, str]], columns: List[str]) -> Dict[str, float]:
    n = len(rows) or 1
    return {c: round(sum(1 for r in rows if (r.get(c) or "").strip() == "") / n * 100, 2) for c in columns}


def overall_missing_pct(rows: List[Dict[str, str]], columns: List[str]) -> float:
    cells = len(rows) * len(columns)
    if not cells:
        return 0.0
    empty = sum(1 for r in rows for c in columns if (r.get(c) or "").strip() == "")
    return round(empty / cells * 100, 2)


def fully_empty_columns(rows: List[Dict[str, str]], columns: List[str]) -> List[str]:
    return [c for c in columns if rows and all((r.get(c) or "").strip() == "" for r in rows)]
