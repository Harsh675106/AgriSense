"""Sentinel-1 GRD (IW, VV+VH) field backscatter time series.

Backscatter is averaged over the field in linear power and converted back to dB (averaging dB
values directly biases the mean low). The orbit direction and relative orbit are kept, because
backscatter differs between viewing geometries; comparisons should use the same relative orbit.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from collections import Counter, defaultdict
from typing import Any, Dict, List

import ee

from app.services.gee.gee_service import gee_get_info, is_gee_ready, log_terminal

MIN_VALID_COVERAGE_PCT = float(os.getenv("GEE_S1_MIN_VALID_COVERAGE_PCT", "50"))

_S1_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 1800


def _cache_key(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> str:
    geom_str = json.dumps(geometry_geojson, sort_keys=True)
    return hashlib.sha256(f"s1_{geom_str}_{start_date}_{end_date}_{MIN_VALID_COVERAGE_PCT}".encode()).hexdigest()


def _to_db(linear: float | None) -> float | None:
    if linear is None or linear <= 0:
        return None
    return round(10.0 * math.log10(linear), 2)


def get_s1_time_series_with_metadata(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> Dict[str, Any]:
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")

    key = _cache_key(geometry_geojson, start_date, end_date)
    cached = _S1_CACHE.get(key)
    if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
        log_terminal("GEE Sentinel-1 (cached)", f"{len(cached[1]['observations'])} observations, {start_date} to {end_date}")
        return cached[1]

    log_terminal("GEE Sentinel-1", f"Querying COPERNICUS/S1_GRD IW VV+VH for {start_date} to {end_date}...")
    geom = ee.Geometry(geometry_geojson)
    aoi_area = geom.area(1)
    collection = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(geom)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )

    def reduce_image(image: ee.Image) -> ee.Feature:
        linear = ee.Image(10).pow(image.select(["VV", "VH"]).divide(10)).rename(["VV_lin", "VH_lin"])
        stats = linear.reduceRegion(
            reducer=ee.Reducer.mean(), geometry=geom, scale=10, bestEffort=True, tileScale=2, maxPixels=1e9
        )
        coverage = image.geometry().intersection(geom, 1).area(1).divide(aoi_area).multiply(100.0)
        return ee.Feature(None, {
            "id": image.id(),
            "date": image.date().format("YYYY-MM-dd"),
            "orbit": image.get("orbitProperties_pass"),
            "relative_orbit": image.get("relativeOrbitNumber_start"),
            "stats": stats,
            "coverage_pct": coverage,
        })

    batch = gee_get_info(ee.Dictionary({
        "scene_count": collection.size(),
        "features": collection.map(reduce_image).toList(1000),
    }))
    scene_count = int(batch.get("scene_count", 0) or 0)

    accepted: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    scene_diagnostics: List[Dict[str, Any]] = []
    reasons: List[str] = []
    for feat in batch.get("features", []) or []:
        props = feat.get("properties", {})
        stats = props.get("stats") or {}
        coverage = float(props.get("coverage_pct") or 0.0)
        vv_lin, vh_lin = stats.get("VV_lin"), stats.get("VH_lin")
        if coverage < MIN_VALID_COVERAGE_PCT:
            reason = f"Image covers only {coverage:.0f}% of the field (needs {MIN_VALID_COVERAGE_PCT:.0f}%)"
            reasons.append("Partial coverage of the field")
        elif vv_lin is None or vh_lin is None:
            reason = "No backscatter values over the field"
            reasons.append(reason)
        else:
            reason = "Accepted"
            accepted[(props.get("date"), props.get("relative_orbit"), props.get("orbit"))].append(
                {"VV_lin": float(vv_lin), "VH_lin": float(vh_lin), "coverage": coverage}
            )
        scene_diagnostics.append({
            "scene_id": props.get("id", "unknown"),
            "acquisition_date": props.get("date"),
            "orbit": props.get("orbit"),
            "relative_orbit": props.get("relative_orbit"),
            "coverage_percentage": round(coverage, 1),
            "accepted": reason == "Accepted",
            "rejection_reason": reason,
        })

    observations: List[Dict[str, Any]] = []
    for (day, rel_orbit, orbit), group in accepted.items():
        # Adjacent slices of one pass can both cover the field: one acquisition, one observation.
        weights = [g["coverage"] for g in group]
        vv = sum(g["VV_lin"] * w for g, w in zip(group, weights)) / sum(weights)
        vh = sum(g["VH_lin"] * w for g, w in zip(group, weights)) / sum(weights)
        vv_db, vh_db = _to_db(vv), _to_db(vh)
        observations.append({
            "date": day,
            "orbit": orbit,
            "relative_orbit": rel_orbit,
            "VV": vv_db,
            "VH": vh_db,
            "VH_VV_dB": round(vh_db - vv_db, 2) if vv_db is not None and vh_db is not None else None,
            "coverage_pct": round(max(weights), 1),
        })
    observations.sort(key=lambda o: o["date"])

    reason_counts = Counter(reasons)
    accepted_scenes = sum(len(g) for g in accepted.values())
    sensor_diagnostics = {
        "sensor": "Sentinel-1",
        "found": scene_count,
        "accepted": accepted_scenes,
        "rejected": scene_count - accepted_scenes,
        "observation_dates": len(observations),
        "main_rejection_reasons": [f"{r} (x{c})" for r, c in reason_counts.most_common(3)] or ["None (all passed)"],
        "scene_diagnostics": scene_diagnostics,
    }
    result = {
        "observations": observations,
        "scene_count": scene_count,
        "valid_scene_count": accepted_scenes,
        "sensor_diagnostics": sensor_diagnostics,
    }
    if observations:
        latest = observations[-1]
        log_terminal(
            "GEE Sentinel-1",
            f"{scene_count} scenes -> {len(observations)} observations. Latest {latest['date']} "
            f"({latest['orbit']}, orbit {latest['relative_orbit']}): VV={latest['VV']} dB, VH={latest['VH']} dB",
        )
    else:
        log_terminal("GEE Sentinel-1", f"{scene_count} scenes found, none covering enough of the field.")
    _S1_CACHE[key] = (time.time(), result)
    return result


def get_s1_time_series(geometry_geojson: Dict[str, Any], start_date: str, end_date: str) -> List[Dict[str, Any]]:
    return get_s1_time_series_with_metadata(geometry_geojson, start_date, end_date)["observations"]
