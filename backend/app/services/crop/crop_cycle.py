"""Crop cycles from a cleaned Sentinel-2 NDVI series.

A field in Punjab usually carries two crops a year (for example paddy, then wheat). Looking at
the whole analysis window as one crop mixes them up, so the series is split into crop cycles:

1. Smoothing: 3-point running median (removes single noisy dates), then a Gaussian-weighted
   local linear fit (sigma 8 days), which works with irregular image dates.
2. A crop cycle is a run of dates with smoothed NDVI >= 0.30 whose peak reaches at least 0.40.
   Dates below 0.30 are bare soil, stubble, water or a just-sown field. The latest run may stay
   below 0.40 when it is still rising and has risen at least 0.12 above the bare soil before it
   (a young crop).
3. For each cycle: start of green-up (last low date before the rise, an estimate of the sowing
   or transplanting date, typically within about 10 days), emergence (where NDVI crosses 0.30),
   peak, and harvest (where NDVI falls back below 0.30).
4. The current cycle is the one still green on the latest image.
5. A new crop shows from space before it reaches NDVI 0.30: after a bare period, green cover that
   rises clearly above the bare-soil level (status "emerging") is the start of a new cycle. In a
   sample of 66 Punjab farm plots on 16 Dec 2026, 12 of 26 plots reported "harvested" were wheat
   coming up this way. Otherwise the field is harvested or fallow.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List, Optional

import numpy as np

CROP_NDVI = 0.30
MIN_PEAK_NDVI = 0.40
SMOOTH_SIGMA_DAYS = 8.0
GROWING_SLOPE = 0.004        # NDVI per day
NEAR_PEAK = 0.05
CONTINUOUS_CANOPY_DAYS = 200
# No Punjab field crop reaches peak canopy this soon after green-up (summer moong, the fastest, takes ~40 days);
# a pause in the rise before then is establishment, not the peak.
MIN_PEAK_AGE_DAYS = 35
# A latest run still below MIN_PEAK_NDVI is a young crop when it is at its highest and this far above the bare soil before it.
YOUNG_RUN_RISE = 0.12
# Emerging crop (below NDVI 0.30): smoothed NDVI this far above the bare-soil floor of the recent bare period, at least
# EMERGING_MIN_NDVI, and either the last two images this far above the floor or the last one EMERGING_STRONG_RISE above it.
EMERGING_LOOKBACK_DAYS = 75
EMERGING_RISE = 0.08
EMERGING_MIN_NDVI = 0.20
EMERGING_POINT_RISE = 0.06
EMERGING_STRONG_RISE = 0.12


def _d(value: str) -> date:
    return date.fromisoformat(value)


def median3(values: List[float]) -> List[float]:
    n = len(values)
    if n < 3:
        return list(values)
    return [values[0]] + [median(values[i - 1:i + 2]) for i in range(1, n - 1)] + [values[-1]]


def smooth_ndvi(dates: List[str], values: List[float]) -> List[float]:
    if len(values) < 3:
        return [round(v, 4) for v in values]
    med = median3(values)
    t = np.array([(_d(x) - _d(dates[0])).days for x in dates], dtype=float)
    y = np.array(med, dtype=float)
    out = []
    for ti in t:
        w = np.exp(-0.5 * ((t - ti) / SMOOTH_SIGMA_DAYS) ** 2)
        x = t - ti
        sw, swx, swxx = w.sum(), (w * x).sum(), (w * x * x).sum()
        swy, swxy = (w * y).sum(), (w * x * y).sum()
        det = sw * swxx - swx * swx
        out.append(float((swxx * swy - swx * swxy) / det) if det > 1e-9 else float(swy / sw))
    return [round(min(1.0, max(-1.0, v)), 4) for v in out]


def _interp_crossing(d0: str, v0: float, d1: str, v1: float, level: float) -> tuple[str, int]:
    """Date where the line between two observations crosses level, and +/- uncertainty in days."""
    gap = (_d(d1) - _d(d0)).days
    if v1 == v0:
        frac = 0.5
    else:
        frac = min(1.0, max(0.0, (level - v0) / (v1 - v0)))
    return (_d(d0) + timedelta(days=round(gap * frac))).isoformat(), max(1, gap // 2)


def _young_final_run(smoothed: List[float], filtered: List[float], run: tuple[int, int]) -> bool:
    """The latest run, still rising, clearly above the bare soil just before it: a young crop below NDVI 0.40."""
    start, end = run
    if end != len(smoothed) - 1 or start == 0:
        return False
    floor = min(filtered[max(0, start - 8):start])
    return smoothed[end] >= max(smoothed[start:end + 1]) - 0.02 and smoothed[end] - floor >= YOUNG_RUN_RISE


def _green_runs(smoothed: List[float], filtered: Optional[List[float]] = None) -> List[tuple[int, int]]:
    runs, start = [], None
    for i, v in enumerate(smoothed):
        if v >= CROP_NDVI and start is None:
            start = i
        elif v < CROP_NDVI and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(smoothed) - 1))
    # merge runs split by a single shallow low date (noise around the threshold)
    merged: List[tuple[int, int]] = []
    for run in runs:
        if merged and run[0] - merged[-1][1] == 2 and smoothed[run[0] - 1] > 0.22:
            merged[-1] = (merged[-1][0], run[1])
        else:
            merged.append(run)
    return [
        r for r in merged
        if max(smoothed[r[0]:r[1] + 1]) >= MIN_PEAK_NDVI or (filtered is not None and _young_final_run(smoothed, filtered, r))
    ]


def _recent_slope(dates: List[str], smoothed: List[float], first_index: int) -> float:
    """NDVI change per day over the last 20 days (smoothed), from first_index on."""
    n = len(dates)
    recent = [(i, smoothed[i]) for i in range(first_index, n) if (_d(dates[-1]) - _d(dates[i])).days <= 20]
    if len(recent) < 2:
        return 0.0
    x = np.array([(_d(dates[i]) - _d(dates[-1])).days for i, _ in recent], dtype=float)
    return float(np.polyfit(x, np.array([v for _, v in recent]), 1)[0])


def _emerging_cycle(dates: List[str], ndvi: List[float], smoothed: List[float], filtered: List[float], first_index: int) -> Optional[Dict[str, Any]]:
    """A new crop coming up after a bare period, before its green cover reaches NDVI 0.30."""
    n = len(dates)
    cutoff = _d(dates[-1]) - timedelta(days=EMERGING_LOOKBACK_DAYS)
    lo = max(first_index, next(i for i in range(n) if _d(dates[i]) >= cutoff))
    if n - lo < 3:
        return None
    floor_idx = min(range(lo, n - 1), key=lambda i: filtered[i])
    floor = filtered[floor_idx]
    s_last, r_last = smoothed[-1], ndvi[-1]
    if s_last < max(EMERGING_MIN_NDVI, floor + EMERGING_RISE) or r_last < floor + EMERGING_POINT_RISE:
        return None
    greenup_idx = max(i for i in range(floor_idx, n - 1) if filtered[i] <= floor + 0.05)
    slope = _recent_slope(dates, smoothed, greenup_idx)
    two_up = n - floor_idx >= 3 and ndvi[-2] >= floor + EMERGING_POINT_RISE and slope > 0.001
    if not (two_up or r_last >= floor + EMERGING_STRONG_RISE):
        return None
    greenup = dates[greenup_idx]
    season, basis = season_for(greenup, None)
    return {
        "start_index": greenup_idx,
        "end_index": n - 1,
        "first_green_date": dates[min(n - 1, greenup_idx + 1)],
        "last_green_date": dates[-1],
        "emergence_date": None,
        "greenup_start_date": greenup,
        "bare_before": {"from": dates[lo], "to": greenup, "min_ndvi": round(floor, 3)},
        "peak_date": dates[-1],
        "peak_ndvi": round(s_last, 3),
        "max_observed_ndvi": round(max(ndvi[greenup_idx:]), 3),
        "harvest_date": None,
        "ongoing": True,
        "emerging": True,
        "season": season,
        "season_basis": basis.replace("crop emerged on", "new crop began greening around"),
        "age_days": (_d(dates[-1]) - _d(greenup)).days,
        "recent_slope_per_day": round(slope, 4),
    }


def season_for(emergence: Optional[str], peak: Optional[str]) -> tuple[Optional[str], str]:
    """Punjab cropping season of a cycle from its emergence month (or its peak month if emergence is unknown)."""
    if emergence:
        month = _d(emergence).month
        if 5 <= month <= 9:
            return "Kharif", f"crop emerged on {emergence} (May-September emergence = Kharif)"
        if month >= 10 or month <= 2:
            return "Rabi", f"crop emerged on {emergence} (October-February emergence = Rabi)"
        return "Zaid", f"crop emerged on {emergence} (March-April emergence = summer/Zaid)"
    if peak:
        month = _d(peak).month
        if 7 <= month <= 10:
            return "Kharif", f"green-cover peak on {peak} (July-October peak = Kharif)"
        if month == 12 or 1 <= month <= 3:
            return "Rabi", f"green-cover peak on {peak} (December-March peak = Rabi)"
    return None, "season could not be determined from the images"


def detect_cycles(observations: List[Dict[str, Any]]) -> Dict[str, Any]:
    """observations: cleaned (non-outlier) Sentinel-2 observations sorted by date."""
    obs = [o for o in observations if o.get("NDVI") is not None]
    if len(obs) < 3:
        return {"status": "insufficient_data", "status_text": "Fewer than 3 clear images; crop cycles cannot be determined.",
                "cycles": [], "current": None, "previous": None, "smoothed": {}}

    dates = [o["date"] for o in obs]
    ndvi = [float(o["NDVI"]) for o in obs]
    smoothed = smooth_ndvi(dates, ndvi)
    filtered = median3(ndvi)
    smoothed_by_date = dict(zip(dates, smoothed))
    n = len(obs)

    cycles: List[Dict[str, Any]] = []
    for start, end in _green_runs(smoothed, filtered):
        cycle: Dict[str, Any] = {
            "start_index": start,
            "end_index": end,
            "first_green_date": dates[start],
            "last_green_date": dates[end],
        }
        if start > 0:
            emergence, unc = _interp_crossing(dates[start - 1], smoothed[start - 1], dates[start], smoothed[start], CROP_NDVI)
            cycle["emergence_date"], cycle["emergence_uncertainty_days"] = emergence, unc
            # start of green-up: last low date close to the minimum of the low period before the cycle
            low_start = start - 1
            while low_start > 0 and smoothed[low_start - 1] < CROP_NDVI:
                low_start -= 1
            # median-filtered values keep the true minimum, which smoothing lifts
            floor = min(filtered[low_start:start])
            greenup_idx = max(i for i in range(low_start, start) if filtered[i] <= floor + 0.05)
            cycle["greenup_start_date"] = dates[greenup_idx]
            cycle["bare_before"] = {"from": dates[low_start], "to": dates[start - 1], "min_ndvi": round(floor, 3)}
        else:
            cycle["emergence_date"] = None
            cycle["greenup_start_date"] = None
            cycle["began_before_window"] = True

        segment = smoothed[start:end + 1]
        peak_rel = int(np.argmax(segment))
        cycle["peak_date"] = dates[start + peak_rel]
        cycle["peak_ndvi"] = round(segment[peak_rel], 3)
        cycle["max_observed_ndvi"] = round(max(ndvi[start:end + 1]), 3)

        if end < n - 1:
            harvest, unc = _interp_crossing(dates[end], smoothed[end], dates[end + 1], smoothed[end + 1], CROP_NDVI)
            cycle["harvest_date"], cycle["harvest_uncertainty_days"] = harvest, unc
            cycle["ongoing"] = False
        else:
            cycle["harvest_date"] = None
            cycle["ongoing"] = True

        if cycle.get("emergence_date") and cycle.get("harvest_date"):
            cycle["length_days"] = (_d(cycle["harvest_date"]) - _d(cycle["emergence_date"])).days
        season, basis = season_for(cycle.get("emergence_date"), cycle["peak_date"] if not cycle["ongoing"] or peak_rel < len(segment) - 1 else None)
        cycle["season"], cycle["season_basis"] = season, basis
        cycles.append(cycle)

    latest = obs[-1]
    result: Dict[str, Any] = {
        "cycles": cycles,
        "smoothed": smoothed_by_date,
        "latest_date": latest["date"],
        "latest_ndvi": round(ndvi[-1], 3),
        "latest_smoothed_ndvi": smoothed[-1],
        "current": None,
        "previous": None,
    }

    window_days = (_d(dates[-1]) - _d(dates[0])).days

    # A new crop coming up after harvest or fallow, still below NDVI 0.30
    if not cycles or not cycles[-1]["ongoing"]:
        emerging = _emerging_cycle(dates, ndvi, smoothed, filtered, cycles[-1]["end_index"] + 1 if cycles else 0)
        if emerging:
            previous = cycles[-1] if cycles else None
            cycles.append(emerging)
            floor = emerging["bare_before"]["min_ndvi"]
            result.update(
                current=emerging,
                previous=previous,
                status="emerging",
                status_text=(
                    f"A new crop is coming up: green cover has risen from bare soil (NDVI {floor:.2f}) to {ndvi[-1]:.2f} "
                    f"since about {_d(emerging['greenup_start_date']).strftime('%d %b')}. It is still too young to tell crops apart from space."
                ),
            )
            if previous and previous.get("harvest_date"):
                result["days_since_harvest"] = (_d(dates[-1]) - _d(previous["harvest_date"])).days
            return result

    if not cycles:
        ndwi = [o.get("NDWI") for o in obs if o.get("NDWI") is not None]
        if ndwi and median(ndwi) > 0 and max(ndvi) < 0.25:
            result.update(status="water", status_text="Open water through the analysis period; not a crop field.")
        else:
            result.update(status="no_crop", status_text=f"No crop canopy in the last {window_days} days (green cover never reached NDVI {MIN_PEAK_NDVI}).")
        return result

    last = cycles[-1]
    if last["ongoing"]:
        result["current"] = last
        result["previous"] = cycles[-2] if len(cycles) > 1 else None
        if last.get("began_before_window") and min(smoothed) >= 0.35 and window_days >= CONTINUOUS_CANOPY_DAYS:
            result.update(status="continuous_canopy",
                          status_text=f"Green throughout the last {window_days} days: sugarcane, an orchard, trees or another long-duration crop.")
            return result

        recent = [(i, smoothed[i]) for i in range(last["start_index"], n) if (_d(dates[-1]) - _d(dates[i])).days <= 20]
        if len(recent) >= 2:
            x = np.array([(_d(dates[i]) - _d(dates[-1])).days for i, _ in recent], dtype=float)
            slope = float(np.polyfit(x, np.array([v for _, v in recent]), 1)[0])
        else:
            slope = 0.0
        peak_so_far = max(smoothed[last["start_index"]:])
        latest_s = smoothed[-1]
        last["recent_slope_per_day"] = round(slope, 4)
        reference = last.get("greenup_start_date") or last.get("emergence_date")
        if reference:
            last["age_days"] = (_d(dates[-1]) - _d(reference)).days
        young = last.get("age_days") is not None and last["age_days"] < MIN_PEAK_AGE_DAYS
        if latest.get("unconfirmed_drop"):
            status, text = "possibly_harvested", (
                f"The latest image ({latest['date']}) shows a sudden drop in green cover (NDVI {ndvi[-1]:.2f}). "
                "This may be harvest or haze; the next clear image will confirm it.")
        elif latest_s >= peak_so_far - NEAR_PEAK and slope > GROWING_SLOPE:
            status, text = "growing", "Crop canopy is growing."
        elif latest_s >= peak_so_far - NEAR_PEAK and young:
            status, text = "growing", "Young crop: green cover has levelled off for now, which is common while the crop establishes."
        elif latest_s >= peak_so_far - NEAR_PEAK:
            status, text = "peak", "Crop canopy is at or near its peak."
        elif slope < -GROWING_SLOPE:
            status, text = "declining", "Green cover is falling from its peak (ripening, or crop stress)."
        else:
            status, text = "past_peak", "Green cover is below its peak and steady."
        result.update(status=status, status_text=text)
    else:
        result["previous"] = last
        days_since = (_d(dates[-1]) - _d(last["harvest_date"])).days
        result.update(status="harvested",
                      status_text=f"No crop at present: the last crop was harvested around {last['harvest_date']} ({days_since} days before the latest image).",
                      days_since_harvest=days_since)
    return result


def cycle_observations(observations: List[Dict[str, Any]], cycle: Dict[str, Any], before_days: int = 25, after_days: int = 0) -> List[Dict[str, Any]]:
    """Clean observations from (green-up start - before_days) to the cycle's last green date (+ after_days)."""
    start = cycle.get("greenup_start_date") or cycle.get("first_green_date")
    lo = _d(start) - timedelta(days=before_days)
    hi = _d(cycle.get("harvest_date") or cycle["last_green_date"]) + timedelta(days=after_days)
    return [o for o in observations if lo <= _d(o["date"]) <= hi]
