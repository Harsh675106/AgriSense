"""Sentinel-2 field time series with strict cloud masking and real coverage checks.

Per scene, a pixel counts as clear only when both masks agree:
  * Cloud Score+ (GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED, band cs_cdf) >= GEE_S2_CLOUD_SCORE_THRESHOLD
  * the Scene Classification Layer is not no-data, saturated, cloud shadow, cloud, cirrus or snow.
A scene is used only when at least GEE_S2_MIN_VALID_COVERAGE_PCT of the field's pixels are clear.
Same-day tiles are merged and isolated drops are flagged (see s2_cleaning.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from datetime import date, timedelta
from typing import Any, Dict, List

import ee

from app.services.gee.gee_service import gee_get_info, is_gee_ready, log_terminal
from app.services.gee.s2_cleaning import INDEX_KEYS, flag_outliers, merge_same_day

S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
CLOUD_SCORE_PLUS = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CLOUD_SCORE_THRESHOLD = float(os.getenv("GEE_S2_CLOUD_SCORE_THRESHOLD", "0.60"))
MIN_VALID_COVERAGE_PCT = float(os.getenv("GEE_S2_MIN_VALID_COVERAGE_PCT", "50"))
# Tiles this cloudy almost never have a clear field; skipping them saves Earth Engine time.
MAX_TILE_CLOUD_PCT = 95
# Sentinel-2 surface reflectance archive over Punjab starts in late 2018.
FIRST_HISTORY_YEAR = 2019

_S2_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 1800
HISTORY_CACHE_TTL_SECONDS = 24 * 3600


def _cache_key(prefix: str, geometry_geojson: Dict[str, Any], *parts: Any) -> str:
    geom_str = json.dumps(geometry_geojson, sort_keys=True)
    return hashlib.sha256(f"{prefix}_{geom_str}_{'_'.join(map(str, parts))}".encode()).hexdigest()


def _cache_get(key: str, ttl: float) -> Dict[str, Any] | None:
    entry = _S2_CACHE.get(key)
    if entry and time.time() - entry[0] < ttl:
        return entry[1]
    return None


def mask_s2_clouds(image: ee.Image) -> ee.Image:
    """Keep pixels that Cloud Score+ calls clear and that SCL does not flag (needs the linked cs_cdf band)."""
    scl = image.select("SCL")
    invalid_scl = (
        scl.eq(0).Or(scl.eq(1)).Or(scl.eq(3)).Or(scl.eq(8)).Or(scl.eq(9)).Or(scl.eq(10)).Or(scl.eq(11))
    )
    clear = image.select("cs_cdf").gte(CLOUD_SCORE_THRESHOLD)
    valid_bands = image.select("B8").mask().And(image.select("B11").mask())
    return image.updateMask(invalid_scl.Not().And(clear).And(valid_bands))


def calculate_indices(image: ee.Image) -> ee.Image:
    """Vegetation and water indices from surface reflectance (scaled by 1e-4)."""
    nir = image.select("B8").multiply(0.0001)
    red = image.select("B4").multiply(0.0001)
    blue = image.select("B2").multiply(0.0001)
    ndvi = image.normalizedDifference(["B8", "B4"]).rename("NDVI")
    evi = image.expression(
        "2.5 * ((NIR - RED) / (NIR + 6.0 * RED - 7.5 * BLUE + 1.0))",
        {"NIR": nir, "RED": red, "BLUE": blue},
    ).rename("EVI")
    ndwi = image.normalizedDifference(["B3", "B8"]).rename("NDWI")      # McFeeters: open water
    ndmi = image.normalizedDifference(["B8", "B11"]).rename("NDMI")     # Gao: canopy water content
    ndre = image.normalizedDifference(["B8A", "B5"]).rename("NDRE")
    gndvi = image.normalizedDifference(["B8", "B3"]).rename("GNDVI")
    savi = image.expression("((NIR - RED) / (NIR + RED + 0.5)) * 1.5", {"NIR": nir, "RED": red}).rename("SAVI")
    # Bare Soil Index (Rikimaru, Roy & Miyatake 2002): high over bare soil, low over canopy
    bsi = image.expression(
        "((SWIR1 + RED) - (NIR + BLUE)) / ((SWIR1 + RED) + (NIR + BLUE))",
        {"SWIR1": image.select("B11").multiply(0.0001), "RED": red, "NIR": nir, "BLUE": blue},
    ).rename("BSI")
    return image.addBands([ndvi, evi, ndwi, ndmi, ndre, gndvi, savi, bsi])


def s2_collection(geom: ee.Geometry) -> ee.ImageCollection:
    """Sentinel-2 SR over the geometry with the Cloud Score+ band linked (not yet date-filtered)."""
    return (
        ee.ImageCollection(S2_COLLECTION)
        .filterBounds(geom)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", MAX_TILE_CLOUD_PCT))
        .linkCollection(ee.ImageCollection(CLOUD_SCORE_PLUS), ["cs_cdf"])
    )


def clear_index_collection(geom: ee.Geometry, start_date: str, end_date: str) -> ee.ImageCollection:
    """Cloud-masked Sentinel-2 images with index bands, for maps."""
    return s2_collection(geom).filterDate(start_date, end_date).map(mask_s2_clouds).map(calculate_indices)


def _reduce_scenes(collection: ee.ImageCollection, geom: ee.Geometry) -> tuple[int, List[Dict[str, Any]]]:
    """One Earth Engine request: per-scene index means plus clear / total / Cloud Score+ pixel counts."""

    def reduce_image(image: ee.Image) -> ee.Feature:
        masked = calculate_indices(mask_s2_clouds(image))
        stack = (
            masked.select(list(INDEX_KEYS))
            .addBands(ee.Image.constant(1).rename("total"))
            .addBands(image.select("cs_cdf").rename("cs_avail"))
        )
        stats = stack.reduceRegion(
            reducer=ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True),
            geometry=geom,
            scale=10,
            bestEffort=True,
            tileScale=2,
            maxPixels=1e9,
        )
        return ee.Feature(None, {
            "id": image.id(),
            "date": image.date().format("YYYY-MM-dd"),
            "tile_cloud_pct": image.get("CLOUDY_PIXEL_PERCENTAGE"),
            "stats": stats,
        })

    batch = gee_get_info(ee.Dictionary({
        "scene_count": collection.size(),
        "features": collection.map(reduce_image).toList(2000),
    }))
    return int(batch.get("scene_count", 0) or 0), batch.get("features", []) or []


def _evaluate_scenes(raw_features: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    accepted: List[Dict[str, Any]] = []
    diagnostics: List[Dict[str, Any]] = []
    reasons: List[str] = []
    for feat in raw_features:
        props = feat.get("properties", {})
        stats = props.get("stats") or {}
        total = float(stats.get("total_count") or 0)
        valid = float(stats.get("NDVI_count") or 0)
        cs_avail = float(stats.get("cs_avail_count") or 0)
        valid_pct = round(valid / total * 100.0, 1) if total else 0.0

        if total == 0:
            reason = "Field outside the image footprint"
        elif cs_avail == 0:
            reason = "Cloud Score+ mask not yet published for this image"
        elif stats.get("NDVI_mean") is None or valid_pct < MIN_VALID_COVERAGE_PCT:
            reason = f"Only {valid_pct:.0f}% of the field clear (needs {MIN_VALID_COVERAGE_PCT:.0f}%)"
        else:
            reason = "Accepted"

        if reason == "Accepted":
            scene = {"date": props.get("date"), "valid_pct": valid_pct, "valid_pixels": valid}
            for key in INDEX_KEYS:
                value = stats.get(f"{key}_mean")
                scene[key] = float(value) if value is not None else None
            accepted.append(scene)
        else:
            reasons.append("Too cloudy over the field" if reason.startswith("Only") else reason)

        diagnostics.append({
            "scene_id": props.get("id", "unknown"),
            "acquisition_date": props.get("date"),
            "tile_cloud_percentage": props.get("tile_cloud_pct"),
            "field_clear_pixel_percentage": valid_pct,
            "accepted": reason == "Accepted",
            "rejection_reason": reason,
        })
    return accepted, diagnostics, reasons


def get_s2_time_series_with_metadata(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> Dict[str, Any]:
    """Cleaned Sentinel-2 observations (one per acquisition date) and per-scene diagnostics."""
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")

    key = _cache_key("s2", geometry_geojson, start_date, end_date, CLOUD_SCORE_THRESHOLD, MIN_VALID_COVERAGE_PCT)
    cached = _cache_get(key, CACHE_TTL_SECONDS)
    if cached:
        log_terminal("GEE Sentinel-2 (cached)", f"{len(cached['observations'])} observations, {start_date} to {end_date}")
        return cached

    log_terminal("GEE Sentinel-2", f"Querying {S2_COLLECTION} + Cloud Score+ for {start_date} to {end_date}...")
    geom = ee.Geometry(geometry_geojson)
    scene_count, raw = _reduce_scenes(s2_collection(geom).filterDate(start_date, end_date), geom)

    accepted, scene_diagnostics, reasons = _evaluate_scenes(raw)
    observations = flag_outliers(merge_same_day(accepted))
    outliers = sum(1 for o in observations if o.get("outlier"))
    duplicate_tiles = len(accepted) - len(observations)

    reason_counts = Counter(reasons)
    sensor_diagnostics = {
        "sensor": "Sentinel-2",
        "found": scene_count,
        "accepted": len(accepted),
        "rejected": scene_count - len(accepted),
        "observation_dates": len(observations),
        "same_day_tiles_merged": duplicate_tiles,
        "outliers_flagged": outliers,
        "cloud_score_threshold": CLOUD_SCORE_THRESHOLD,
        "min_clear_field_pct": MIN_VALID_COVERAGE_PCT,
        "main_rejection_reasons": [f"{r} (x{c})" for r, c in reason_counts.most_common(3)] or ["None (all passed)"],
        "scene_diagnostics": scene_diagnostics,
    }
    mean_valid = round(sum(o["valid_pct"] for o in observations) / len(observations), 1) if observations else 0.0
    result = {
        "observations": observations,
        "scene_count": scene_count,
        "valid_scene_count": len(accepted),
        "valid_coverage_pct": mean_valid,
        "sensor_diagnostics": sensor_diagnostics,
    }
    if observations:
        latest = observations[-1]
        log_terminal(
            "GEE Sentinel-2",
            f"{scene_count} scenes -> {len(accepted)} clear -> {len(observations)} dates "
            f"({duplicate_tiles} same-day tiles merged, {outliers} outliers flagged). "
            f"Latest {latest['date']}: NDVI={latest['NDVI']:.3f}, NDMI={latest['NDMI']:.3f}",
        )
    else:
        log_terminal("GEE Sentinel-2", f"{scene_count} scenes found, none with a clear view of the field.")
    _S2_CACHE[key] = (time.time(), result)
    return result


def get_s2_time_series(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> List[Dict[str, Any]]:
    return get_s2_time_series_with_metadata(geometry_geojson, start_date, end_date)["observations"]


def same_period_windows(center: date, half_window_days: int, first_year: int) -> List[tuple[date, date, int]]:
    """(start, end_exclusive, year) windows around the same calendar day in each earlier year."""
    windows = []
    for year in range(first_year, center.year):
        try:
            anchor = center.replace(year=year)
        except ValueError:  # 29 Feb
            anchor = center.replace(year=year, day=28)
        windows.append((anchor - timedelta(days=half_window_days), anchor + timedelta(days=half_window_days + 1), year))
    return windows


def get_s2_same_period_history(
    geometry_geojson: Dict[str, Any], center_date: str, half_window_days: int = 20
) -> Dict[str, Any]:
    """Cleaned observations from the same +/- half_window_days period of every earlier year since 2019.

    Used as the field's own baseline (what is normal for this field at this time of year).
    """
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")
    center = date.fromisoformat(center_date)
    key = _cache_key("s2hist", geometry_geojson, center_date, half_window_days, CLOUD_SCORE_THRESHOLD, MIN_VALID_COVERAGE_PCT)
    cached = _cache_get(key, HISTORY_CACHE_TTL_SECONDS)
    if cached:
        return cached

    windows = same_period_windows(center, half_window_days, FIRST_HISTORY_YEAR)
    if not windows:
        return {"by_year": {}, "windows": []}
    log_terminal("GEE Sentinel-2 history", f"Same-period baseline around {center_date} (+/-{half_window_days} d), {windows[0][2]}-{windows[-1][2]}...")
    geom = ee.Geometry(geometry_geojson)
    date_filter = ee.Filter.Or(*[ee.Filter.date(s.isoformat(), e.isoformat()) for s, e, _ in windows])
    _, raw = _reduce_scenes(s2_collection(geom).filter(date_filter), geom)
    accepted, _, _ = _evaluate_scenes(raw)
    observations = flag_outliers(merge_same_day(accepted))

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
    log_terminal("GEE Sentinel-2 history", f"{sum(len(v) for v in by_year.values())} clear dates in {len(by_year)} years")
    _S2_CACHE[key] = (time.time(), result)
    return result
