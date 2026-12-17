"""Crop analysis response: current crop, its cycle, previous crop, growth stage and evidence.

Everything shown carries its basis (farmer_confirmed, satellite_and_statistics or
district_statistics) and nothing is filled in when it cannot be determined.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any, Dict, List, Optional

from app.services.analysis.bhoonidhi_service import BhoonidhiService
from app.services.analysis.district_crop_prior_service import DistrictCropPriorService
from app.services.agricultural_intelligence import field_insights
from app.services.analysis.field_state import build_field_state
from app.services.gee.field_maps import canopy_map
from app.services.irrigation.irrigation_service import canopy_cover

logger = logging.getLogger("agrisense.analysis.crop")

INDEX_KEYS = ("NDVI", "EVI", "NDMI", "NDWI", "SAVI", "GNDVI", "NDRE", "BSI")


def _data_quality(clean_count: int, latest_age_days: int) -> str:
    if clean_count >= 20 and latest_age_days <= 10:
        return "Good"
    if clean_count >= 8 and latest_age_days <= 20:
        return "Moderate"
    return "Poor"


def _cycle_summary(cycle: Optional[Dict[str, Any]], crop: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not cycle:
        return None
    keys = ("greenup_start_date", "emergence_date", "emergence_uncertainty_days", "peak_date", "peak_ndvi",
            "max_observed_ndvi", "harvest_date", "harvest_uncertainty_days", "length_days", "season", "season_basis",
            "ongoing", "began_before_window", "age_days", "first_green_date", "last_green_date")
    out = {k: cycle.get(k) for k in keys if k in cycle}
    if crop:
        out["crop"] = {k: crop.get(k) for k in ("label", "probability", "basis", "basis_text", "notes", "status", "evidence", "alternatives")}
    return out


def _cycle_timeline(cycles: Dict[str, Any], current_crop: Optional[Dict[str, Any]], previous_crop: Optional[Dict[str, Any]]) -> list:
    """Every crop cycle in the window, oldest first, for the chart bands and crop history."""
    current, previous = cycles.get("current"), cycles.get("previous")
    out = []
    for cycle in cycles.get("cycles", []):
        role = "current" if cycle is current else "previous" if cycle is previous else "earlier"
        crop = current_crop if role == "current" else previous_crop if role == "previous" else None
        out.append({
            "role": role,
            "start": cycle.get("greenup_start_date") or cycle.get("first_green_date"),
            "end": cycle.get("harvest_date"),
            "last_green_date": cycle.get("last_green_date"),
            "began_before_window": bool(cycle.get("began_before_window")),
            "peak_date": cycle.get("peak_date"),
            "peak_ndvi": cycle.get("peak_ndvi"),
            "season": cycle.get("season"),
            "ongoing": bool(cycle.get("ongoing")),
            "crop": (crop or {}).get("label"),
            "probability": (crop or {}).get("probability"),
            "basis": (crop or {}).get("basis"),
        })
    return out


def _crop_prediction(state: Dict[str, Any]) -> Dict[str, Any]:
    cycles = state["cycles"]
    detected = state["detected"]
    confirmation = state["confirmation"]
    status = cycles.get("status")

    if state["crop_basis"] == "farmer_confirmed":
        result = {
            "label": state["crop"],
            "status": "farmer_confirmed",
            "probability": None,
            "basis": "farmer_confirmed",
            "basis_text": "Confirmed by you." + (f" Satellite estimate for comparison: {detected['label']} ({detected['basis_text']})" if detected and detected.get("label") else ""),
            "needs_confirmation": False,
        }
    elif detected:
        result = {
            "label": detected.get("label"),
            "status": detected.get("status"),
            "probability": detected.get("probability"),
            "basis": detected.get("basis"),
            "basis_text": detected.get("basis_text"),
            "needs_confirmation": detected.get("needs_confirmation", True),
            "alternatives": detected.get("alternatives", []),
            "notes": detected.get("notes", []),
            "statistics": detected.get("statistics"),
            "low_canopy": detected.get("low_canopy", False),
        }
    else:
        no_crop_text = {
            "harvested": "No crop on the field at present.",
            "no_crop": "No crop canopy was detected.",
            "water": "The field is covered by water.",
            "continuous_canopy": "Long-duration green cover; the crop type could not be determined from the images.",
        }.get(status, "The crop could not be determined.")
        awaiting = state.get("awaiting") or {}
        if awaiting.get("in_sowing_period"):
            no_crop_text = f"{awaiting['headline']} {awaiting.get('visibility_text', '')}".strip()
        result = {
            "label": None,
            "status": "no_crop" if status in ("harvested", "no_crop", "water") else "not_determinable",
            "probability": None,
            "basis": None,
            "basis_text": no_crop_text + (" If you have just sown a crop, tell us the crop and sowing date." if status in ("harvested", "no_crop") else ""),
            "needs_confirmation": status not in ("water",),
        }
        if awaiting.get("expected_crop"):
            result["expected"] = awaiting["expected_crop"]
    result["evidence"] = (detected or {}).get("evidence", [])
    result["season"] = (detected or {}).get("season") or (cycles.get("current") or {}).get("season") or (state.get("awaiting") or {}).get("season")
    result["season_basis"] = (detected or {}).get("season_basis")
    result["district"] = state["district"]
    result["confirmation"] = confirmation
    # kept for older screens that read these keys
    result["confidence"] = result.get("probability")
    result["prior_only"] = result.get("basis") == "district_statistics"
    return result


def _insights(state: Dict[str, Any]) -> Dict[str, Any]:
    """Crop A/B/C split, stage outlook and anomaly checks; a failure here never breaks the crop analysis."""
    out: Dict[str, Any] = {}
    for key, fn in (("crop_identification", field_insights.crop_identification),
                    ("stage_outlook", field_insights.stage_outlook),
                    ("anomalies", field_insights.detect_anomalies)):
        try:
            out[key] = fn(state)
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s failed: %s", key, exc)
            out[key] = {"error": "Not available for this analysis."}
    return out


def _canopy_cover(classification_map: Dict[str, Any], latest: Dict[str, Any], fractional_cover: Optional[float]) -> Dict[str, Any]:
    """Green canopy cover = dense + sparse canopy share of the clear pixels of the map's image (one classification)."""
    stats = (classification_map or {}).get("stats")
    out: Dict[str, Any] = {
        "date": latest["date"],
        "basis": "measured",
        "method": "Share of the field's clear 10 m pixels with NDVI >= 0.2 (dense canopy NDVI >= 0.5 plus sparse canopy 0.2-0.5) "
                  "on the latest clear Sentinel-2 image; cloud, shadow and no-data pixels are excluded.",
        # A different quantity, kept for reference only: sub-pixel fractional vegetation cover from the field-mean NDVI,
        # used for the FAO-56 crop coefficient when the crop is unknown. It is not a share of pixels.
        "fractional_vegetation_cover": {
            "value": fractional_cover,
            "field_mean_ndvi": latest.get("NDVI"),
            "method": "Carlson & Ripley (1997): ((NDVI - 0.15) / (0.90 - 0.15))^2 of the field-mean NDVI (edge excluded)",
        },
    }
    if not stats:
        out.update(value=None, status="not_available", message=(classification_map or {}).get("message") or "The canopy map could not be generated.")
        return out
    if stats.get("status") != "ok":
        out.update(value=None, status=stats.get("status"), message=stats.get("message"), stats=stats)
        return out
    classes = stats["classes"]
    out.update(
        status="ok",
        value=round(stats["green_canopy_pct"] / 100.0, 3),
        green_canopy_pct=stats["green_canopy_pct"],
        dense_pct=classes["dense_canopy"]["pct"],
        sparse_pct=classes["sparse_canopy"]["pct"],
        bare_soil_pct=classes["bare_soil"]["pct"],
        water_pct=classes["water"]["pct"],
        other_pct=classes["other"]["pct"],
        valid_pixels=stats["valid_pixels"],
        total_pixels=stats["total_pixels"],
        field_coverage_pct=stats["field_coverage_pct"],
        image_date=stats["image_date"],
        stats=stats,
    )
    return out


class CropAnalysisService:
    @classmethod
    async def analyze_field(cls, *, field: Any) -> Dict[str, Any]:
        state = await build_field_state(field)
        return await cls.build_response(field, state)

    @classmethod
    async def build_response(cls, field: Any, state: Dict[str, Any]) -> Dict[str, Any]:
        today = state["today"]
        observations = state["observations"]
        clean = state["clean"]
        cycles = state["cycles"]
        latest = clean[-1]
        latest_age = (today - date.fromisoformat(latest["date"])).days

        async def bhoonidhi():
            if not BhoonidhiService.configured():
                return "not_configured", []
            try:
                return "available", await BhoonidhiService.validate_aoi(state["geometry"], state["window"]["start_date"], state["window"]["end_date"])
            except Exception as exc:  # noqa: BLE001
                logger.warning("Bhoonidhi error: %s", exc)
                return "unavailable", []

        (bhoonidhi_status, bhoonidhi_products), classification_map = await asyncio.gather(
            bhoonidhi(),
            asyncio.to_thread(canopy_map, state["geometry"], latest["date"]),
        )

        smoothed = cycles.get("smoothed", {})
        time_series = [
            {
                "date": o["date"],
                **{k: o.get(k) for k in INDEX_KEYS},
                "smoothed_ndvi": smoothed.get(o["date"]),
                "outlier": bool(o.get("outlier")),
                "outlier_reason": o.get("outlier_reason"),
                "clear_pct": o.get("valid_pct"),
            }
            for o in observations
        ]
        s2_diag = state["s2"].get("sensor_diagnostics", {})
        s1_obs = state["s1"].get("observations", [])
        quality = _data_quality(len(clean), latest_age)
        current = cycles.get("current")

        quality_checks: List[str] = [
            f"Field located in {state['district']} district, Punjab",
            state["analysis_geometry"]["note"],
            f"Sentinel-2: {s2_diag.get('found', 0)} images, {s2_diag.get('accepted', 0)} with at least {s2_diag.get('min_clear_field_pct', 50):.0f}% of the field clear (Cloud Score+ and scene classification masks)",
        ]
        if s2_diag.get("same_day_tiles_merged"):
            quality_checks.append(f"{s2_diag['same_day_tiles_merged']} duplicate same-day tiles merged into one observation each")
        if s2_diag.get("outliers_flagged"):
            quality_checks.append(f"{s2_diag['outliers_flagged']} dates with an isolated drop (likely haze) shown but not used")
        if latest.get("unconfirmed_drop"):
            quality_checks.append("Latest image shows a sudden drop that is not yet confirmed by a later image")
        quality_checks.append(
            f"Sentinel-1 radar: {len(s1_obs)} observations" if s1_obs else "Sentinel-1 radar: not available for this period"
        )
        if bhoonidhi_status == "available":
            quality_checks.append(f"Bhoonidhi (ISRO): {len(bhoonidhi_products)} products found for this field")
        if latest_age > 10:
            quality_checks.append(f"Latest clear image is {latest_age} days old; the field may have changed since")
        if state["confirmation"].get("status") == "stale":
            quality_checks.append(state["confirmation"]["reason"])

        crop_prediction = _crop_prediction(state)
        stage = state["stage"]
        stage_season = crop_prediction.get("season")

        cover = canopy_cover(latest["NDVI"])
        insights = _insights(state)
        print(
            f"[Crop analysis] {field.field_id}: cycle={cycles.get('status')} crop={crop_prediction.get('label')} "
            f"({crop_prediction.get('basis')}, p={crop_prediction.get('probability')}) stage={stage.get('stage')} "
            f"clear dates={len(clean)} latest={latest['date']}",
            flush=True,
        )
        return {
            "field_id": field.field_id,
            "analysisDate": today.isoformat(),
            "latestObservation": latest["date"],
            "cropPrediction": crop_prediction,
            "cropCycle": {
                "status": cycles.get("status"),
                "status_text": cycles.get("status_text"),
                "current": _cycle_summary(current, state["detected"]),
                "previous": _cycle_summary(cycles.get("previous"), state["previous_crop"]),
                "cycle_count": len(cycles.get("cycles", [])),
                "timeline": _cycle_timeline(cycles, crop_prediction if current else None, state["previous_crop"]),
                "days_since_harvest": cycles.get("days_since_harvest"),
                "awaiting": state.get("awaiting"),
            },
            "growthStage": {**stage, "season": stage_season},
            "cropIdentification": insights.get("crop_identification"),
            "stageOutlook": insights.get("stage_outlook"),
            "anomalies": insights.get("anomalies"),
            "indices": {**{k: latest.get(k) for k in INDEX_KEYS}, "date": latest["date"]},
            "canopyCover": _canopy_cover(classification_map, latest, cover),
            "timeSeries": time_series,
            "classificationMap": classification_map,
            "area": {
                "geometry": state["geometry"],
                "district": state["district"],
                "area_hectares": field.area_hectares,
            },
            "dataSources": {
                "crop_statistics": DistrictCropPriorService.data_files(),
                "gee": "ready",
                "bhoonidhi": bhoonidhi_status,
                "sentinel2_observations": len(clean),
                "sentinel1_observations": len(s1_obs),
                "bhoonidhi_products": len(bhoonidhi_products),
                "sensor_diagnostics": {
                    "sentinel2": s2_diag,
                    "sentinel1": state["s1"].get("sensor_diagnostics", {}),
                },
            },
            "availability": {
                "s2_observation_count": len(clean),
                "s1_observation_count": len(s1_obs),
                "bhoonidhi_product_count": len(bhoonidhi_products),
                "data_quality": quality,
                "latest_image_age_days": latest_age,
            },
            "dataQuality": quality,
            "processing": {
                "status": "completed",
                "quality_checks": quality_checks,
                "requested_window": state["window"],
                "analysis_geometry": {k: v for k, v in state["analysis_geometry"].items() if k != "geometry"},
            },
        }
