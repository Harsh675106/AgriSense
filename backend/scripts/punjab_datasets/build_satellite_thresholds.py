"""Build backend/data/crop_satellite_thresholds.csv from real Sentinel-2 observations of sample plots.

Unit: sample plot x crop cycle x satellite growth phase. Cycles are found with the app's own detector
(crop_cycle.detect_cycles) on each plot's 2023-2026 series. Phases come from the smoothed NDVI curve:
  Green-up            green-up start to the NDVI 0.30 crossing (emergence)
  Canopy development  emergence until smoothed NDVI first comes within 0.05 of the cycle peak
  Peak canopy         while smoothed NDVI stays within 0.05 of the peak
  Senescence          after the peak period until the harvest crossing (NDVI back below 0.30)
Days are counted from the satellite green-up date (an estimate of sowing, about +/-10 days).
Cycles longer than MAX_CYCLE_DAYS (green-up to harvest, or to the last image if still green) are skipped: no single
Punjab crop lasts that long (sugarcane about a year), so they are several crops, or trees, that the 70 m plot never
showed bare between, and their stage days would be meaningless.

Crop labels: there is no field-verified crop map for Punjab. A cycle is labelled with a crop only when that crop
covers at least 90% of the district's area in that season in the official statistics (DES/UPAg, recent 3 years);
the label is then a statistical expectation, recorded in label_basis. Other cycles are
"Unlabelled crop cycle (<season>)". Thresholds by crop are therefore indicative, not validated.

Usage (from backend/): python scripts/punjab_datasets/build_satellite_thresholds.py
"""
from __future__ import annotations

import pathlib
import statistics
import sys
from collections import defaultdict
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from app.services.analysis.district_crop_prior_service import DistrictCropPriorService  # noqa: E402
from app.services.crop.crop_cycle import CROP_NDVI, NEAR_PEAK, detect_cycles  # noqa: E402
from app.services.gee.s2_cleaning import usable  # noqa: E402
from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, write_csv  # noqa: E402
from data_processing.district_mapping import CODES  # noqa: E402
from s2_plot_series import load_series  # noqa: E402

DOMINANT_SHARE = 0.90
MAX_CYCLE_DAYS = 400
INDICES = [("ndvi", "NDVI"), ("evi", "EVI"), ("ndmi", "NDMI"), ("ndwi", "NDWI"), ("bsi", "BSI")]
SOURCE_NAME = "Sentinel-2 L2A surface reflectance (Copernicus, COPERNICUS/S2_SR_HARMONIZED) with Cloud Score+, via Google Earth Engine; processed by AgriSense"
SOURCE_URL = "https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED"
COLUMNS = [
    "record_id", "state", "district", "crop_name", "crop_variety", "season", "growth_stage", "days_after_sowing_min",
    "days_after_sowing_max", "ndvi_min", "ndvi_max", "ndvi_mean", "evi_min", "evi_max", "evi_mean", "ndmi_min", "ndmi_max",
    "ndmi_mean", "ndwi_min", "ndwi_max", "ndwi_mean", "bsi_min", "bsi_max", "bsi_mean", "observation_count",
    "satellite_source", "spatial_resolution_m", "observation_period", "source_name", "source_url", "data_type",
    "confidence_level", "last_updated",
    "district_code", "plot_id", "cycle_id", "cycle_status", "greenup_date", "emergence_date", "peak_date", "harvest_date",
    "cycle_peak_ndvi", "label_basis", "days_reference", "plot_lat", "plot_lon", "retrieved",
]
PHASES = ["Green-up", "Canopy development", "Peak canopy", "Senescence"]


def _median_of(recs, key):
    vals = [r[key] for r in recs if r.get(key) is not None]
    return round(statistics.median(vals), 3) if vals else None


def _label(district: str, season: str | None) -> tuple[str, str, str]:
    if not season:
        return None, None, None
    dist = DistrictCropPriorService.distribution(district, season) if season in ("Kharif", "Rabi") else None
    if dist and dist["shares"]:
        crop, share = next(iter(dist["shares"].items()))
        if share >= DOMINANT_SHARE:
            return crop, (f"district_dominant: {crop.lower()} is {share * 100:.1f}% of {district}'s {season} crop area "
                          f"(DES/UPAg {dist['years'][0]} to {dist['years'][-1]}); a statistical label, not a field observation"), "Medium"
    return f"Unlabelled crop cycle ({season})", "no crop covers 90% of the district's area in this season", "Low"


def _phase_dates(cycle, dates, smoothed):
    """phase name -> (first date, last date) inclusive, from the smoothed curve."""
    g, e, h = cycle.get("greenup_start_date"), cycle.get("emergence_date"), cycle.get("harvest_date")
    peak = cycle["peak_ndvi"]
    s, t = cycle["start_index"], cycle["end_index"]
    near = [i for i in range(s, t + 1) if smoothed[i] >= peak - NEAR_PEAK]
    first_near, last_near = (near[0], near[-1]) if near else (None, None)
    out = {}
    if g and e:
        out["Green-up"] = (g, e, True)                      # end exclusive
    if e and first_near is not None:
        out["Canopy development"] = (e, dates[first_near], True)
    if first_near is not None:
        out["Peak canopy"] = (dates[first_near], dates[last_near], False)
        if last_near < t or h:
            out["Senescence"] = (dates[min(last_near + 1, len(dates) - 1)], h or dates[t], False)
    return out


def main() -> None:
    series = load_series()
    rows = []
    n = 0
    skipped_long = 0
    summary = defaultdict(list)
    for pid in sorted(series):
        item = series[pid]
        plot = item["plot"]
        obs = usable(item["observations"])
        if len(obs) < 3:
            continue
        cycles = detect_cycles(obs)
        dates = [o["date"] for o in obs]
        smoothed = [cycles["smoothed"][d] for d in dates]
        by_date = {o["date"]: o for o in obs}
        for k, cycle in enumerate(cycles.get("cycles", []), 1):
            if cycle.get("emerging") or not cycle.get("greenup_start_date"):
                continue
            crop, basis, conf = _label(plot["district"], cycle.get("season"))
            if crop is None:
                continue
            g = date.fromisoformat(cycle["greenup_start_date"])
            if (date.fromisoformat(cycle.get("harvest_date") or dates[cycle["end_index"]]) - g).days > MAX_CYCLE_DAYS:
                skipped_long += 1
                continue
            for phase, (a, b, end_exclusive) in _phase_dates(cycle, dates, smoothed).items():
                sel = [by_date[d] for d in dates if a <= d and (d < b if end_exclusive else d <= b)]
                if not sel:
                    continue
                n += 1
                rec = {
                    "record_id": f"SAT-{n:06d}", "state": "Punjab", "district": plot["district"], "crop_name": crop,
                    "crop_variety": None, "season": cycle["season"], "growth_stage": phase,
                    "days_after_sowing_min": (date.fromisoformat(sel[0]["date"]) - g).days,
                    "days_after_sowing_max": (date.fromisoformat(sel[-1]["date"]) - g).days,
                    "observation_count": len(sel), "satellite_source": "Sentinel-2A/B/C MSI L2A", "spatial_resolution_m": 10,
                    "observation_period": f"{sel[0]['date']} to {sel[-1]['date']}", "source_name": SOURCE_NAME, "source_url": SOURCE_URL,
                    "data_type": "satellite_derived", "confidence_level": conf if len(sel) >= 3 else "Low", "last_updated": TODAY,
                    "district_code": CODES[plot["district"]], "plot_id": pid, "cycle_id": f"{pid}-C{k:02d}",
                    "cycle_status": "ongoing" if cycle.get("ongoing") else "completed",
                    "greenup_date": cycle.get("greenup_start_date"), "emergence_date": cycle.get("emergence_date"),
                    "peak_date": cycle.get("peak_date"), "harvest_date": cycle.get("harvest_date"),
                    "cycle_peak_ndvi": cycle.get("peak_ndvi"), "label_basis": basis,
                    "days_reference": "days since satellite green-up (estimate of sowing, about +/-10 days)",
                    "plot_lat": plot["lat"], "plot_lon": plot["lon"], "retrieved": item["retrieved"],
                }
                for col, key in INDICES:
                    vals = [o[key] for o in sel if o.get(key) is not None]
                    rec[f"{col}_min"] = round(min(vals), 4) if vals else None
                    rec[f"{col}_max"] = round(max(vals), 4) if vals else None
                    rec[f"{col}_mean"] = round(statistics.fmean(vals), 4) if vals else None
                rows.append(rec)
                summary[(crop, cycle["season"], phase)].append(rec)
    base = datasets_dir()
    print(f"crop_satellite_thresholds.csv: {write_csv(base / 'crop_satellite_thresholds.csv', COLUMNS, rows)} rows from {len(series)} plots "
          f"({skipped_long} cycles longer than {MAX_CYCLE_DAYS} days skipped)")

    # Summary: distribution of the per-cycle phase means across plots (indicative thresholds)
    cols = ["crop_name", "season", "growth_stage", "cycles", "districts", "ndvi_mean_p10", "ndvi_mean_median", "ndvi_mean_p90",
            "ndmi_mean_median", "evi_mean_median", "bsi_mean_median", "das_min_median", "das_max_median", "label_basis_note"]
    out = []
    for (crop, season, phase), recs in sorted(summary.items(), key=lambda kv: (kv[0][0], kv[0][1], PHASES.index(kv[0][2]))):
        if len(recs) < 5:
            continue
        nd = sorted(r["ndvi_mean"] for r in recs)
        q = statistics.quantiles(nd, n=10) if len(nd) >= 10 else None
        out.append({"crop_name": crop, "season": season, "growth_stage": phase, "cycles": len(recs),
                    "districts": len({r["district"] for r in recs}),
                    "ndvi_mean_p10": round(q[0], 3) if q else None, "ndvi_mean_median": round(statistics.median(nd), 3),
                    "ndvi_mean_p90": round(q[-1], 3) if q else None,
                    "ndmi_mean_median": _median_of(recs, "ndmi_mean"),
                    "evi_mean_median": _median_of(recs, "evi_mean"),
                    "bsi_mean_median": _median_of(recs, "bsi_mean"),
                    "das_min_median": statistics.median(r["days_after_sowing_min"] for r in recs),
                    "das_max_median": statistics.median(r["days_after_sowing_max"] for r in recs),
                    "label_basis_note": "district-dominant statistical label" if not crop.startswith("Unlabelled") else "unlabelled"})
    print(f"crop_satellite_thresholds_summary.csv: {write_csv(base / 'crop_satellite_thresholds_summary.csv', cols, out)} rows")


if __name__ == "__main__":
    main()
