"""Soil water-holding capacity of a field from OpenLandMap soil maps (250 m) in Earth Engine.

Field capacity (33 kPa) and wilting point (1500 kPa) water contents are computed from sand,
clay and organic matter with the Saxton & Rawls (2006) pedotransfer equations
(Soil Sci. Soc. Am. J. 70:1569-1578). OpenLandMap has no 1500 kPa layer in Earth Engine, and
using one method for both keeps the pair consistent.
Map values are regional estimates (250 m); a soil test of the field is more accurate.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Dict, List

import ee

from app.services.gee.gee_service import gee_get_info, is_gee_ready, log_terminal

SAND = "OpenLandMap/SOL/SOL_SAND-WFRACTION_USDA-3A1A1A_M/v02"        # % (w)
CLAY = "OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02"        # % (w)
ORGANIC_CARBON = "OpenLandMap/SOL/SOL_ORGANIC-CARBON_USDA-6A1C_M/v02"  # x 5 g/kg
TEXTURE = "OpenLandMap/SOL/SOL_TEXTURE-CLASS_USDA-TT_M/v02"
DEPTHS_CM = (0, 10, 30, 60, 100, 200)
TEXTURE_CLASSES = {
    1: "Clay", 2: "Silty clay", 3: "Sandy clay", 4: "Clay loam", 5: "Silty clay loam", 6: "Sandy clay loam",
    7: "Loam", 8: "Silt loam", 9: "Sandy loam", 10: "Silt", 11: "Loamy sand", 12: "Sand",
}

_SOIL_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
CACHE_TTL_SECONDS = 7 * 24 * 3600


def saxton_rawls(sand_pct: float, clay_pct: float, organic_matter_pct: float) -> tuple[float, float]:
    """(field capacity, wilting point) volumetric water content, m3/m3."""
    s, c, om = sand_pct / 100.0, clay_pct / 100.0, max(0.0, min(organic_matter_pct, 8.0))
    t1500 = -0.024 * s + 0.487 * c + 0.006 * om + 0.005 * s * om - 0.013 * c * om + 0.068 * s * c + 0.031
    wp = t1500 + (0.14 * t1500 - 0.02)
    t33 = -0.251 * s + 0.195 * c + 0.011 * om + 0.006 * s * om - 0.027 * c * om + 0.452 * s * c + 0.299
    fc = t33 + (1.283 * t33 * t33 - 0.374 * t33 - 0.015)
    return round(fc, 4), round(wp, 4)


def available_water_mm(profile: List[Dict[str, Any]], root_depth_m: float) -> float:
    """Total available water (FAO-56 TAW, mm) in the top root_depth_m, integrating the depth profile."""
    depth_cm = root_depth_m * 100.0
    total = 0.0
    for upper, lower in zip(profile, profile[1:]):
        top, bottom = upper["depth_cm"], lower["depth_cm"]
        if top >= depth_cm:
            break
        bottom_used = min(bottom, depth_cm)
        # linear interpolation of available water between the two standard depths
        aw_top = upper["fc"] - upper["wp"]
        aw_bottom_full = lower["fc"] - lower["wp"]
        frac = (bottom_used - top) / (bottom - top)
        aw_bottom = aw_top + (aw_bottom_full - aw_top) * frac
        total += (aw_top + aw_bottom) / 2.0 * (bottom_used - top) * 10.0  # cm -> mm
    return round(total, 1)


def get_soil_profile(geometry_geojson: Dict[str, Any]) -> Dict[str, Any]:
    if not is_gee_ready():
        raise RuntimeError("Google Earth Engine is not initialized or authenticated.")
    key = hashlib.sha256(json.dumps(geometry_geojson, sort_keys=True).encode()).hexdigest()
    cached = _SOIL_CACHE.get(key)
    if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    geom = ee.Geometry(geometry_geojson)
    # Small fields can fall between 250 m pixel centres; a 125 m buffer guarantees a value.
    region = geom.buffer(125)
    stack = (
        ee.Image(SAND).rename([f"sand_{d}" for d in DEPTHS_CM])
        .addBands(ee.Image(CLAY).rename([f"clay_{d}" for d in DEPTHS_CM]))
        .addBands(ee.Image(ORGANIC_CARBON).rename([f"oc_{d}" for d in DEPTHS_CM]))
        .addBands(ee.Image(TEXTURE).select("b0").rename("texture"))
    )
    values = gee_get_info(stack.reduceRegion(reducer=ee.Reducer.mean(), geometry=region, scale=250, maxPixels=1e8))
    profile = []
    for depth in DEPTHS_CM:
        sand, clay, oc = values.get(f"sand_{depth}"), values.get(f"clay_{depth}"), values.get(f"oc_{depth}")
        if sand is None or clay is None or oc is None:
            raise RuntimeError("OpenLandMap soil maps have no value at this location.")
        organic_matter = float(oc) * 5.0 / 10.0 * 1.724   # x5 g/kg -> % organic carbon -> % organic matter
        fc, wp = saxton_rawls(float(sand), float(clay), organic_matter)
        profile.append({
            "depth_cm": depth,
            "sand_pct": round(float(sand), 1),
            "clay_pct": round(float(clay), 1),
            "organic_matter_pct": round(organic_matter, 2),
            "fc": fc,
            "wp": wp,
        })
    texture_code = values.get("texture")
    result = {
        "profile": profile,
        "texture_topsoil": TEXTURE_CLASSES.get(int(round(texture_code))) if texture_code is not None else None,
        "source": "OpenLandMap soil maps (250 m) + Saxton & Rawls (2006) equations",
        "note": "Regional soil-map estimate, not a soil test of this field.",
    }
    log_terminal("GEE Soil", f"{result['texture_topsoil']}: FC {profile[1]['fc']:.3f}, WP {profile[1]['wp']:.3f} m3/m3 at 10 cm")
    _SOIL_CACHE[key] = (time.time(), result)
    return result
