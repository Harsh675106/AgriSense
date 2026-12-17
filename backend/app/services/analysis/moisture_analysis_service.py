"""Crop water stress and irrigation for a field.

Water stress is assessed only while a crop canopy is on the field. Satellite indicators are
compared with the same field in the same period of earlier years (crop_water_stress.py); when
the farmer has entered the last irrigation, the FAO-56 root-zone water balance decides.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.agricultural_intelligence.irrigation_advisory import advisory
from app.services.analysis.field_state import build_field_state
from app.services.gee.field_maps import relative_moisture_map
from app.services.gee.landsat_service import get_landsat_lst_time_series_with_metadata, get_landsat_same_period_history
from app.services.gee.sentinel2_service import get_s2_same_period_history
from app.services.gee.soil_service import get_soil_profile
from app.services.irrigation.irrigation_service import irrigation_advice
from app.services.moisture.crop_water_stress import (
    LEVEL_CLASSES,
    ndmi_component,
    overall_level,
    percentile_rank,
    root_zone_component,
    tci_component,
    vci_component,
    vhi_component,
)

logger = logging.getLogger("agrisense.analysis.moisture")

CANOPY_STATUSES = {"growing", "peak", "declining", "past_peak", "possibly_harvested", "continuous_canopy"}
BASELINE_HALF_WINDOW = 20
LST_MAX_AGE_DAYS = 16
YOUNG_CROP_DAYS = 30
TREND_DAYS = 12


async def _safe(fn, *args, label: str):
    try:
        return await asyncio.to_thread(fn, *args)
    except Exception as exc:  # noqa: BLE001 - a missing input is reported, never replaced
        logger.warning("%s unavailable: %s", label, exc)
        return None


async def compute_irrigation(field: Any, state: Dict[str, Any]) -> Dict[str, Any]:
    soil = await _safe(get_soil_profile, state["analysis_geometry"]["geometry"], label="Soil data")
    latest = state["clean"][-1]
    return await irrigation_advice(
        latitude=field.latitude,
        longitude=field.longitude,
        area_m2=field.area_m2,
        crop=state["crop"],
        crop_basis=state["crop_basis"],
        stage=state["stage"],
        cycle_result=state["cycles"],
        latest_ndvi=latest.get("NDVI"),
        soil=soil,
        last_irrigation_date=state["last_irrigation_date"],
        irrigation_method=state["irrigation_method"],
        today=state["today"],
        sowing_context=state.get("awaiting"),
    )


def _with_farm_info(field: Any, state: Dict[str, Any]) -> Dict[str, Any]:
    last = getattr(field, "last_irrigation_date", None)
    state["last_irrigation_date"] = last.isoformat() if hasattr(last, "isoformat") else (str(last)[:10] if last else None)
    state["irrigation_method"] = getattr(field, "irrigation_method", None)
    return state


class MoistureAnalysisService:
    @classmethod
    async def analyze_field(cls, *, field: Any) -> Dict[str, Any]:
        state = _with_farm_info(field, await build_field_state(field))
        return await cls.build_response(field, state)

    @classmethod
    async def irrigation_only(cls, *, field: Any) -> Dict[str, Any]:
        state = _with_farm_info(field, await build_field_state(field))
        irrigation = await compute_irrigation(field, state)
        irrigation["advisory"] = advisory(irrigation, None, state["today"].isoformat())
        return irrigation

    @classmethod
    async def build_response(cls, field: Any, state: Dict[str, Any]) -> Dict[str, Any]:
        today: date = state["today"]
        cycles = state["cycles"]
        clean = state["clean"]
        latest = clean[-1]
        latest_age = (today - date.fromisoformat(latest["date"])).days
        stage = state["stage"]
        geometry = state["analysis_geometry"]["geometry"]
        base = {
            "field_id": field.field_id,
            "analysisDate": today.isoformat(),
            "latestObservation": latest["date"],
            "crop": state["crop"],
            "cropBasis": state["crop_basis"],
            "growthStage": stage.get("stage"),
            "cycleStatus": cycles.get("status"),
            "indicators": {"ndvi": latest.get("NDVI"), "ndmi": latest.get("NDMI"), "ndwi": latest.get("NDWI")},
        }

        irrigation_task = asyncio.create_task(compute_irrigation(field, state))
        if cycles.get("status") not in CANOPY_STATUSES:
            irrigation = await irrigation_task
            irrigation["advisory"] = advisory(irrigation, {"applicable": False}, today.isoformat())
            awaiting = state.get("awaiting") or {}
            if cycles.get("status") == "emerging":
                status_text = ("The new crop is just coming up: there is too little leaf cover yet to read water stress from space. "
                               "The irrigation advice below follows the crop's water needs.")
            elif awaiting.get("in_sowing_period"):
                status_text = (f"{awaiting.get('headline', '')} Water stress is read from the crop's leaves, so it starts once the crop shows. "
                               "See the sowing-time irrigation advice below.").strip()
            else:
                status_text = f"No crop canopy on the field, so crop water stress does not apply. {cycles.get('status_text', '')}".strip()
            return {
                **base,
                "applicable": False,
                "status": "not_applicable",
                "status_text": status_text,
                "stressLevel": "Not applicable",
                "stressLevelIndex": None,
                "components": [],
                "confidence": {"level": None, "reasons": []},
                "stressMap": {"type": "FeatureCollection", "features": [], "image_date": latest["date"]},
                "stressTimeSeries": [],
                "trend": {"direction": "undetermined", "text": "No crop canopy."},
                "awaitingCrop": state.get("awaiting"),
                "irrigation": irrigation,
                "dataQuality": None,
                "processing": {"status": "not_applicable", "quality_checks": [cycles.get("status_text", "")]},
            }

        # Inputs that depend on the latest image date, fetched together
        lst_window_start = (date.fromisoformat(latest["date"]) - timedelta(days=LST_MAX_AGE_DAYS)).isoformat()
        s2_history, lst_recent, stress_map = await asyncio.gather(
            _safe(get_s2_same_period_history, geometry, latest["date"], BASELINE_HALF_WINDOW, label="Sentinel-2 history"),
            _safe(get_landsat_lst_time_series_with_metadata, geometry, lst_window_start, (today + timedelta(days=1)).isoformat(), label="Landsat LST"),
            asyncio.to_thread(relative_moisture_map, state["geometry"], latest["date"]),
        )
        lst_obs = (lst_recent or {}).get("observations") or []
        current_lst = lst_obs[-1] if lst_obs else None
        lst_history = None
        if current_lst:
            lst_history = await _safe(get_landsat_same_period_history, geometry, current_lst["date"], BASELINE_HALF_WINDOW, label="Landsat history")
        irrigation = await irrigation_task

        by_year = (s2_history or {}).get("by_year") or {}
        ndmi = ndmi_component(latest.get("NDMI"), by_year)
        vci = vci_component(latest.get("NDVI"), by_year)
        tci = tci_component(current_lst["LST"] if current_lst else None, (lst_history or {}).get("by_year") or {}, current_lst["date"] if current_lst else None)
        vhi = vhi_component(vci, tci)
        root = root_zone_component(irrigation.get("water_balance"), irrigation.get("inputs_missing"))
        if s2_history is None:
            for comp in (ndmi, vci):
                comp["available"], comp["reason"] = False, "Past Sentinel-2 images could not be loaded."
        components = [ndmi, vci, tci, vhi, root]
        level, decided_by = overall_level(components)

        current_cycle = cycles.get("current") or {}
        age = current_cycle.get("age_days")
        young = age is not None and age < YOUNG_CROP_DAYS
        notes: List[str] = []
        if young and decided_by == "satellite":
            notes.append(f"The crop is young (about {age} days of growth). Differences from past years mainly reflect sowing date and establishment, not water shortage.")
        if decided_by == "satellite":
            notes.append("Satellite indicators compare this field with its own past years; they assume similar crops were grown in the same season.")
        if decided_by == "root_zone":
            sat_levels = [c["level"] for c in (ndmi, vhi if vhi.get("available") else vci) if c.get("available")]
            if sat_levels and max(sat_levels) - level >= 2:
                notes.append("The crop canopy looks weaker than in past years although the soil water balance is fine. This can come from earlier water shortage, nutrients, pests or later sowing.")

        reasons: List[str] = []
        if decided_by == "root_zone":
            conf = "Medium"
            reasons.append("Based on your last irrigation date and the FAO-56 soil water balance.")
            reasons.append("Soil water-holding capacity comes from a regional soil map (250 m), and the balance assumes your last irrigation filled the root zone.")
        elif decided_by == "satellite":
            years = len(ndmi.get("baseline_years") or [])
            conf = "Medium" if (not young and latest_age <= 10 and years >= 4) else "Low"
            reasons.append(f"Based on satellite indicators compared with {years} past years.")
            reasons.append("Enter your last irrigation date for a soil water balance.")
        else:
            conf = None
            reasons.append("Not enough past images or farm details to assess water stress.")
        if latest_age > 10:
            reasons.append(f"Latest clear image is {latest_age} days old.")
        if young:
            reasons.append("Young crop.")

        # Trend: NDMI percentile of recent images in the same baseline window
        sample = [r["NDMI"] for rows in by_year.values() for r in rows if r.get("NDMI") is not None and not r.get("outlier")]
        # Only images close to the baseline's centre date are comparable with it (the crop changes fast).
        recent = [o for o in clean if 0 <= (date.fromisoformat(latest["date"]) - date.fromisoformat(o["date"])).days <= TREND_DAYS
                  and (not current_cycle.get("greenup_start_date") or o["date"] >= current_cycle["greenup_start_date"])]
        series: List[Dict[str, Any]] = []
        cycle_start = current_cycle.get("greenup_start_date") or current_cycle.get("first_green_date")
        for o in clean:
            if cycle_start and o["date"] < cycle_start:
                continue
            row = {"date": o["date"], "NDVI": o.get("NDVI"), "NDMI": o.get("NDMI")}
            if ndmi.get("available") and o in recent:
                row["ndmi_percentile"] = percentile_rank(o["NDMI"], sample)
            series.append(row)
        ranked = [r for r in series if r.get("ndmi_percentile") is not None]
        if young:
            trend = {"direction": "undetermined", "text": "Not shown for a young crop: changes now mostly reflect crop growth."}
        elif len(ranked) >= 2 and (date.fromisoformat(ranked[-1]["date"]) - date.fromisoformat(ranked[0]["date"])).days >= 5:
            change = ranked[-1]["ndmi_percentile"] - ranked[0]["ndmi_percentile"]
            direction = "improving" if change >= 15 else ("worsening" if change <= -15 else "stable")
            trend = {"direction": direction, "change_percentile_points": round(change, 1),
                     "text": f"Leaf water relative to past years went from the {ranked[0]['ndmi_percentile']:.0f}th to the {ranked[-1]['ndmi_percentile']:.0f}th percentile between {ranked[0]['date']} and {ranked[-1]['date']}."}
        else:
            trend = {"direction": "undetermined", "text": "Not enough recent clear images to show a trend."}

        indicators = dict(base["indicators"])
        if vci.get("available"):
            indicators["vci"] = vci["value"]
        if tci.get("available"):
            indicators["tci"], indicators["lst"] = tci["value"], tci["lst_c"]
        elif current_lst:
            indicators["lst"] = current_lst["LST"]
        if vhi.get("available"):
            indicators["vhi"] = vhi["value"]
        s1_obs = state["s1"].get("observations") or []
        if s1_obs:
            indicators["sar_vv"], indicators["sar_vh"], indicators["sar_date"] = s1_obs[-1]["VV"], s1_obs[-1]["VH"], s1_obs[-1]["date"]

        stress_class = LEVEL_CLASSES[level] if level is not None else "Insufficient Data"
        baseline_band = None
        if ndmi.get("available"):
            sorted_sample = sorted(sample)
            baseline_band = {
                "ndmi_p25": round(sorted_sample[int(0.25 * (len(sorted_sample) - 1))], 3),
                "ndmi_median": ndmi["baseline_median"],
                "ndmi_p75": round(sorted_sample[int(0.75 * (len(sorted_sample) - 1))], 3),
                "years": ndmi["baseline_years"],
                "window_days": BASELINE_HALF_WINDOW,
            }
        irrigation["advisory"] = advisory(irrigation, {"applicable": True, "stressLevelIndex": level, "decidedBy": decided_by,
                                                       "stressLevel": stress_class, "components": components,
                                                       "confidence": {"level": conf}}, today.isoformat())
        print(f"[Moisture analysis] {field.field_id}: {stress_class} (decided by {decided_by}, confidence {conf}) irrigation={irrigation.get('status')}", flush=True)
        return {
            **base,
            "applicable": True,
            "status": "assessed" if level is not None else "insufficient_data",
            "status_text": f"{stress_class}." if level is not None else "Water stress could not be assessed.",
            "stressLevel": stress_class,
            "stressLevelIndex": level,
            "decidedBy": decided_by,
            "components": components,
            "confidence": {"level": conf, "reasons": reasons},
            "notes": notes,
            "indicators": indicators,
            "stressMap": stress_map,
            "stressTimeSeries": series,
            "baselineBand": baseline_band,
            "trend": trend,
            "irrigation": irrigation,
            "dataQuality": "Good" if latest_age <= 10 else ("Moderate" if latest_age <= 20 else "Poor"),
            "dataSources": {
                "sentinel2_observations": len(clean),
                "sentinel2_history_years": len(by_year),
                "landsat_recent": len(lst_obs),
                "sentinel1_observations": len(s1_obs),
            },
            "processing": {
                "status": "completed",
                "quality_checks": [
                    f"Latest clear Sentinel-2 image: {latest['date']}",
                    f"Baseline: same ±{BASELINE_HALF_WINDOW}-day period in {len(by_year)} earlier years",
                    f"Landsat surface temperature: {current_lst['date']}" if current_lst else "No clear Landsat image in the last 16 days",
                    state["analysis_geometry"]["note"],
                ],
            },
        }
