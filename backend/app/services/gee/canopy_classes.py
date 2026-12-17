"""One canopy classification for a field's Sentinel-2 image (pure Python, no Earth Engine).

The canopy map, the class shares under it and the "green canopy cover" figure all come from the
same pixels of the same image, so they always agree:

    green canopy cover = dense canopy + sparse canopy
    dense + sparse + bare soil + water + other = 100 % of the clear (valid) pixels

Thresholds (10 m pixels, surface reflectance):
  * NDVI >= 0.5          dense canopy      } Sobrino, Jimenez-Munoz & Paolini (2004), Remote Sensing of
  * 0.2 <= NDVI < 0.5    sparse canopy     } Environment 90: 434-440 (NDVI threshold method: below 0.2 bare
  * NDVI < 0.2           bare soil         } soil, above 0.5 full vegetation, in between a soil/plant mix)
  * NDWI > 0 and NDVI < 0.2   water        McFeeters (1996) NDWI; the same NDWI > 0 rule as the crop-cycle check
  * Other / unclassified: a clear pixel whose indices cannot be computed, or that the Sentinel-2 scene
    classification marks as a dark area (SCL 2, often topographic or building shadow), which would
    otherwise be read as bare soil.

Pixels removed by the cloud masks (Cloud Score+ and SCL cloud, cirrus, shadow, snow, saturated, no data)
are not classified at all: they are reported as masked, with the reason, and never counted as bare soil.
If no pixel is clear the result says "insufficient image coverage" instead of 0 % vegetation.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

DENSE_NDVI = 0.5
SPARSE_NDVI = 0.2
WATER_NDWI = 0.0
SCL_DARK_AREA = 2

# key, label (labels are what the map and the frontend legend use)
CLASSES: List[tuple[str, str]] = [
    ("dense_canopy", "Dense canopy"),
    ("sparse_canopy", "Sparse canopy"),
    ("bare_soil", "Bare soil"),
    ("water", "Water"),
    ("other", "Other / unclassified"),
]
LABELS = dict(CLASSES)
MASKED_LABEL = "Masked (cloud, shadow or no data)"

THRESHOLDS: Dict[str, Any] = {
    "dense_canopy": f"NDVI >= {DENSE_NDVI}",
    "sparse_canopy": f"{SPARSE_NDVI} <= NDVI < {DENSE_NDVI}",
    "bare_soil": f"NDVI < {SPARSE_NDVI} (and not water)",
    "water": f"NDWI > {WATER_NDWI} and NDVI < {SPARSE_NDVI}",
    "other": "clear pixel without valid NDVI/NDWI, or Sentinel-2 SCL 'dark area' (shadow)",
    "references": [
        "Sobrino, J.A., Jimenez-Munoz, J.C. & Paolini, L. (2004). Land surface temperature retrieval from LANDSAT TM 5. Remote Sensing of Environment 90, 434-440.",
        "McFeeters, S.K. (1996). The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features. Int. J. Remote Sensing 17, 1425-1432.",
    ],
}

# Sentinel-2 Scene Classification Layer values that the cloud mask removes, grouped by reason.
_SCL_REASON = {0: "no_data", 1: "no_data", 3: "cloud_shadow", 8: "cloud", 9: "cloud", 10: "cloud", 11: "snow"}


def _num(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None  # NaN -> None


def classify_pixel(ndvi: Any, ndwi: Any, scl: Any = None) -> str:
    """Class key of one clear pixel."""
    ndvi_v, ndwi_v = _num(ndvi), _num(ndwi)
    if ndvi_v is None or not -1.0 <= ndvi_v <= 1.0:
        return "other"
    if _num(scl) == SCL_DARK_AREA:
        return "other"
    if ndvi_v < SPARSE_NDVI:
        if ndwi_v is not None and ndwi_v > WATER_NDWI:
            return "water"
        return "bare_soil"
    if ndvi_v < DENSE_NDVI:
        return "sparse_canopy"
    return "dense_canopy"


def mask_reason(scl: Any, cloud_score: Any, threshold: float) -> str:
    """Why a pixel was removed by the cloud masks (for the coverage breakdown)."""
    scl_v = _num(scl)
    if scl_v is not None and int(scl_v) in _SCL_REASON:
        return _SCL_REASON[int(scl_v)]
    cs = _num(cloud_score)
    if cs is None or cs < 0:
        return "no_data"
    if cs < threshold:
        return "cloud"   # Cloud Score+ below the clear threshold: cloud, haze or cloud shadow
    return "no_data"


def _pct(part: int, whole: int) -> Optional[float]:
    return round(part / whole * 100.0, 1) if whole else None


def summarize(pixels: Iterable[Dict[str, Any]], *, image_date: Optional[str], sampled: bool = False) -> Dict[str, Any]:
    """Class shares of one image.

    `pixels`: dicts with `valid` (bool), `class` (class key, for valid pixels), `ndvi`, and `mask_reason`
    (for masked pixels). Every share uses the same denominator: the number of valid pixels.
    """
    counts = {key: 0 for key, _ in CLASSES}
    masked: Dict[str, int] = {}
    total = valid = 0
    ndvi_sum, ndvi_n = 0.0, 0
    for px in pixels:
        total += 1
        if not px.get("valid"):
            reason = px.get("mask_reason") or "no_data"
            masked[reason] = masked.get(reason, 0) + 1
            continue
        valid += 1
        counts[px["class"]] += 1
        ndvi = _num(px.get("ndvi"))
        if ndvi is not None:
            ndvi_sum += ndvi
            ndvi_n += 1

    base = {
        "image_date": image_date,
        "total_pixels": total,
        "valid_pixels": valid,
        "masked_pixels": total - valid,
        "masked_by_reason": masked,
        "field_coverage_pct": _pct(valid, total),
        "pixel_size_m": 10,
        "sampled": sampled,
        "thresholds": THRESHOLDS,
    }
    if valid == 0:
        return {
            **base,
            "status": "insufficient_coverage",
            "message": "Insufficient image coverage: no clear pixel inside the field on this image, so canopy cannot be measured.",
            "classes": None,
            "green_canopy_pct": None,
            "mean_ndvi": None,
        }
    classes = {
        key: {"label": label, "pixels": counts[key], "pct": _pct(counts[key], valid)}
        for key, label in CLASSES
    }
    green_pixels = counts["dense_canopy"] + counts["sparse_canopy"]
    return {
        **base,
        "status": "ok",
        "message": None,
        "classes": classes,
        "green_canopy_pixels": green_pixels,
        "green_canopy_pct": _pct(green_pixels, valid),
        "mean_ndvi": round(ndvi_sum / ndvi_n, 3) if ndvi_n else None,
    }
