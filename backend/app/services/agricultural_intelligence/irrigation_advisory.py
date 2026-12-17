"""Irrigation decision support: one of six categories from the water-stress and FAO-56 irrigation results.

Categories (most urgent first):
  irrigation_may_be_required   root-zone balance (farmer's last irrigation + FAO-56) says the refill point is reached or near
  rainfall_expected_reassess   water may be needed soon, but meaningful rain is forecast first
  field_inspection             satellite shows high stress that the soil water balance does not explain, or cannot check
  possible_water_stress        satellite shows moderate stress; no soil water balance available
  monitor                      nothing urgent, but inputs are missing or the crop is ponded / just sown
  no_immediate_irrigation      soil water balance (or no crop) says no irrigation is needed now

Two things are kept apart: vegetation stress (satellite: leaf water and green cover compared with past years) and
root-zone soil water (FAO-56 balance from weather, soil map and the farmer's last irrigation). An amount in mm is
only given when it comes from the soil water balance, never from NDVI / NDMI alone.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

LABELS = {
    "irrigation_may_be_required": "Irrigation may be required",
    "rainfall_expected_reassess": "Rainfall expected: reassess",
    "field_inspection": "Field inspection recommended",
    "possible_water_stress": "Possible water stress",
    "monitor": "Monitor",
    "no_immediate_irrigation": "No immediate irrigation indication",
}
LEVEL_NAMES = ["No stress", "Low stress", "Moderate stress", "High stress", "Severe stress"]
RAIN_MEANINGFUL_MM = 10.0     # forecast rain in the next 3 days worth waiting for
RAIN_WINDOW_DAYS = 3


def _rain_soon(irrigation: Dict[str, Any], today: Optional[str]) -> Optional[Dict[str, Any]]:
    days = [d for d in (irrigation.get("daily") or []) if d.get("forecast") and (today is None or d["date"] >= today)][:RAIN_WINDOW_DAYS]
    if not days:
        return None
    total = sum((d.get("rain_mm") or 0) for d in days)
    probs = [d.get("rain_probability_pct") for d in days if d.get("rain_probability_pct") is not None]
    return {"rain_mm": round(total, 1), "days": len(days), "max_probability_pct": max(probs) if probs else None,
            "from": days[0]["date"], "to": days[-1]["date"]}


def satellite_level(stress: Optional[Dict[str, Any]]) -> Optional[int]:
    """Vegetation stress from the satellite components only (the same averaging as crop_water_stress.overall_level)."""
    by_key = {c.get("key"): c for c in (stress or {}).get("components") or [] if c.get("available")}
    levels = [by_key["ndmi_percentile"]["level"]] if "ndmi_percentile" in by_key else []
    if "vhi" in by_key:
        levels.append(by_key["vhi"]["level"])
    elif "vci" in by_key:
        levels.append(by_key["vci"]["level"])
    return int(sum(levels) / len(levels) + 0.5) if levels else None


def advisory(irrigation: Dict[str, Any], stress: Optional[Dict[str, Any]] = None, today: Optional[str] = None) -> Dict[str, Any]:
    irrigation = irrigation or {}
    status = irrigation.get("status")
    level = satellite_level(stress)
    decided_by = (stress or {}).get("decidedBy")
    applicable = (stress or {}).get("applicable")
    balance = irrigation.get("water_balance")
    rec = irrigation.get("recommendation") or {}
    rain = _rain_soon(irrigation, today)
    rain_coming = bool(rain and rain["rain_mm"] >= RAIN_MEANINGFUL_MM and (rain["max_probability_pct"] is None or rain["max_probability_pct"] >= 50))
    reasons: List[str] = []

    vegetation = {
        "assessed": level is not None and applicable is not False,
        "level_index": level, "level": LEVEL_NAMES[level] if level is not None else None,
        "decided_by": decided_by, "confidence": ((stress or {}).get("confidence") or {}).get("level"),
        "basis": "Satellite: leaf water (NDMI) and green cover (VCI/VHI) compared with this field's past years",
        "label": "Satellite detected",
    }
    if stress is None:
        vegetation["note"] = "Not part of this quick irrigation update; run the full water analysis."
    elif applicable is False:
        vegetation["note"] = "Too little or no crop canopy to assess from space."
    root_zone = {
        "available": balance is not None,
        "depletion_mm": (balance or {}).get("depletion_mm"), "raw_mm": (balance or {}).get("raw_mm"),
        "taw_mm": (balance or {}).get("taw_mm"), "ks": (balance or {}).get("ks"), "as_of": (balance or {}).get("as_of"),
        "basis": "FAO-56 soil water balance from your last irrigation date, Open-Meteo weather and a 250 m soil map",
        "label": "Estimated",
        "note": None if balance else "Needs your last irrigation date (and a known crop and sowing date).",
    }

    amount = None
    if status in ("irrigate_now", "irrigate_soon") and rec.get("net_mm"):
        amount = {"net_mm": rec.get("net_mm"), "gross_mm": rec.get("gross_mm"), "litres": rec.get("litres"),
                  "method": rec.get("method"), "label": "Estimated",
                  "basis": "FAO-56 root-zone depletion (not from satellite indices)"}

    if status in ("irrigate_now", "irrigate_soon") and (status == "irrigate_now" or (rec.get("in_days") or 99) <= 2):
        if rain_coming and status != "irrigate_now":
            category = "rainfall_expected_reassess"
            reasons.append(f"{rain['rain_mm']:.0f} mm of rain is forecast {rain['from']} to {rain['to']}: check the soil after the rain before irrigating.")
        else:
            category = "irrigation_may_be_required"
        reasons.append(irrigation.get("headline", ""))
    elif status == "irrigate_soon":
        category = "rainfall_expected_reassess" if rain_coming else "monitor"
        reasons.append(irrigation.get("headline", ""))
    elif status == "not_needed":
        if level is not None and level >= 3:
            category = "field_inspection"
            reasons.append("The soil still holds enough water, but the crop looks stressed: check for pests, disease, nutrients or an "
                           "irrigation that did not reach the whole field.")
        else:
            category = "no_immediate_irrigation"
        reasons.append(irrigation.get("headline", ""))
    elif status in ("no_crop", "sowing_period"):
        category = "no_immediate_irrigation"
        reasons.append(irrigation.get("headline", ""))
        if status == "sowing_period":
            reasons.append("See the sowing-time advice (pre-sowing irrigation) below.")
    elif status == "paddy_ponding":
        category = "monitor"
        reasons.append(irrigation.get("headline", ""))
    else:
        # water_use_only / not_available: no soil water balance
        if level is not None and level >= 3:
            category = "field_inspection"
            reasons.append("The crop shows high water stress. Check the soil moisture in the field before deciding to irrigate.")
        elif level is not None and level == 2:
            category = "possible_water_stress"
            reasons.append("The crop shows some water stress compared with earlier years.")
        else:
            category = "monitor"
        if rain_coming:
            reasons.append(f"{rain['rain_mm']:.0f} mm of rain is forecast in the next {rain['days']} days.")
        if status == "not_available":
            reasons.append(irrigation.get("headline", ""))
        else:
            reasons.append("Add your last irrigation date to get the exact irrigation date and amount.")

    return {
        "category": category, "label": LABELS[category],
        "reasons": [r for r in reasons if r],
        "vegetation_stress": vegetation, "root_zone": root_zone, "amount": amount,
        "rain_outlook": {**rain, "label": "Forecast"} if rain else None,
        "irrigation_status": status,
        "note": "Advice only: check the field before acting.",
    }
