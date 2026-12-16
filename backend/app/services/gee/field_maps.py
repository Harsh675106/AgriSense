"""Within-field maps from the latest clear Sentinel-2 image (10 m cells clipped to the field).

* Canopy map: dense canopy / sparse canopy / bare soil / water, from that image's NDVI and NDWI.
  It shows where the crop is thin or missing; it does not identify crop types per pixel.
* Relative moisture map: each cell's NDMI compared with the field median on the same image
  (drier / similar / wetter than the field average). Cells without canopy are shown separately.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List

import ee

from app.services.gee.gee_service import gee_get_info, is_gee_ready
from app.services.gee.sentinel2_service import calculate_indices, mask_s2_clouds, s2_collection
from app.utils.geometry import clipped_sample_cell

logger = logging.getLogger("agrisense.gee.maps")
MAX_PIXELS = 400


def _empty(image_date: str | None = None, reason: str | None = None) -> Dict[str, Any]:
    return {"type": "FeatureCollection", "features": [], "image_date": image_date, "message": reason}


def _sample(geometry: Dict[str, Any], image_date: str, bands: List[str]) -> List[Dict[str, Any]]:
    geom = ee.Geometry(geometry)
    day = date.fromisoformat(image_date)
    image = (
        s2_collection(geom)
        .filterDate(day.isoformat(), (day + timedelta(days=1)).isoformat())
        .map(mask_s2_clouds)
        .map(calculate_indices)
        .mosaic()
        .select(bands)
    )
    samples = gee_get_info(image.sample(region=geom, scale=10, numPixels=MAX_PIXELS, geometries=True, dropNulls=True, seed=42, tileScale=4))
    return samples.get("features", []) or []


def canopy_map(geometry: Dict[str, Any], image_date: str | None) -> Dict[str, Any]:
    if not is_gee_ready() or not image_date:
        return _empty(image_date, "No clear image available for the map.")
    try:
        points = _sample(geometry, image_date, ["NDVI", "NDWI"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Canopy map failed: %s", exc)
        return _empty(image_date, "The map could not be generated.")
    features = []
    for feat in points:
        props = feat.get("properties", {})
        ndvi, ndwi = props.get("NDVI"), props.get("NDWI")
        if ndvi is None:
            continue
        if ndwi is not None and ndwi > 0.1 and ndvi < 0.2:
            cls = "Water"
        elif ndvi < 0.2:
            cls = "Bare soil"
        elif ndvi < 0.5:
            cls = "Sparse canopy"
        else:
            cls = "Dense canopy"
        cell = clipped_sample_cell(feat["geometry"]["coordinates"], geometry)
        if cell:
            features.append({"type": "Feature", "geometry": cell, "properties": {"class": cls, "crop": cls, "ndvi": round(ndvi, 3)}})
    return {"type": "FeatureCollection", "features": features, "image_date": image_date,
            "legend": ["Dense canopy", "Sparse canopy", "Bare soil", "Water"],
            "message": None if features else "No clear pixels inside the field on this image."}


def relative_moisture_map(geometry: Dict[str, Any], image_date: str | None) -> Dict[str, Any]:
    if not is_gee_ready() or not image_date:
        return _empty(image_date, "No clear image available for the map.")
    try:
        points = _sample(geometry, image_date, ["NDVI", "NDMI"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Relative moisture map failed: %s", exc)
        return _empty(image_date, "The map could not be generated.")
    canopy = [p for p in points if (p.get("properties", {}).get("NDVI") or 0) >= 0.3 and p["properties"].get("NDMI") is not None]
    if not canopy:
        return _empty(image_date, "No crop canopy inside the field on this image.")
    field_median = median(p["properties"]["NDMI"] for p in canopy)
    features = []
    for feat in points:
        props = feat.get("properties", {})
        ndvi, ndmi = props.get("NDVI"), props.get("NDMI")
        if ndvi is None or ndmi is None:
            continue
        if ndvi < 0.3:
            cls, diff = "Little or no canopy", None
        else:
            diff = ndmi - field_median
            cls = "Drier than field average" if diff <= -0.05 else ("Wetter than field average" if diff >= 0.05 else "Similar to field average")
        cell = clipped_sample_cell(feat["geometry"]["coordinates"], geometry)
        if cell:
            features.append({"type": "Feature", "geometry": cell, "properties": {
                "relative_class": cls, "stress_class": cls, "ndmi": round(ndmi, 3),
                "difference_from_median": round(diff, 3) if diff is not None else None,
            }})
    return {"type": "FeatureCollection", "features": features, "image_date": image_date, "field_median_ndmi": round(field_median, 3),
            "legend": ["Drier than field average", "Similar to field average", "Wetter than field average", "Little or no canopy"]}
