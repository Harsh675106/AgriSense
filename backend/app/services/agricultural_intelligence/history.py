"""Compare this field's current crop cycle with the same season in earlier years.

For each of the last N years, Sentinel-2 images of the same field are fetched for the same part of the year
(from 60 days before the current green-up to 220 days after it), cleaned with the app's usual masks, and run
through the same crop-cycle detection. Cycles are aligned by days since green-up (the satellite estimate of
sowing, about +/-10 days) so growth can be compared at the same crop age; when the crop and its PAU schedule are
known the stage boundaries are given too.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.crop.crop_cycle import detect_cycles
from app.services.crop.crop_type import classify_cycle
from app.services.gee.s2_cleaning import usable
from app.services.gee.sentinel2_service import get_s2_time_series_with_metadata

logger = logging.getLogger("agrisense.history")

YEARS_BACK = 3
BEFORE_DAYS = 60
AFTER_DAYS = 220
MATCH_DAYS = 60          # a past cycle counts as "the same season" if its green-up is within 60 days of the anchor
_CACHE: Dict[tuple, tuple] = {}
CACHE_SECONDS = 6 * 3600


def _d(v: Optional[str]) -> Optional[date]:
    return date.fromisoformat(v[:10]) if v else None


def _shift(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year - years)
    except ValueError:   # 29 Feb
        return d.replace(year=d.year - years, day=28)


def _curve(smoothed: Dict[str, float], start: date, end: Optional[date]) -> List[Dict[str, Any]]:
    out = []
    for k in sorted(smoothed):
        day = _d(k)
        if day < start or (end and day > end + timedelta(days=15)):
            continue
        out.append({"days_since_greenup": (day - start).days, "ndvi": round(smoothed[k], 3), "date": k})
    return out


def _at(curve: List[Dict[str, Any]], das: int) -> Optional[float]:
    """Linear interpolation of a curve at a crop age; None outside the observed range."""
    for a, b in zip(curve, curve[1:]):
        if a["days_since_greenup"] <= das <= b["days_since_greenup"]:
            span = b["days_since_greenup"] - a["days_since_greenup"]
            if span == 0:
                return a["ndvi"]
            return round(a["ndvi"] + (b["ndvi"] - a["ndvi"]) * (das - a["days_since_greenup"]) / span, 3)
    return None


def _summary(cycle: Dict[str, Any], smoothed: Dict[str, float], anchor_shift: date, crop: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    start = _d(cycle.get("greenup_start_date") or cycle.get("first_green_date"))
    end = _d(cycle.get("harvest_date"))
    return {
        "greenup_date": _fmt(start), "emergence_date": cycle.get("emergence_date"), "peak_date": cycle.get("peak_date"),
        "peak_ndvi": cycle.get("peak_ndvi"), "harvest_date": cycle.get("harvest_date"), "ongoing": bool(cycle.get("ongoing")),
        "greenup_to_harvest_days": (end - start).days if (start and end) else None,
        "peak_days_since_greenup": (_d(cycle["peak_date"]) - start).days if (start and cycle.get("peak_date")) else None,
        "greenup_offset_days": (start - anchor_shift).days if start else None,
        "season": cycle.get("season"),
        "crop": {"label": crop.get("label"), "probability": crop.get("probability"), "basis": crop.get("basis")} if crop and crop.get("label") else None,
        "curve": _curve(smoothed, start, end) if start else [],
    }


def _fmt(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _past_year(geom: Dict[str, Any], anchor: date, k: int, today: date, district: str) -> Dict[str, Any]:
    a = _shift(anchor, k)
    start, end = a - timedelta(days=BEFORE_DAYS), min(a + timedelta(days=AFTER_DAYS), today)
    data = get_s2_time_series_with_metadata(geom, start.isoformat(), (end + timedelta(days=1)).isoformat())
    clean = usable(data.get("observations") or [])
    base = {"years_back": k, "window": {"start": start.isoformat(), "end": end.isoformat()}, "clear_images": len(clean)}
    if len(clean) < 3:
        return {**base, "status": "insufficient_images", "cycle": None}
    cycles = detect_cycles(clean)
    best, best_gap = None, None
    for c in cycles.get("cycles", []):
        g = _d(c.get("greenup_start_date") or c.get("first_green_date"))
        if g is None:
            continue
        gap = abs((g - a).days)
        if gap <= MATCH_DAYS and (best_gap is None or gap < best_gap):
            best, best_gap = c, gap
    if best is None:
        return {**base, "status": "no_matching_cycle", "cycle": None,
                "text": f"No crop cycle starting within {MATCH_DAYS} days of the same date in {a.year}."}
    crop = classify_cycle(best, clean, district) if best.get("season") else None
    return {**base, "status": "ok", "cycle": _summary(best, cycles.get("smoothed", {}), a, crop)}


async def historical_comparison(field_id: str, state: Dict[str, Any], years_back: int = YEARS_BACK) -> Dict[str, Any]:
    today: date = state["today"]
    cycles = state["cycles"]
    ref = cycles.get("current") or cycles.get("previous")
    if not ref:
        return {"status": "no_cycle", "text": "No crop on the field this season to compare with past seasons.", "years": []}
    anchor = _d(ref.get("greenup_start_date") or ref.get("first_green_date"))
    key = (field_id, today.isoformat(), anchor.isoformat(), years_back)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    geom = state["analysis_geometry"]["geometry"]
    district = state["district"]
    past = await asyncio.gather(*[asyncio.to_thread(_past_year, geom, anchor, k, today, district) for k in range(1, years_back + 1)],
                                return_exceptions=True)
    years = []
    for k, res in zip(range(1, years_back + 1), past):
        if isinstance(res, Exception):
            logger.warning("History year -%s failed: %s", k, res)
            years.append({"years_back": k, "status": "unavailable", "cycle": None, "text": "Images could not be loaded."})
        else:
            years.append(res)

    crop_now = state.get("detected") if ref is cycles.get("current") else state.get("previous_crop")
    current = _summary(ref, cycles.get("smoothed", {}), anchor, crop_now)
    age = current["curve"][-1]["days_since_greenup"] if current["curve"] else None
    now_ndvi = current["curve"][-1]["ndvi"] if current["curve"] else None
    comparisons = []
    for y in years:
        c = y.get("cycle")
        if not c:
            continue
        past_at = _at(c["curve"], age) if age is not None else None
        comparisons.append({
            "years_back": y["years_back"], "year_greenup": c["greenup_date"],
            "greenup_shift_days": -c["greenup_offset_days"] if c["greenup_offset_days"] is not None else None,
            "ndvi_now": now_ndvi, "ndvi_same_age_then": past_at,
            "ndvi_difference": round(now_ndvi - past_at, 3) if (now_ndvi is not None and past_at is not None) else None,
            "peak_ndvi_then": c["peak_ndvi"], "crop_then": c["crop"],
        })

    schedule = (state.get("stage") or {}).get("schedule")
    result = {
        "status": "ok", "anchor_greenup": anchor.isoformat(), "crop_age_days": age, "current": current, "years": years,
        "comparisons": comparisons,
        "stage_bands": [{"name": s["name"], "start_day": s["start_day"], "end_day": s["end_day"]} for s in schedule["stages"]] if schedule else None,
        "alignment": "Days since green-up (satellite estimate of sowing, about +/-10 days)",
        "label": "Historical (satellite)",
        "notes": ["Past crops are estimated from the images and district statistics; a different crop in a past year changes the comparison.",
                  "A shift in green-up of a week or two is normal year-to-year variation in sowing."],
    }
    _CACHE[key] = (time.time(), result)
    if len(_CACHE) > 32:
        for old in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:8]:
            _CACHE.pop(old, None)
    return result
