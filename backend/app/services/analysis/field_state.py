"""Shared first step of every field analysis: satellite data -> crop cycles -> crop -> growth stage.

The crop, moisture and irrigation endpoints all start here, so they always agree on the crop,
its sowing date and its stage. Earth Engine and weather results are cached, so calling this
from several endpoints for the same field is cheap.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.services.analysis.district_crop_prior_service import DistrictCropPriorService
from app.services.analysis.gee_health_service import GEEHealthError, verify_gee_authentication
from app.services.crop.crop_calendar import canonical_crop, crop_params
from app.services.crop.crop_cycle import detect_cycles
from app.services.crop.crop_type import CONFIRMED_PROBABILITY, classify_cycle
from app.services.crop.growth_stage_service import detect_growth_stage
from app.services.crop.punjab_calendar import awaiting_crop_context
from app.services.gee.s2_cleaning import usable
from app.services.gee.sentinel1_service import get_s1_time_series_with_metadata
from app.services.gee.sentinel2_service import get_s2_time_series_with_metadata
from app.utils.field_geometry import analysis_geometry
from app.utils.geometry import wkb_to_geojson

logger = logging.getLogger("agrisense.analysis.field_state")

CROP_WINDOW_DAYS = 240
SUPPORTED_REGION_MESSAGE = "AgriSense currently supports fields in Punjab, India. This field is outside Punjab."


class UnsupportedRegionError(ValueError):
    pass


class InsufficientDataError(RuntimeError):
    pass


def ensure_supported_region(geometry: Dict[str, Any]) -> Dict[str, Any]:
    lookup = DistrictCropPriorService.lookup_district(geometry)
    if not lookup.get("district"):
        raise UnsupportedRegionError(SUPPORTED_REGION_MESSAGE)
    return lookup


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return str(value)[:10]


def _farmer_confirmation(field: Any, cycles: Dict[str, Any], today: date) -> Dict[str, Any]:
    """Is the farmer's confirmed crop / sowing date about the current crop, or an older one?"""
    crop = canonical_crop(getattr(field, "confirmed_crop", None))
    sowing = _iso(getattr(field, "sowing_date", None))
    updated = getattr(field, "farm_info_updated_at", None)
    if not crop and not sowing:
        return {"status": "none"}
    info = {"crop": crop, "sowing_date": sowing}
    current = cycles.get("current")
    previous = cycles.get("previous")
    if sowing:
        sown = date.fromisoformat(sowing)
        if current:
            start = current.get("greenup_start_date") or current.get("first_green_date")
            if sown >= date.fromisoformat(start) - timedelta(days=45):
                return {**info, "status": "valid"}
            return {**info, "status": "stale", "reason": f"Your saved sowing date ({sowing}) is before the current crop started (green-up around {start}); it belongs to an earlier crop."}
        harvest = (previous or {}).get("harvest_date")
        if (today - sown).days <= 60 and (harvest is None or sown > date.fromisoformat(harvest)):
            return {**info, "status": "valid", "note": "Sown recently; the crop is not yet visible from space."}
        return {**info, "status": "stale", "reason": f"Your saved crop (sown {sowing}) appears to have been harvested. Please enter the new crop and its sowing date."}
    # crop without a sowing date: valid if saved during the current crop
    if current and updated is not None:
        start = date.fromisoformat(current.get("greenup_start_date") or current.get("first_green_date"))
        saved = updated.date() if isinstance(updated, datetime) else date.fromisoformat(str(updated)[:10])
        if saved >= start - timedelta(days=30):
            return {**info, "status": "valid"}
    return {**info, "status": "stale", "reason": "Your saved crop was entered before the current crop started."}


async def build_field_state(field: Any, *, today: Optional[date] = None) -> Dict[str, Any]:
    today = today or datetime.now(timezone.utc).date()
    geometry = wkb_to_geojson(field.geometry)
    lookup = ensure_supported_region(geometry)
    district = lookup["district"]
    geom_info = analysis_geometry(geometry)
    start_date = (today - timedelta(days=CROP_WINDOW_DAYS)).isoformat()
    end_date = (today + timedelta(days=1)).isoformat()   # filterDate end is exclusive

    try:
        await asyncio.to_thread(verify_gee_authentication)
    except GEEHealthError as exc:
        raise RuntimeError(str(exc)) from exc

    async def fetch(fn, label):
        try:
            return await asyncio.to_thread(fn, geom_info["geometry"], start_date, end_date)
        except Exception as exc:  # noqa: BLE001 - report the sensor as unavailable, never invent data
            logger.warning("%s fetch failed: %s", label, exc)
            return {"observations": [], "scene_count": 0, "error": str(exc),
                    "sensor_diagnostics": {"sensor": label, "found": 0, "accepted": 0, "rejected": 0, "main_rejection_reasons": [str(exc)]}}

    s2_data, s1_data = await asyncio.gather(
        fetch(get_s2_time_series_with_metadata, "Sentinel-2"),
        fetch(get_s1_time_series_with_metadata, "Sentinel-1"),
    )
    if s2_data.get("error"):
        raise RuntimeError(f"Sentinel-2 data could not be loaded: {s2_data['error']}")
    observations = s2_data["observations"]
    clean = usable(observations)
    if len(clean) < 3:
        raise InsufficientDataError(
            f"Only {len(clean)} clear Sentinel-2 images of this field in the last {CROP_WINDOW_DAYS} days; at least 3 are needed."
        )

    cycles = detect_cycles(clean)
    current = cycles.get("current")
    previous = cycles.get("previous")
    detected = classify_cycle(current, clean, district) if current else None
    previous_crop = classify_cycle(previous, clean, district) if previous else None
    confirmation = _farmer_confirmation(field, cycles, today)

    # Crop used downstream: farmer's confirmation first, otherwise the best estimate for the crop on the field
    # (satellite evidence + district statistics + PAU calendar). An estimate below CONFIRMED_PROBABILITY is still
    # used, so every crop gets a stage and crop-specific water advice; its basis and probability travel with it
    # and the advice states the assumption.
    crop: Optional[str] = None
    crop_basis: Optional[str] = None
    crop_probability: Optional[float] = None
    if confirmation["status"] == "valid" and confirmation.get("crop"):
        crop, crop_basis = confirmation["crop"], "farmer_confirmed"
    elif detected and detected.get("label"):
        crop, crop_basis, crop_probability = detected["label"], detected["basis"], detected.get("probability")

    sowing_date: Optional[str] = None
    sowing_basis: Optional[str] = None
    if confirmation["status"] == "valid" and confirmation.get("sowing_date"):
        sowing_date, sowing_basis = confirmation["sowing_date"], "farmer"
    elif current and current.get("greenup_start_date"):
        sowing_date, sowing_basis = current["greenup_start_date"], "satellite_estimate"

    stage = await detect_growth_stage(
        crop=crop if crop_params(crop) else None,
        crop_basis=crop_basis,
        sowing_date=sowing_date,
        sowing_basis=sowing_basis,
        cycle_result=cycles,
        latitude=field.latitude,
        longitude=field.longitude,
        today=today,
    )
    if crop and not crop_params(crop):
        stage["evidence"].append(f"No stage schedule is available for {crop}.")

    # No crop visible: is the field in a sowing period (a new crop may already be sown), and what does the district grow then?
    awaiting: Optional[Dict[str, Any]] = None
    if cycles.get("status") in ("harvested", "no_crop"):
        awaiting = awaiting_crop_context(today, district, clean[-1]["date"], cycles)
        if awaiting.get("in_sowing_period") and stage.get("method") == "satellite_crop_cycle":
            stage["stage"] = "Not visible yet (sowing time)"
            stage["evidence"].append(awaiting["sowing_period"]["text"])
            if awaiting.get("visibility_text"):
                stage["evidence"].append(awaiting["visibility_text"])

    return {
        "today": today,
        "geometry": geometry,
        "district": district,
        "district_lookup": lookup,
        "analysis_geometry": geom_info,
        "window": {"start_date": start_date, "end_date": today.isoformat()},
        "s2": s2_data,
        "s1": s1_data,
        "observations": observations,
        "clean": clean,
        "cycles": cycles,
        "detected": detected,
        "previous_crop": previous_crop,
        "confirmation": confirmation,
        "crop": crop,
        "crop_basis": crop_basis,
        "crop_probability": crop_probability,
        "crop_confident": crop_basis == "farmer_confirmed" or (
            crop_probability is not None and crop_probability >= CONFIRMED_PROBABILITY and not (detected or {}).get("low_canopy")),
        "sowing_date": sowing_date,
        "sowing_basis": sowing_basis,
        "stage": stage,
        "awaiting": awaiting,
    }
