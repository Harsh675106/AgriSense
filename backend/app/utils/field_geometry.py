"""Geometry used for satellite statistics of a field.

Pixels on a field's edge mix the crop with roads, bunds, trees and neighbouring fields.
For a small Punjab field (60 m x 60 m) edge pixels are more than half of all pixels, so
statistics are taken over the field shrunk inward by 10 m (one Sentinel-2 pixel) when the
remaining area is large enough, then by 5 m, and otherwise over the whole field.
Maps shown to the user still use the field's real boundary.
"""
from __future__ import annotations

import math
from typing import Any, Dict

from shapely.geometry import mapping, shape
from shapely.ops import transform

# (inward buffer in metres, minimum remaining area in m2 for that buffer to be used)
_BUFFER_STEPS = ((10.0, 1000.0), (5.0, 400.0))


def _local_metric_transforms(lat0: float):
    kx = 111_320.0 * math.cos(math.radians(lat0))
    ky = 110_574.0

    def to_metres(x, y, z=None):
        return x * kx, y * ky

    def to_degrees(x, y, z=None):
        return x / kx, y / ky

    return to_metres, to_degrees


def area_m2(geometry: Dict[str, Any]) -> float:
    geom = shape(geometry)
    to_metres, _ = _local_metric_transforms(geom.centroid.y)
    return float(transform(to_metres, geom).area)


def analysis_geometry(geometry: Dict[str, Any]) -> Dict[str, Any]:
    """Return the geometry for satellite statistics plus a description of how it was made."""
    if geometry.get("type") == "Feature":
        geometry = geometry.get("geometry") or {}
    geom = shape(geometry)
    to_metres, to_degrees = _local_metric_transforms(geom.centroid.y)
    metric = transform(to_metres, geom)
    full_area = float(metric.area)

    for buffer_m, min_area in _BUFFER_STEPS:
        inner = metric.buffer(-buffer_m, join_style=2)
        if not inner.is_empty and inner.area >= min_area:
            return {
                "geometry": mapping(transform(to_degrees, inner)),
                "edge_buffer_m": buffer_m,
                "area_m2": round(float(inner.area), 1),
                "field_area_m2": round(full_area, 1),
                "note": f"Field edge ({buffer_m:.0f} m) excluded to avoid mixed pixels.",
            }
    return {
        "geometry": mapping(geom),
        "edge_buffer_m": 0.0,
        "area_m2": round(full_area, 1),
        "field_area_m2": round(full_area, 1),
        "note": "Field is too small to exclude edge pixels; statistics include the field edge.",
    }
