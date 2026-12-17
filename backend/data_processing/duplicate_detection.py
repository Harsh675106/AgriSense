"""Duplicate detection: repeated primary keys, fully identical rows, and repeated natural keys."""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence


def duplicate_keys(rows: List[Dict[str, str]], key: str) -> List[str]:
    counts = Counter(r.get(key, "") for r in rows)
    return sorted(k for k, n in counts.items() if n > 1 or k == "")


def identical_rows(rows: List[Dict[str, str]], ignore: Sequence[str] = ()) -> int:
    """Rows identical in every column except `ignore` (e.g. the record id): the copies beyond the first."""
    seen: Counter = Counter()
    for r in rows:
        seen[tuple((k, v) for k, v in sorted(r.items()) if k not in ignore)] += 1
    return sum(n - 1 for n in seen.values() if n > 1)


def duplicate_natural_keys(rows: List[Dict[str, str]], columns: Sequence[str]) -> int:
    """Rows sharing the columns that should identify one fact (e.g. district + year + season + crop)."""
    if not columns:
        return 0
    seen = Counter(tuple(r.get(c, "") for c in columns) for r in rows)
    return sum(n - 1 for n in seen.values() if n > 1)
