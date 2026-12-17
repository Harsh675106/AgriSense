"""Crop growth stage.

A crop with a stage schedule (confirmed by the farmer, or the best estimate, whose basis travels with the result)
and a sowing date (the farmer's, or the satellite green-up):
  stage = typical Punjab stage schedule (crop_calendar.py) at the temperature-adjusted days since
  sowing (thermal_time.py), plus the FAO-56 stage used for irrigation. The satellite crop cycle
  is used as a cross-check (a crop cannot be flowering while its canopy is still emerging, and a
  collapse of green cover after the peak means harvest).
Unknown crop: a crop-neutral stage from the satellite crop cycle only.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, Optional

from app.services.crop.crop_calendar import agronomic_stage, crop_params, fao_stage_and_kc
from app.services.crop.thermal_time import thermal_days_since
from app.services.open_meteo_client import WeatherDataError

logger = logging.getLogger("agrisense.growth_stage")

CYCLE_STAGE_TEXT = {
    "emerging": "Emergence / early growth",
    "growing": "Vegetative growth",
    "peak": "Peak canopy",
    "declining": "Senescence / ripening",
    "past_peak": "Past peak canopy",
    "possibly_harvested": "Possibly harvested (to be confirmed)",
    "harvested": "Harvested / fallow",
    "no_crop": "No crop",
    "water": "Open water",
    "continuous_canopy": "Long-duration canopy",
    "insufficient_data": "Not determinable",
}


def crop_schedule(params: Dict[str, Any]) -> Dict[str, Any]:
    """Typical Punjab stage schedule (PAU) and FAO-56 stage lengths in days after sowing, for timelines."""
    duration = params["duration_days"]
    stages = params["stages"]
    critical = set(params.get("critical_stages", []))
    pau = [
        {"name": name, "start_day": start, "end_day": stages[i + 1][0] if i + 1 < len(stages) else duration,
         "critical": name in critical}
        for i, (start, name) in enumerate(stages)
        if start < duration
    ]
    fao, day = [], 0
    for name, length in zip(("Initial", "Crop development", "Mid-season", "Late season"), params["fao_stages"]):
        fao.append({"name": name, "start_day": day, "end_day": day + length})
        day += length
    return {"duration_days": duration, "stages": pau, "fao_stages": fao,
            "source": "Typical Punjab schedule (PAU Package of Practices); FAO-56 Table 11 stage lengths"}


def ndvi_cycle_stage(cycle_result: Dict[str, Any]) -> Dict[str, Any]:
    status = cycle_result.get("status")
    current = cycle_result.get("current") or {}
    stage = CYCLE_STAGE_TEXT.get(status, "Not determinable")
    if status == "growing" and current.get("age_days") is not None and current["age_days"] <= 30:
        stage = "Emergence / early growth"
    evidence = [cycle_result.get("status_text", "")]
    if current.get("age_days") is not None:
        evidence.append(f"Green-up started about {current['age_days']} days before the latest image ({cycle_result.get('latest_date')}).")
    return {
        "stage": stage,
        "fao_stage": None,
        "method": "satellite_crop_cycle",
        "method_text": "From the satellite green-cover curve only (crop type not confirmed).",
        "evidence": [e for e in evidence if e],
        "warnings": [],
    }


async def detect_growth_stage(
    *,
    crop: Optional[str],
    crop_basis: Optional[str],
    sowing_date: Optional[str],
    sowing_basis: Optional[str],
    cycle_result: Dict[str, Any],
    latitude: float,
    longitude: float,
    today: date,
) -> Dict[str, Any]:
    params = crop_params(crop)
    status = cycle_result.get("status")
    if params is None or not sowing_date:
        result = ndvi_cycle_stage(cycle_result)
        result.update(sowing_date=sowing_date, sowing_date_basis=sowing_basis, days_since_sowing=None, crop=crop)
        if params is None and crop:
            result["evidence"].append(f"No stage schedule for '{crop}'; stage taken from the green-cover curve.")
        return result

    sowing = date.fromisoformat(sowing_date)
    days = (today - sowing).days
    reference = params.get("date_reference", "sowing")
    evidence = []
    warnings = []
    thermal: Dict[str, Any] = {}
    try:
        thermal = await thermal_days_since(latitude, longitude, sowing, today, params["gdd_base_c"], params["gdd_cap_c"])
        adjusted = thermal["adjusted_days"]
        if abs(thermal["ratio"] - 1.0) >= 0.03:
            warmer = "warmer" if thermal["ratio"] > 1 else "cooler"
            evidence.append(
                f"This season has been {warmer} than normal ({thermal['gdd']:.0f} vs {thermal['gdd_normal']:.0f} growing degree days, base {params['gdd_base_c']:g} °C), "
                f"so {days} calendar days count as about {adjusted:.0f} days of crop development."
            )
        else:
            evidence.append(f"Temperatures since {reference} have been close to normal ({thermal['gdd']:.0f} vs {thermal['gdd_normal']:.0f} growing degree days).")
        method = "crop_calendar_gdd"
    except WeatherDataError as exc:
        adjusted = float(days)
        logger.warning("Temperature adjustment unavailable: %s", exc)
        warnings.append("Temperature adjustment unavailable; stage uses calendar days.")
        method = "crop_calendar_days"

    stage, upcoming = agronomic_stage(params, adjusted)
    fao_stage, kc = fao_stage_and_kc(params, adjusted)
    evidence.insert(0, f"{days} days since {reference} on {sowing_date} ({'your date' if sowing_basis == 'farmer' else 'estimated from satellite green-up, about ±10 days'}).")

    # Cross-checks with the satellite crop cycle
    mid_start = params["fao_stages"][0] + params["fao_stages"][1]
    current = cycle_result.get("current") or {}
    latest_ndvi = cycle_result.get("latest_smoothed_ndvi")
    if status == "harvested":
        harvest = (cycle_result.get("previous") or {}).get("harvest_date")
        if harvest and date.fromisoformat(harvest) > sowing:
            stage, upcoming, fao_stage = "Harvested", None, "After harvest"
            evidence.append(f"Satellite shows the crop was harvested around {harvest}.")
        elif days > 30:
            warnings.append("Satellite shows no green crop on the field yet. Check crop establishment or the sowing date.")
    elif status == "growing" and adjusted >= mid_start + 10 and latest_ndvi is not None and latest_ndvi < 0.5:
        warnings.append(
            f"Satellite shows the canopy still developing (NDVI {latest_ndvi:.2f}), later than expected for {crop.lower()} "
            f"{days} days after {reference}. The crop may be late or the date may be off."
        )
    elif status == "declining" and adjusted < mid_start:
        warnings.append("Green cover is falling although the crop should still be developing. Check the field for stress, pests or damage.")
    if adjusted > params["duration_days"] and status not in ("harvested",):
        warnings.append(f"More than the typical {params['duration_days']} days have passed; the crop should be at or past harvest.")

    critical = stage in params.get("critical_stages", [])
    return {
        "schedule": crop_schedule(params),
        "stage": stage,
        "fao_stage": fao_stage,
        "crop": crop,
        "crop_basis": crop_basis,
        "method": method,
        "method_text": (
            "Typical Punjab stage schedule (PAU Package of Practices) at temperature-adjusted days since "
            f"{reference}; FAO-56 stage for water use."
        ),
        "sowing_date": sowing_date,
        "sowing_date_basis": sowing_basis,
        "date_reference": reference,
        "days_since_sowing": days,
        "adjusted_days": round(adjusted, 1),
        "thermal_time": thermal or None,
        "kc": round(kc, 2),
        "critical_stage": critical,
        "next_stage": {"name": upcoming[0], "in_days": max(0, round(upcoming[1]))} if upcoming else None,
        "evidence": evidence,
        "warnings": warnings,
        "cycle_status": status,
        "cycle_age_days": current.get("age_days"),
    }
