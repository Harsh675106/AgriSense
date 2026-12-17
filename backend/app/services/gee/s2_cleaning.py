"""Pure-Python cleaning of per-scene Sentinel-2 field statistics (no Earth Engine needed).

1. Same-day merge: a field on the edge of two Sentinel-2 tiles appears in both tiles on the
   same overpass. Both rows are one acquisition, so they are merged (pixel-weighted) into one
   observation instead of being counted twice.
2. Outlier flags: thin cloud or haze that the cloud masks miss lowers NDVI for a single date.
   An isolated drop (both neighbours, each within 15 days, agree with each other and are much
   higher) is flagged. Flagged dates stay in the response, greyed out, but are not used.
   A drop on the most recent date cannot be confirmed yet (it may be a harvest), so it is
   marked "unconfirmed" instead.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Dict, List

INDEX_KEYS = ("NDVI", "EVI", "NDMI", "NDWI", "NDRE", "GNDVI", "SAVI", "BSI")

OUTLIER_DROP = 0.15          # NDVI drop below both neighbours
NEIGHBOUR_AGREEMENT = 0.10   # neighbours must agree within this
MAX_NEIGHBOUR_GAP_DAYS = 15


def _days(a: str, b: str) -> int:
    return abs((date.fromisoformat(b) - date.fromisoformat(a)).days)


def merge_same_day(scenes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge accepted scenes that share an acquisition date, weighting by clear pixels."""
    by_date: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for scene in scenes:
        by_date[scene["date"]].append(scene)

    merged: List[Dict[str, Any]] = []
    for day in sorted(by_date):
        group = by_date[day]
        weights = [max(1.0, float(s.get("valid_pixels") or 0)) for s in group]
        obs: Dict[str, Any] = {
            "date": day,
            "tiles": len(group),
            "valid_pct": round(max(float(s.get("valid_pct") or 0.0) for s in group), 1),
            "valid_pixels": int(max(float(s.get("valid_pixels") or 0) for s in group)),
            "outlier": False,
            "outlier_reason": None,
        }
        for key in INDEX_KEYS:
            pairs = [(float(s[key]), w) for s, w in zip(group, weights) if s.get(key) is not None]
            if pairs:
                total = sum(w for _, w in pairs)
                obs[key] = round(sum(v * w for v, w in pairs) / total, 4)
            else:
                obs[key] = None
        merged.append(obs)
    return merged


def flag_outliers(observations: List[Dict[str, Any]], key: str = "NDVI") -> List[Dict[str, Any]]:
    """Flag isolated NDVI drops in a date-sorted, same-day-merged series (in place; also returned)."""
    n = len(observations)
    for i in range(1, n - 1):
        prev_obs, cur, next_obs = observations[i - 1], observations[i], observations[i + 1]
        a, b, c = prev_obs.get(key), cur.get(key), next_obs.get(key)
        if a is None or b is None or c is None:
            continue
        if _days(prev_obs["date"], cur["date"]) > MAX_NEIGHBOUR_GAP_DAYS:
            continue
        if _days(cur["date"], next_obs["date"]) > MAX_NEIGHBOUR_GAP_DAYS:
            continue
        if abs(a - c) <= NEIGHBOUR_AGREEMENT and b <= min(a, c) - OUTLIER_DROP:
            cur["outlier"] = True
            cur["outlier_reason"] = (
                f"Isolated {key} drop ({b:.2f} between {a:.2f} and {c:.2f}); likely thin cloud or haze"
            )

    if n >= 3:
        last, prev1, prev2 = observations[-1], observations[-2], observations[-3]
        a, b, c = prev2.get(key), prev1.get(key), last.get(key)
        if (
            None not in (a, b, c)
            and not prev1.get("outlier")
            and abs(a - b) <= NEIGHBOUR_AGREEMENT
            and c <= min(a, b) - OUTLIER_DROP
            and _days(prev1["date"], last["date"]) <= MAX_NEIGHBOUR_GAP_DAYS
        ):
            last["unconfirmed_drop"] = True
    return observations


def usable(observations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Observations used for analysis: not flagged as outliers and with an NDVI value."""
    return [o for o in observations if not o.get("outlier") and o.get("NDVI") is not None]
