"""Landsat 8/9 Collection 2 Level-2 land surface temperature (LST) over a field.

Pixels are masked with QA_PIXEL bits 0-5 (fill, dilated cloud, cirrus, cloud, cloud shadow,
snow). A scene is used only when at least MIN_VALID_COVERAGE_PCT of the field is clear.
Landsat's thermal band is 100 m (delivered on a 30 m grid), so on small fields the value
also includes surrounding land.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from datetime import date, timedelta
from typing import Any, Dict, List

import ee

from app.services.gee.gee_service import gee_get_info, is_gee_ready, log_terminal
from app.services.gee.sentinel2_service import same_period_windows

MIN_VALID_COVERAGE_PCT = 50.0
FIRST_HISTORY_YEAR = 2014   # first full year of Landsat 8
QA_MASK_BITS = (0, 1, 2, 3, 4, 5)

_LANDSAT_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 1800
HISTORY_CACHE_TTL_SECONDS = 24 * 3600


def _cache_key(prefix: str, geometry_geojson: Dict[str, Any], *parts: Any) -> str:
    geom_str = json.dumps(geometry_geojson, sort_keys=True)
    return hashlib.sha256(f"{prefix}_{geom_str}_{'_'.join(map(str, parts))}".encode()).hexdigest()


def mask_landsat_sr(image: ee.Image) -> ee.Image:
    qa = image.select("QA_PIXEL")
    bad = 0
    for bit in QA_MASK_BITS:
        bad |= 1 << bit
    return image.updateMask(qa.bitwiseAnd(bad).eq(0))


def calculate_lst(image: ee.Image) -> ee.Image:
    """ST_B10 digital number -> degrees Celsius (Collection 2 scale 0.00341802, offset 149.0 K)."""
    lst = image.select("ST_B10").multiply(0.00341802).add(149.0).subtract(273.15).rename("LST")
    return image.addBands(lst)


def _landsat_collection(geom: ee.Geometry) -> ee.ImageCollection:
    l8 = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(geom)
    l9 = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(geom)
    return l8.merge(l9)


def _reduce(collection: ee.ImageCollection, geom: ee.Geometry) -> tuple[int, List[Dict[str, Any]]]:
    def reduce_image(image: ee.Image) -> ee.Feature:
        masked = calculate_lst(mask_landsat_sr(image))
        stack = masked.select("LST").addBands(ee.Image.constant(1).rename("total"))
        stats = stack.reduceRegion(
            reducer=ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True),
            geometry=geom, scale=30, bestEffort=True, tileScale=2, maxPixels=1e9,
        )
        return ee.Feature(None, {
            "id": image.id(),
            "date": image.date().format("YYYY-MM-dd"),
            "spacecraft": image.get("SPACECRAFT_ID"),
            "stats": stats,
        })

    batch = gee_get_info(ee.Dictionary({
        "scene_count": collection.size(),
        "features": collection.map(reduce_image).toList(2000),
    }))
    return int(batch.get("scene_count", 0) or 0), batch.get("features", []) or []


def _evaluate(raw: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    observations: List[Dict[str, Any]] = []
    diagnostics: List[Dict[str, Any]] = []
    reasons: List[str] = []
    for feat in raw:
        props = feat.get("properties", {})
        stats = props.get("stats") or {}
        total = float(stats.get("total_count") or 0)
        valid = float(stats.get("LST_count") or 0)
        valid_pct = round(valid / total * 100.0, 1) if total else 0.0
        lst = stats.get("LST_mean")
        if total == 0:
            reason = "Field outside the image footprint"
        elif lst is None or valid_pct < MIN_VALID_COVERAGE_PCT:
            reason = f"Only {valid_pct:.0f}% of the field clear (needs {MIN_VALID_COVERAGE_PCT:.0f}%)"
        else:
            reason = "Accepted"
        if reason == "Accepted":
            observations.append({
                "date": props.get("date"),
                "LST": round(float(lst), 2),
                "valid_pct": valid_pct,
                "spacecraft": props.get("spacecraft"),
            })
        else:
            reasons.append("Too cloudy over the field" if reason.startswith("Only") else reason)
        diagnostics.append({
            "scene_id": props.get("id", "unknown"),
            "acquisition_date": props.get("date"),
            "field_clear_pixel_percentage": valid_pct,
            "lst_celsius": round(float(lst), 2) if reason == "Accepted" else None,
            "accepted": reason == "Accepted",
            "rejection_reason": reason,
        })
    # Overlapping path/rows give the same overpass twice: keep one observation per date.
    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for obs in observations:
        by_date.setdefault(obs["date"], []).append(obs)
    merged = []
    for day in sorted(by_date):
        group = by_date[day]
        weight = sum(o["valid_pct"] for o in group)
        merged.append({
            "date": day,
            "LST": round(sum(o["LST"] * o["valid_pct"] for o in group) / weight, 2),
            "valid_pct": max(o["valid_pct"] for o in group),
            "spacecraft": group[0]["spacecraft"],
        })
    return merged, diagnostics, reasons


def get_landsat_lst_time_series_with_metadata(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> Dict[str, Any]:
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")
    key = _cache_key("lst", geometry_geojson, start_date, end_date)
    cached = _LANDSAT_CACHE.get(key)
    if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    log_terminal("GEE Landsat LST", f"Querying Landsat 8/9 L2 surface temperature for {start_date} to {end_date}...")
    geom = ee.Geometry(geometry_geojson)
    scene_count, raw = _reduce(_landsat_collection(geom).filterDate(start_date, end_date), geom)
    observations, diagnostics, reasons = _evaluate(raw)
    reason_counts = Counter(reasons)
    result = {
        "observations": observations,
        "scene_count": scene_count,
        "valid_scene_count": len(observations),
        "sensor_diagnostics": {
            "sensor": "Landsat 8/9",
            "found": scene_count,
            "accepted": len(observations),
            "rejected": scene_count - len(observations),
            "main_rejection_reasons": [f"{r} (x{c})" for r, c in reason_counts.most_common(3)] or ["None (all passed)"],
            "scene_diagnostics": diagnostics,
        },
    }
    if observations:
        log_terminal("GEE Landsat LST", f"{scene_count} scenes -> {len(observations)} clear. Latest {observations[-1]['date']}: {observations[-1]['LST']:.1f} °C")
    else:
        log_terminal("GEE Landsat LST", f"{scene_count} scenes found, none with a clear view of the field.")
    _LANDSAT_CACHE[key] = (time.time(), result)
    return result


def get_landsat_lst_time_series(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> List[Dict[str, Any]]:
    return get_landsat_lst_time_series_with_metadata(geometry_geojson, start_date, end_date)["observations"]


def get_landsat_same_period_history(
    geometry_geojson: Dict[str, Any], center_date: str, half_window_days: int = 20
) -> Dict[str, Any]:
    """Clear LST observations from the same period of every earlier year since 2014."""
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")
    center = date.fromisoformat(center_date)
    key = _cache_key("lsthist", geometry_geojson, center_date, half_window_days)
    cached = _LANDSAT_CACHE.get(key)
    if cached and time.time() - cached[0] < HISTORY_CACHE_TTL_SECONDS:
        return cached[1]

    windows = same_period_windows(center, half_window_days, FIRST_HISTORY_YEAR)
    geom = ee.Geometry(geometry_geojson)
    date_filter = ee.Filter.Or(*[ee.Filter.date(s.isoformat(), e.isoformat()) for s, e, _ in windows])
    _, raw = _reduce(_landsat_collection(geom).filter(date_filter), geom)
    observations, _, _ = _evaluate(raw)
    by_year: Dict[int, List[Dict[str, Any]]] = {}
    for obs in observations:
        obs_date = date.fromisoformat(obs["date"])
        for start, end, year in windows:
            if start <= obs_date < end:
                by_year.setdefault(year, []).append(obs)
                break
    result = {
        "by_year": by_year,
        "windows": [{"year": y, "start": s.isoformat(), "end": (e - timedelta(days=1)).isoformat()} for s, e, y in windows],
    }
    log_terminal("GEE Landsat history", f"{len(observations)} clear LST dates in {len(by_year)} years around {center_date}")
    _LANDSAT_CACHE[key] = (time.time(), result)
    return result
