"""Crop water stress indicators compared with the field's own history (pure functions).

Each indicator gives a level from 0 (no stress) to 4, with published class limits:

* Leaf water (NDMI) percentile: today's NDMI ranked against all clear images of this field in the
  same +/-20-day period of earlier years. Levels follow the US Drought Monitor percentile classes
  (30th and above none, 20-30 abnormally dry, 10-20 moderate, 5-10 severe, below 5 extreme).
* VCI, Vegetation Condition Index (Kogan 1995): (NDVI - NDVImin) / (NDVImax - NDVImin) x 100,
  with min and max over the yearly medians of the same period. Kogan drought classes:
  40 and above none, 30-40 mild, 20-30 moderate, 10-20 severe, below 10 extreme.
* TCI, Temperature Condition Index (Kogan 1995) from Landsat surface temperature:
  (LSTmax - LST) / (LSTmax - LSTmin) x 100.  VHI = 0.5 VCI + 0.5 TCI, same classes as VCI.
* Root-zone water (FAO-56): water stress coefficient Ks from the irrigation water balance
  (1 = no stress); levels 1 / 0.75-1 / 0.5-0.75 / 0.25-0.5 / below 0.25.
"""
from __future__ import annotations

from statistics import median
from typing import Any, Dict, List, Optional

LEVEL_CLASSES = ["No Stress", "Low Stress", "Moderate Stress", "High Stress", "Severe Stress"]
MIN_BASELINE_YEARS = 3
MIN_BASELINE_IMAGES = 8


def percentile_rank(value: float, sample: List[float]) -> float:
    """Percent of the sample below value (ties count half)."""
    below = sum(1 for v in sample if v < value)
    equal = sum(1 for v in sample if v == value)
    return round(100.0 * (below + 0.5 * equal) / len(sample), 1)


def usdm_level(percentile: float) -> int:
    if percentile >= 30:
        return 0
    if percentile >= 20:
        return 1
    if percentile >= 10:
        return 2
    if percentile >= 5:
        return 3
    return 4


def kogan_level(index: float) -> int:
    if index >= 40:
        return 0
    if index >= 30:
        return 1
    if index >= 20:
        return 2
    if index >= 10:
        return 3
    return 4


def ks_level(ks: float) -> int:
    if ks >= 0.999:
        return 0
    if ks >= 0.75:
        return 1
    if ks >= 0.5:
        return 2
    if ks >= 0.25:
        return 3
    return 4


def yearly_medians(by_year: Dict[int, List[Dict[str, Any]]], key: str) -> Dict[int, float]:
    out = {}
    for year, rows in by_year.items():
        values = [r[key] for r in rows if r.get(key) is not None and not r.get("outlier")]
        if values:
            out[int(year)] = median(values)
    return out


def ndmi_component(current: Optional[float], by_year: Dict[int, List[Dict[str, Any]]]) -> Dict[str, Any]:
    sample = [r["NDMI"] for rows in by_year.values() for r in rows if r.get("NDMI") is not None and not r.get("outlier")]
    years = sorted(int(y) for y, rows in by_year.items() if rows)
    comp: Dict[str, Any] = {
        "key": "ndmi_percentile",
        "name": "Leaf water (NDMI) compared with past years",
        "value": round(current, 3) if current is not None else None,
        "baseline_years": years,
        "baseline_images": len(sample),
    }
    if current is None or len(years) < MIN_BASELINE_YEARS or len(sample) < MIN_BASELINE_IMAGES:
        return {**comp, "available": False, "reason": f"Needs at least {MIN_BASELINE_YEARS} past years with clear images (found {len(years)} years, {len(sample)} images)."}
    pct = percentile_rank(current, sample)
    level = usdm_level(pct)
    return {**comp, "available": True, "percentile": pct, "baseline_median": round(median(sample), 3), "level": level,
            "class": LEVEL_CLASSES[level], "text": f"Higher than {pct:.0f}% of past same-period images of this field."}


def vci_component(current: Optional[float], by_year: Dict[int, List[Dict[str, Any]]]) -> Dict[str, Any]:
    medians = yearly_medians(by_year, "NDVI")
    comp: Dict[str, Any] = {"key": "vci", "name": "Vegetation Condition Index (VCI)", "value": None, "baseline_years": sorted(medians)}
    if current is None or len(medians) < MIN_BASELINE_YEARS:
        return {**comp, "available": False, "reason": f"Needs at least {MIN_BASELINE_YEARS} past years (found {len(medians)})."}
    lo, hi = min(medians.values()), max(medians.values())
    if hi - lo < 0.05:
        return {**comp, "available": False, "reason": "Past years are too similar to give a meaningful range."}
    vci = max(0.0, min(100.0, (current - lo) / (hi - lo) * 100.0))
    level = kogan_level(vci)
    return {**comp, "available": True, "value": round(vci, 1), "ndvi": round(current, 3), "ndvi_min": round(lo, 3), "ndvi_max": round(hi, 3),
            "level": level, "class": LEVEL_CLASSES[level],
            "text": f"Green cover is at {vci:.0f}% of this field's range for this time of year (worst year 0%, best year 100%)."}


def tci_component(current_lst: Optional[float], by_year: Dict[int, List[Dict[str, Any]]], lst_date: Optional[str]) -> Dict[str, Any]:
    medians = yearly_medians(by_year, "LST")
    comp: Dict[str, Any] = {"key": "tci", "name": "Temperature Condition Index (TCI, Landsat)", "value": None, "baseline_years": sorted(medians), "lst_date": lst_date}
    if current_lst is None:
        return {**comp, "available": False, "reason": "No recent clear Landsat image (within 16 days)."}
    if len(medians) < MIN_BASELINE_YEARS:
        return {**comp, "available": False, "reason": f"Needs at least {MIN_BASELINE_YEARS} past years of Landsat images (found {len(medians)})."}
    lo, hi = min(medians.values()), max(medians.values())
    if hi - lo < 1.0:
        return {**comp, "available": False, "reason": "Past years are too similar to give a meaningful range."}
    tci = max(0.0, min(100.0, (hi - current_lst) / (hi - lo) * 100.0))
    level = kogan_level(tci)
    return {**comp, "available": True, "value": round(tci, 1), "lst_c": round(current_lst, 1), "lst_min_c": round(lo, 1), "lst_max_c": round(hi, 1),
            "level": level, "class": LEVEL_CLASSES[level], "text": f"Surface temperature {current_lst:.1f} °C on {lst_date} (past years {lo:.1f}-{hi:.1f} °C)."}


def vhi_component(vci: Dict[str, Any], tci: Dict[str, Any]) -> Dict[str, Any]:
    comp: Dict[str, Any] = {"key": "vhi", "name": "Vegetation Health Index (VHI = 0.5 VCI + 0.5 TCI)", "value": None}
    if not (vci.get("available") and tci.get("available")):
        return {**comp, "available": False, "reason": "Needs both VCI and TCI."}
    vhi = 0.5 * vci["value"] + 0.5 * tci["value"]
    level = kogan_level(vhi)
    return {**comp, "available": True, "value": round(vhi, 1), "level": level, "class": LEVEL_CLASSES[level]}


def root_zone_component(balance: Optional[Dict[str, Any]], missing: Optional[List[str]] = None) -> Dict[str, Any]:
    comp: Dict[str, Any] = {"key": "root_zone", "name": "Root-zone soil water (FAO-56 water balance)", "value": None}
    if not balance:
        need = ", ".join(missing) if missing else "the last irrigation date"
        return {**comp, "available": False, "reason": f"Needs {need}."}
    level = ks_level(balance["ks"])
    return {**comp, "available": True, "value": balance["depletion_pct_of_taw"], "ks": balance["ks"], "depletion_mm": balance["depletion_mm"],
            "raw_mm": balance["raw_mm"], "taw_mm": balance["taw_mm"], "level": level, "class": LEVEL_CLASSES[level],
            "text": f"{balance['depletion_mm']:.0f} mm used of {balance['taw_mm']} mm available; stress starts after {balance['raw_mm']} mm."}


def overall_level(components: List[Dict[str, Any]]) -> tuple[Optional[int], str]:
    """Root-zone water decides when known (it is the direct measure); otherwise the satellite indicators are averaged."""
    by_key = {c["key"]: c for c in components if c.get("available")}
    if "root_zone" in by_key:
        return by_key["root_zone"]["level"], "root_zone"
    satellite = [by_key[k]["level"] for k in ("ndmi_percentile",) if k in by_key]
    if "vhi" in by_key:
        satellite.append(by_key["vhi"]["level"])
    elif "vci" in by_key:
        satellite.append(by_key["vci"]["level"])
    if not satellite:
        return None, "none"
    mean = sum(satellite) / len(satellite)
    return int(mean + 0.5), "satellite"
