"""Within-field maps from the latest clear Sentinel-2 image (10 m pixels clipped to the field).

* Canopy map: every pixel of the field on that image, classified once (canopy_classes.py) into dense
  canopy / sparse canopy / bare soil / water / other. Pixels removed by the cloud masks are kept on the
  map as "masked" and excluded from every share. The class shares, the green canopy cover and the map
  therefore come from the same pixels and the same image date. It shows where the crop is thin or
  missing; it does not identify crop types per pixel.
* Relative moisture map: each canopy pixel's NDMI compared with the field median on the same image
  (drier / similar / wetter than the field average). Pixels without canopy are shown separately.

Pixels are read on the Sentinel-2 10 m grid of that day's image (not a resampled grid), and every
pixel of the field is read up to MAX_FULL_PIXELS (30 ha); larger fields are sampled and say so.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List

import ee

from app.services.gee import canopy_classes
from app.services.gee.gee_service import gee_get_info, is_gee_ready
from app.services.gee.sentinel2_service import CLOUD_SCORE_THRESHOLD, calculate_indices, mask_s2_clouds, s2_collection
from app.utils.field_geometry import area_m2
from app.utils.geometry import clipped_sample_cell

logger = logging.getLogger("agrisense.gee.maps")
MAX_FULL_PIXELS = 3000


def _empty(image_date: str | None = None, reason: str | None = None) -> Dict[str, Any]:
    return {"type": "FeatureCollection", "features": [], "image_date": image_date, "message": reason}


def _sample_pixels(geometry: Dict[str, Any], image_date: str, bands: List[str]) -> tuple[List[Dict[str, Any]], bool]:
    """Every 10 m pixel of the field on `image_date`, masked ones included (their index values are null).

    Returns (features, sampled). Each feature has the index bands plus `SCL` and `cs_cdf` of the raw
    image, so a masked pixel can say why it was masked.
    """
    geom = ee.Geometry(geometry)
    day = date.fromisoformat(image_date)
    day_images = s2_collection(geom).filterDate(day.isoformat(), (day + timedelta(days=1)).isoformat())
    projection = day_images.first().select("B4").projection()
    clear = day_images.map(mask_s2_clouds).map(calculate_indices).mosaic().select(bands)
    raw = day_images.mosaic().select(["SCL", "cs_cdf"]).unmask(-1)
    stack = ee.Image.constant(1).rename("px").addBands(clear).addBands(raw)

    expected_pixels = area_m2(geometry) / 100.0
    sampled = expected_pixels > MAX_FULL_PIXELS
    kwargs: Dict[str, Any] = {"region": geom, "projection": projection, "geometries": True, "dropNulls": False, "tileScale": 4}
    if sampled:
        kwargs.update(numPixels=MAX_FULL_PIXELS, seed=42)
    samples = gee_get_info(stack.sample(**kwargs))
    return samples.get("features", []) or [], sampled


def canopy_map(geometry: Dict[str, Any], image_date: str | None) -> Dict[str, Any]:
    if not is_gee_ready() or not image_date:
        return _empty(image_date, "No clear image available for the map.")
    try:
        points, sampled = _sample_pixels(geometry, image_date, ["NDVI", "NDWI"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Canopy map failed: %s", exc)
        return _empty(image_date, "The map could not be generated.")

    pixels: List[Dict[str, Any]] = []
    features: List[Dict[str, Any]] = []
    for feat in points:
        props = feat.get("properties", {})
        ndvi, ndwi, scl = props.get("NDVI"), props.get("NDWI"), props.get("SCL")
        valid = ndvi is not None or ndwi is not None
        if valid:
            key = canopy_classes.classify_pixel(ndvi, ndwi, scl)
            pixels.append({"valid": True, "class": key, "ndvi": ndvi})
            label = canopy_classes.LABELS[key]
        else:
            reason = canopy_classes.mask_reason(scl, props.get("cs_cdf"), CLOUD_SCORE_THRESHOLD)
            pixels.append({"valid": False, "mask_reason": reason})
            label = canopy_classes.MASKED_LABEL
        cell = clipped_sample_cell(feat["geometry"]["coordinates"], geometry)
        if cell:
            features.append({"type": "Feature", "geometry": cell, "properties": {
                "class": label, "crop": label, "ndvi": round(ndvi, 3) if ndvi is not None else None,
            }})

    stats = canopy_classes.summarize(pixels, image_date=image_date, sampled=sampled)
    if stats["status"] != "ok":
        message = stats["message"]
    elif sampled:
        message = f"Large field: {stats['total_pixels']} pixels sampled across it."
    else:
        message = None
    return {"type": "FeatureCollection", "features": features, "image_date": image_date,
            "legend": [label for _, label in canopy_classes.CLASSES],
            "stats": stats,
            "message": message}


def relative_moisture_map(geometry: Dict[str, Any], image_date: str | None) -> Dict[str, Any]:
    if not is_gee_ready() or not image_date:
        return _empty(image_date, "No clear image available for the map.")
    try:
        points, _ = _sample_pixels(geometry, image_date, ["NDVI", "NDMI"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Relative moisture map failed: %s", exc)
        return _empty(image_date, "The map could not be generated.")
    points = [p for p in points if p.get("properties", {}).get("NDVI") is not None and p["properties"].get("NDMI") is not None]
    canopy = [p for p in points if p["properties"]["NDVI"] >= 0.3]
    if not canopy:
        return _empty(image_date, "No crop canopy inside the field on this image.")
    field_median = median(p["properties"]["NDMI"] for p in canopy)
    features = []
    for feat in points:
        props = feat.get("properties", {})
        ndvi, ndmi = props["NDVI"], props["NDMI"]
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
