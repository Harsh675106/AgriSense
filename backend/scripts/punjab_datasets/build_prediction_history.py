"""Build backend/data/crop_prediction_history.csv: what the AgriSense pipeline reports for each sample plot on
each clear Sentinel-2 date of the last 240 days, using only the images up to that date (retrospective, "as of").

Pipeline: crop_cycle.detect_cycles -> crop_type.classify_cycle (Bayes: DES/UPAg district prior x satellite evidence)
-> field_insights.crop_identification (satellite / district / farmer kept apart). predicted_crop is filled only when
the satellite evidence makes a crop probable; the district expectation is in expected_crop; reported_crop is the
labelled best estimate the app shows (with its basis and confidence). Growth stage: the
crop-agnostic satellite stage, and the PAU calendar stage of the district-expected crop at the days since green-up.
None of these predictions is validated: there is no field ground truth for the plots.

Usage (from backend/): python scripts/punjab_datasets/build_prediction_history.py
"""
from __future__ import annotations

import pathlib
import statistics
import sys
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from app.services.agricultural_intelligence.field_insights import crop_identification  # noqa: E402
from app.services.analysis.field_state import CROP_WINDOW_DAYS  # noqa: E402
from app.services.crop.crop_calendar import agronomic_stage, crop_params  # noqa: E402
from app.services.crop.crop_cycle import detect_cycles  # noqa: E402
from app.services.crop.crop_type import classify_cycle  # noqa: E402
from app.services.crop.growth_stage_service import ndvi_cycle_stage  # noqa: E402
from app.services.crop.punjab_calendar import awaiting_crop_context  # noqa: E402
from app.services.gee.s2_cleaning import usable  # noqa: E402
from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, write_csv  # noqa: E402
from s2_plot_series import load_series  # noqa: E402

MODEL_VERSION = "agrisense-2026.12 (crop cycles + Bayes crop type + PAU calendar)"
COLUMNS = [
    "prediction_id", "field_id", "state", "district", "latitude", "longitude", "observation_date", "satellite_name",
    "crop_season", "predicted_crop", "previous_crop", "expected_crop", "detected_growth_stage", "expected_growth_stage",
    "ndvi_value", "evi_value", "ndmi_value", "ndwi_value", "bsi_value", "canopy_cover_percentage",
    "dense_canopy_percentage", "sparse_canopy_percentage", "bare_soil_percentage", "water_percentage",
    "valid_pixel_count", "cloud_cover_percentage", "crop_confidence_score", "growth_stage_confidence_score",
    "prediction_method", "model_version", "validation_status", "source_image_id", "last_updated",
    "other_percentage", "processing_date", "unit_type", "crop_identification_status", "expected_crop_share_pct",
    "cycle_status", "greenup_date", "days_since_greenup", "plot_total_pixels", "prediction_mode", "source_name", "source_url",
    "reported_crop", "reported_crop_basis", "reported_crop_probability", "reported_crop_confidence",
]


def main() -> None:
    today = date.fromisoformat(TODAY)
    since = (today - timedelta(days=CROP_WINDOW_DAYS)).isoformat()
    series = load_series()
    rows = []
    for pid in sorted(series):
        item = series[pid]
        plot = item["plot"]
        obs = usable(item["observations"])
        for i, o in enumerate(obs):
            if o["date"] < since:
                continue
            start = (date.fromisoformat(o["date"]) - timedelta(days=CROP_WINDOW_DAYS)).isoformat()
            window = [x for x in obs[: i + 1] if x["date"] >= start]
            if len(window) < 3:
                continue
            cycles = detect_cycles(window)
            current, previous = cycles.get("current"), cycles.get("previous")
            detected = classify_cycle(current, window, plot["district"]) if current else None
            prev = classify_cycle(previous, window, plot["district"]) if previous else None
            # The same inputs the app gives (field_state.py): the last crop, and the sowing-time context of a bare field
            awaiting = (awaiting_crop_context(date.fromisoformat(o["date"]), plot["district"], o["date"], cycles)
                        if cycles.get("status") in ("harvested", "no_crop") else None)
            ident = crop_identification({"cycles": cycles, "detected": detected, "confirmation": {"status": "none"},
                                         "awaiting": awaiting, "previous_crop": prev, "district": plot["district"]})
            sat = ident["satellite"]
            expected = ident["district"].get("expected_crop")
            greenup = (current or {}).get("greenup_start_date")
            das = (date.fromisoformat(o["date"]) - date.fromisoformat(greenup)).days if greenup else None
            exp_stage = None
            params = crop_params(expected)
            if params and das is not None and current and current.get("ongoing"):
                exp_stage = f"{agronomic_stage(params, das)[0]} (PAU calendar for {expected.lower()}, day {das} since green-up)"
            cls = item["classes"].get(o["date"])
            scenes = item["scenes"].get(o["date"], [])
            clouds = [s["tile_cloud_pct"] for s in scenes if s.get("tile_cloud_pct") is not None]
            season = ident.get("season")      # season of the current crop cycle; none when no crop is visible
            prev_label = prev.get("label") if prev and prev.get("basis") == "satellite_and_statistics" and (prev.get("probability") or 0) >= 0.8 else None
            rows.append({
                "prediction_id": f"PRED-{pid}-{o['date']}", "field_id": pid, "state": "Punjab", "district": plot["district"],
                "latitude": plot["lat"], "longitude": plot["lon"], "observation_date": o["date"], "satellite_name": "Sentinel-2",
                "crop_season": season, "predicted_crop": sat["label"] if sat["status"] == "probable" else None,
                "previous_crop": prev_label, "expected_crop": expected,
                "detected_growth_stage": ndvi_cycle_stage(cycles)["stage"], "expected_growth_stage": exp_stage,
                "ndvi_value": o.get("NDVI"), "evi_value": o.get("EVI"), "ndmi_value": o.get("NDMI"), "ndwi_value": o.get("NDWI"),
                "bsi_value": o.get("BSI"),
                "canopy_cover_percentage": round(cls["dense_canopy"] + cls["sparse_canopy"], 1) if cls else None,
                "dense_canopy_percentage": round(cls["dense_canopy"], 1) if cls else None,
                "sparse_canopy_percentage": round(cls["sparse_canopy"], 1) if cls else None,
                "bare_soil_percentage": round(cls["bare_soil"], 1) if cls else None,
                "water_percentage": round(cls["water"], 1) if cls else None,
                "other_percentage": round(cls["other"], 1) if cls else None,
                "valid_pixel_count": cls["valid_max"] if cls else None,
                "plot_total_pixels": int(cls["total"]) if cls else None,
                "cloud_cover_percentage": round(statistics.fmean(clouds), 1) if clouds else None,
                "crop_confidence_score": sat.get("probability") if sat["status"] == "probable" else None,
                "growth_stage_confidence_score": None,
                "prediction_method": "Satellite crop cycle (median-3 + Gaussian smoothing) and Bayes crop type with district priors; "
                                     "crop reported only with satellite evidence",
                "model_version": MODEL_VERSION,
                "validation_status": "not validated: no field-verified crop or stage for these plots",
                "source_image_id": " ; ".join(sorted({s["scene_id"] for s in scenes})),
                "last_updated": TODAY, "processing_date": TODAY,
                "unit_type": "sample plot (70 m x 70 m on ESA WorldCover 2021 cropland), not a farm field",
                "crop_identification_status": ident["overall"]["status"],
                # what the app shows the farmer: always a labelled best estimate (satellite, district statistics or calendar)
                "reported_crop": ident["overall"].get("label"), "reported_crop_basis": ident["overall"].get("basis"),
                "reported_crop_probability": ident["overall"].get("probability"),
                "reported_crop_confidence": ident["overall"].get("confidence"),
                "expected_crop_share_pct": ident["district"].get("share_pct"),
                "cycle_status": cycles.get("status"), "greenup_date": greenup, "days_since_greenup": das,
                "prediction_mode": "retrospective: images up to the observation date only",
                "source_name": "Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED) + Cloud Score+; DES/UPAg district statistics; PAU calendar",
                "source_url": "https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED",
            })
    target = datasets_dir() / "crop_prediction_history.csv"
    print(f"{target.name}: {write_csv(target, COLUMNS, rows)} rows from {len(series)} plots")


if __name__ == "__main__":
    main()
