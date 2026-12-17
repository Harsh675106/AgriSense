"""Write backend/data/DATA_DICTIONARY.md from the real CSV headers.

Each column gets its description (below), the type and missing share seen in the file, and one example value.
A column without a description is listed as "UNDOCUMENTED" and the script exits with code 1, so the dictionary
cannot silently fall behind the data.

Usage (from backend/): python -m data_processing.data_dictionary
"""
from __future__ import annotations

import csv
import sys
from typing import Dict, List, Tuple

from . import datasets_dir

FILES = [
    ("punjab_districts.csv", "Districts: names, codes, formation and the reference point used for weather."),
    ("punjab_district_crop_statistics.csv", "District x year x season x crop area, production and yield (DES APY / UPAg)."),
    ("punjab_crop_growth_calendar.csv", "PAU sowing windows, maturity and growth stages by crop and variety (state-wide)."),
    ("crop_water_requirements.csv", "FAO-56 crop water use and net irrigation need by district, crop, sowing date and stage."),
    ("soil_properties.csv", "Soil map points (SoilGrids 2.0, 250 m) with water retention from Saxton & Rawls (2006)."),
    ("weather_observations.csv", "Daily reanalysis weather (NASA POWER) at each district's reference point."),
    ("crop_satellite_thresholds.csv", "Sentinel-2 index ranges per crop-cycle phase on sample cropland plots."),
    ("crop_satellite_thresholds_summary.csv", "Pooled index ranges per crop, season and phase from the thresholds file."),
    ("crop_prediction_history.csv", "Retrospective AgriSense predictions for the sample plots, one row per clear image date."),
    ("crop_ground_truth.csv", "Field ground truth (crop, dates, stage) with its verification status."),
    ("punjab_crop_area_2014_2025.csv", "Older long-format extract of the APY statistics (used by the crop prior service)."),
]

# Shared columns ---------------------------------------------------------------------------------------------------
COMMON: Dict[str, str] = {
    "record_id": "Unique id of the row within the file.",
    "state": "State name (always Punjab).",
    "district": "District name, canonical AgriSense spelling (23 districts incl. Malerkotla).",
    "district_code": "AgriSense district code (PB-xx), see punjab_districts.csv.",
    "crop_name": "Crop name as used in the file's source (DES names for statistics, PAU names for the calendar).",
    "crop_scientific_name": "Botanical name of the crop.",
    "crop_variety": "Variety or variety group; empty when the source gives none.",
    "season": "Season: Kharif, Rabi, Zaid, Whole Year, or a calendar season such as Spring/Summer/Autumn.",
    "season_as_published": "Season wording exactly as in the source before normalisation.",
    "growth_stage": "Growth stage name.",
    "source_name": "Publisher and title of the source.",
    "source_url": "Web address of the source.",
    "reference_year": "Year of the source edition or of the data.",
    "data_type": "Kind of data: official_statistics, published_recommendation, reanalysis, digital_soil_map, satellite_derived, model_estimate, farmer_reported ...",
    "confidence_level": "High / Medium / Low: how directly the value comes from the source (see README).",
    "last_updated": "Date this row was built (YYYY-MM-DD).",
    "latitude": "Latitude, WGS84 degrees.",
    "longitude": "Longitude, WGS84 degrees.",
    "days_after_sowing_min": "Stage start, days after sowing.",
    "days_after_sowing_max": "Stage end, days after sowing.",
    "days_reference": "What the day counts are measured from (sowing, transplanting, green-up ...).",
    "soil_type": "Soil texture group (Light / Medium / Heavy) or the source's soil type.",
    "temperature_min_c": "Minimum air temperature, °C.",
    "temperature_max_c": "Maximum air temperature, °C.",
    "harvest_date": "Harvest date (YYYY-MM-DD).",
    "emergence_date": "Emergence date (YYYY-MM-DD).",
    "greenup_date": "Start of the satellite green-up (NDVI rise) of the crop cycle, YYYY-MM-DD; the sowing estimate.",
    "observation_date": "Date of the observation or image (YYYY-MM-DD).",
    "district_as_published": "District name exactly as in the source.",
    "crop_as_published": "Crop name exactly as in the source.",
}

PER_FILE: Dict[str, Dict[str, str]] = {
    "punjab_districts.csv": {
        "lgd_district_code": "Local Government Directory (LGD) district code.",
        "census_2011_district_code": "Census 2011 district code; empty for districts formed after 2011.",
        "headquarters": "District headquarters town.",
        "alternative_names": "Other spellings and former names, separated by ';'.",
        "year_formed": "Date or year the district was formed (from its notification where found).",
        "formed_from": "Parent district(s) it was carved from.",
        "polygon_in_boundary_file": "Whether punjab_districts.geojson (geoBoundaries 2021) has its own polygon; Malerkotla is inside Sangrur there.",
        "reference_point_lat": "Latitude of the point used for district weather, degrees.",
        "reference_point_lon": "Longitude of the point used for district weather, degrees.",
        "reference_point_basis": "How the reference point was chosen (polygon interior point or headquarters).",
        "source_urls": "Sources for codes and formation dates, separated by ';'.",
        "notes": "Free-text notes.",
    },
    "punjab_district_crop_statistics.csv": {
        "agricultural_year": "Agricultural year, July to June (e.g. 2023-24).",
        "financial_year": "Financial year; empty (APY reports agricultural years only).",
        "cultivated_area_hectares": "Area sown under the crop, hectares.",
        "harvested_area_hectares": "Area harvested, hectares; empty because APY does not publish it separately.",
        "production_tonnes": "Production, tonnes (cotton in lint tonnes; see production_unit_note).",
        "yield_kg_per_hectare": "Yield, kg per hectare as published.",
        "total_cultivated_area_hectares": "Sum of all APY crop areas of the district in that year and season, hectares (see denominator_definition).",
        "crop_area_percentage": "cultivated_area_hectares / total_cultivated_area_hectares x 100.",
        "irrigation_area_hectares": "Irrigated area of the crop, hectares; empty where not published.",
        "irrigated_area_percentage": "Irrigated share of the crop area, %; empty where not published.",
        "rainfed_area_hectares": "Rain-fed area of the crop, hectares; empty where not published.",
        "publication_year": "Edition / retrieval of the source table.",
        "geographic_boundary_version": "District boundaries the figure refers to (as published that year).",
        "production_unit_note": "Unit caveats, e.g. cotton production in bales converted to tonnes of lint.",
        "denominator_definition": "What total_cultivated_area_hectares includes.",
    },
    "punjab_crop_growth_calendar.csv": {
        "sowing_start_date": "First recommended sowing day, MM-DD.",
        "sowing_end_date": "Last recommended sowing day, MM-DD.",
        "sowing_method": "Direct sowing, transplanting, planting of sets ...",
        "emergence_min_days": "Earliest emergence, days after sowing.",
        "emergence_max_days": "Latest emergence, days after sowing.",
        "vegetative_start_days": "Vegetative phase start, days after sowing.",
        "vegetative_end_days": "Vegetative phase end, days after sowing.",
        "flowering_start_days": "Flowering start, days after sowing.",
        "flowering_end_days": "Flowering end, days after sowing.",
        "grain_filling_start_days": "Grain or boll filling start, days after sowing.",
        "grain_filling_end_days": "Grain or boll filling end, days after sowing.",
        "maturity_min_days": "Shortest duration to maturity, days.",
        "maturity_max_days": "Longest duration to maturity, days.",
        "expected_harvest_start": "Earliest expected harvest, MM-DD (sowing start + maturity min).",
        "expected_harvest_end": "Latest expected harvest, MM-DD (sowing end + maturity max).",
        "growth_stage_name": "Stage of this row.",
        "growth_stage_start_das": "Stage start, days after sowing.",
        "growth_stage_end_das": "Stage end, days after sowing.",
        "temperature_requirement_c": "Temperature requirement as published, °C.",
        "rainfall_requirement_mm": "Rainfall requirement as published, mm; mostly empty (PAU does not publish it).",
        "crop_group": "Cereal, pulse, oilseed, fibre, sugar, fodder, vegetable ...",
        "variety_category": "Variety class (e.g. timely sown, late sown, short duration).",
        "sowing_window_label": "Name of the sowing window in the source (e.g. timely, late).",
        "geographic_scope": "Area the recommendation applies to (state-wide or a named zone).",
        "stage_basis": "Where the stage days come from: PAU text, or FAO-56 stage proportions of the PAU duration.",
        "source_page": "Page of the PAU Package of Practices.",
        "evidence_quote": "Short quote from the source supporting the row.",
        "notes": "Free-text notes.",
    },
    "crop_water_requirements.csv": {
        "crop_coefficient_kc": "FAO-56 crop coefficient Kc for the stage (mean over the stage).",
        "reference_evapotranspiration_mm_day": "Mean reference ET0 over the stage, mm/day (FAO-56 Penman-Monteith on NASA POWER).",
        "crop_evapotranspiration_mm_day": "ETc = Kc x ET0, mm/day.",
        "water_requirement_mm": "ETc summed over the stage, mm.",
        "irrigation_interval_days": "Days to use up the readily available water (RAW / (ETc - effective rain per day)); empty when rain meets demand or the interval exceeds the stage.",
        "irrigation_depth_mm": "Net depth per irrigation = RAW at the stage's root depth, mm.",
        "rainfall_requirement_mm": "Not used; see net_irrigation_requirement_mm.",
        "soil_water_holding_capacity": "Total available water of the district's median soil, mm per m.",
        "root_depth_cm": "Root depth for the stage (FAO-56 eq. 8-1), cm.",
        "sowing_date_used": "Sowing date assumed for the row (PAU window start/middle/end), MM-DD.",
        "stage_start_date": "Stage start for that sowing date, MM-DD.",
        "stage_end_date": "Stage end for that sowing date, MM-DD.",
        "mean_rainfall_mm": "Mean rain over the stage in climate_years, mm.",
        "effective_rainfall_mm": "Rain counted as useful (FAO-56 rule: daily rain below 0.2 x ET0 is ineffective), mm.",
        "net_irrigation_requirement_mm": "water_requirement_mm - effective_rainfall_mm (not below 0), mm.",
        "depletion_fraction_p": "FAO-56 depletion fraction p, adjusted for ETc.",
        "kc_source": "Table the Kc came from (FAO-56 Table 12 ...).",
        "stage_length_source": "Where the stage lengths come from (PAU duration split by FAO-56 proportions).",
        "climate_years": "Years of weather averaged.",
        "method_note": "Notes on the calculation, including why an interval is empty.",
    },
    "soil_properties.csv": {
        "soil_mapping_unit": "Grid cell id on the 0.02° sampling grid.",
        "soil_texture": "USDA texture class from sand/silt/clay.",
        "sand_percentage": "Sand, % (0-30 cm).",
        "silt_percentage": "Silt, % (0-30 cm).",
        "clay_percentage": "Clay, % (0-30 cm).",
        "soil_ph": "pH in water (0-30 cm).",
        "electrical_conductivity": "Electrical conductivity, dS/m; empty (not in SoilGrids).",
        "organic_carbon_percentage": "Soil organic carbon, % (0-30 cm). Looks high for Punjab; see README.",
        "available_nitrogen": "Available N, kg/ha; empty (needs a soil test).",
        "available_phosphorus": "Available P, kg/ha; empty (needs a soil test).",
        "available_potassium": "Available K, kg/ha; empty (needs a soil test).",
        "bulk_density": "Bulk density, g/cm³ (0-30 cm).",
        "field_capacity": "Water content at field capacity, m³/m³ (Saxton & Rawls 2006).",
        "permanent_wilting_point": "Water content at wilting point, m³/m³ (Saxton & Rawls 2006).",
        "available_water_capacity": "Available water, mm per m of soil.",
        "infiltration_rate": "Saturated hydraulic conductivity, mm/h (Saxton & Rawls 2006).",
        "drainage_class": "Drainage class; empty (not in SoilGrids).",
        "soil_depth_cm": "Soil depth, cm; empty (not in SoilGrids; see depth_interval_cm).",
        "geographical_source": "How the point was sampled.",
        "depth_interval_cm": "Depth interval of the texture/chemistry values.",
        "total_nitrogen_g_per_kg": "Total nitrogen, g/kg (SoilGrids).",
        "cec_cmol_per_kg": "Cation exchange capacity, cmol(+)/kg (SoilGrids).",
        "land_cover_worldcover_2021": "ESA WorldCover 2021 class at the point.",
        "derivation": "How the derived values were computed.",
    },
    "weather_observations.csv": {
        "elevation_m": "Elevation of the grid point, m.",
        "temperature_mean_c": "Mean air temperature, °C.",
        "relative_humidity_percentage": "Mean relative humidity at 2 m, %.",
        "rainfall_mm": "Daily precipitation, mm.",
        "wind_speed_kmh": "Mean wind speed at 2 m, km/h.",
        "solar_radiation_mj_m2": "Daily solar radiation, MJ/m².",
        "evapotranspiration_mm": "Not published by NASA POWER; empty.",
        "reference_et_mm": "FAO-56 Penman-Monteith reference ET0 computed from the row, mm/day.",
        "cloud_cover_percentage": "Cloud amount, %.",
        "weather_condition": "Short text summary (dry / light rain / heavy rain).",
        "record_period": "Period the row covers (daily).",
        "point_basis": "How the district point was chosen.",
        "data_provider": "Provider of the weather data.",
        "et0_method": "ET0 equation used.",
    },
    "crop_satellite_thresholds.csv": {
        "ndvi_min": "Lowest NDVI in the phase.", "ndvi_max": "Highest NDVI in the phase.", "ndvi_mean": "Mean NDVI in the phase.",
        "evi_min": "Lowest EVI.", "evi_max": "Highest EVI.", "evi_mean": "Mean EVI.",
        "ndmi_min": "Lowest NDMI.", "ndmi_max": "Highest NDMI.", "ndmi_mean": "Mean NDMI.",
        "ndwi_min": "Lowest NDWI.", "ndwi_max": "Highest NDWI.", "ndwi_mean": "Mean NDWI.",
        "bsi_min": "Lowest bare soil index.", "bsi_max": "Highest BSI.", "bsi_mean": "Mean BSI.",
        "observation_count": "Clear images in the phase.",
        "satellite_source": "Satellite and collection.",
        "spatial_resolution_m": "Pixel size, m.",
        "observation_period": "First and last image date of the phase.",
        "plot_id": "Sample plot id (district + number).",
        "cycle_id": "Crop cycle id within the plot.",
        "cycle_status": "Cycle status at the end of the series (harvested, growing ...).",
        "peak_date": "Date of the smoothed NDVI peak.",
        "cycle_peak_ndvi": "Smoothed NDVI at the peak.",
        "label_basis": "Why the crop name was given: a crop with ≥ 90% district share in the season, else 'Unlabelled crop cycle'.",
        "plot_lat": "Plot centre latitude.", "plot_lon": "Plot centre longitude.",
        "retrieved": "Date the images were read from Earth Engine.",
    },
    "crop_satellite_thresholds_summary.csv": {
        "cycles": "Crop cycles pooled (phases with fewer than 5 cycles are left out).",
        "districts": "Districts the pooled cycles come from.",
        "ndvi_mean_p10": "10th percentile of the per-cycle phase mean NDVI (needs ≥ 10 cycles).",
        "ndvi_mean_median": "Median of the per-cycle phase mean NDVI.",
        "ndvi_mean_p90": "90th percentile of the per-cycle phase mean NDVI (needs ≥ 10 cycles).",
        "ndmi_mean_median": "Median of the per-cycle phase mean NDMI.",
        "evi_mean_median": "Median of the per-cycle phase mean EVI.",
        "bsi_mean_median": "Median of the per-cycle phase mean bare soil index.",
        "das_min_median": "Median phase start, days after green-up.",
        "das_max_median": "Median phase end, days after green-up.",
        "label_basis_note": "Whether the crop name is a district-dominant statistical label or the cycle is unlabelled.",
    },
    "crop_prediction_history.csv": {
        "prediction_id": "Unique id (plot + date).",
        "field_id": "Sample plot id (not an app field).",
        "satellite_name": "Satellite of the image.",
        "crop_season": "Season of the current crop cycle (empty when none is visible).",
        "predicted_crop": "Crop made probable (≥ 0.8) by satellite evidence with the district prior; empty otherwise.",
        "previous_crop": "Previous cycle's crop when made probable by satellite evidence.",
        "expected_crop": "District majority crop for the season (DES statistics).",
        "detected_growth_stage": "Crop-agnostic stage from the NDVI cycle.",
        "expected_growth_stage": "PAU calendar stage of the expected crop at the days since green-up.",
        "ndvi_value": "Field-mean NDVI.", "evi_value": "Field-mean EVI.", "ndmi_value": "Field-mean NDMI.",
        "ndwi_value": "Field-mean NDWI.", "bsi_value": "Field-mean bare soil index.",
        "canopy_cover_percentage": "Dense + sparse canopy, % of clear pixels.",
        "dense_canopy_percentage": "NDVI ≥ 0.5, % of clear pixels.",
        "sparse_canopy_percentage": "NDVI 0.2-0.5, % of clear pixels.",
        "bare_soil_percentage": "NDVI < 0.2 and not water, % of clear pixels.",
        "water_percentage": "NDWI > 0 and NDVI < 0.2, % of clear pixels.",
        "other_percentage": "Other clear pixels (e.g. dark areas), %.",
        "valid_pixel_count": "Clear 10 m pixels used.",
        "plot_total_pixels": "All 10 m pixels of the plot.",
        "cloud_cover_percentage": "Tile cloud cover reported for the scene(s), %.",
        "crop_confidence_score": "Probability of predicted_crop (0-1).",
        "growth_stage_confidence_score": "Not computed; empty.",
        "prediction_method": "Method summary.", "model_version": "AgriSense model version.",
        "validation_status": "Whether the prediction was checked in the field (it was not).",
        "source_image_id": "Sentinel-2 scene ids, separated by ';'.",
        "processing_date": "Date the row was computed.",
        "unit_type": "What the unit is (a sample plot, not a farm field).",
        "crop_identification_status": "Status of the crop shown: confirmed, probable, estimated, expected, harvested or unknown.",
        "expected_crop_share_pct": "District share of expected_crop in the season, %.",
        "cycle_status": "Crop cycle status the app reported at the observation date (emerging, growing, peak, declining, harvested, no_crop ...).",
        "days_since_greenup": "Days from greenup_date to the observation.",
        "prediction_mode": "Retrospective: only images up to the observation date were used.",
        "reported_crop": "The crop the app shows: always a labelled best estimate where one can be made.",
        "reported_crop_basis": "Basis of reported_crop: farmer_confirmed, satellite_and_statistics, district_statistics or crop_calendar.",
        "reported_crop_probability": "Probability attached to reported_crop (0-1), empty for calendar estimates.",
        "reported_crop_confidence": "High / Medium / Low.",
    },
    "crop_ground_truth.csv": {
        "field_id": "AgriSense field id.",
        "village": "Village; empty unless given.",
        "field_area_hectares": "Field area, hectares.",
        "sowing_date": "Sowing date given by the farmer or surveyor.",
        "vegetative_date": "Date the vegetative stage was seen.",
        "flowering_date": "Date flowering was seen.",
        "maturity_date": "Date maturity was seen.",
        "irrigation_method": "Flood / sprinkler / drip.",
        "observed_growth_stage": "Stage seen on observation_date.",
        "observation_method": "How the record was collected.",
        "farmer_confirmed": "true when the farmer entered or confirmed it.",
        "verification_status": "verified (field visit / survey) or unverified (farmer entry only).",
        "last_irrigation_date": "Last irrigation date given by the farmer.",
        "coordinate_precision": "How much the coordinates were rounded (privacy).",
    },
    "punjab_crop_area_2014_2025.csv": {
        "year": "Agricultural year.", "crop": "Crop name.", "area_hectares": "Area, hectares.",
        "production_tonnes": "Production, tonnes.", "yield_kg_per_ha": "Yield, kg/ha.", "source": "Source table.",
    },
}


def _profile(path) -> Tuple[List[str], Dict[str, Dict[str, object]], int]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        stats = {c: {"filled": 0, "numeric": True, "example": ""} for c in cols}
        n = 0
        for row in reader:
            n += 1
            for c in cols:
                v = (row.get(c) or "").strip()
                if not v:
                    continue
                s = stats[c]
                s["filled"] += 1
                if not s["example"]:
                    s["example"] = v if len(v) <= 40 else v[:37] + "..."
                if s["numeric"]:
                    try:
                        float(v)
                    except ValueError:
                        s["numeric"] = False
    return cols, stats, n


def build() -> Tuple[str, List[str]]:
    base = datasets_dir()
    lines = ["# AgriSense data dictionary", "",
             "Generated by `python -m data_processing.data_dictionary` (from `backend/`) from the CSV files in `backend/data/`.",
             "Type and missing share are measured on the file. Empty cells mean *not available*, never zero.", ""]
    undocumented: List[str] = []
    for name, about in FILES:
        path = base / name
        if not path.exists():
            lines += [f"## {name}", "", f"{about}", "", "*File not built yet.*", ""]
            continue
        cols, stats, n = _profile(path)
        lines += [f"## {name}", "", f"{about} {n:,} rows, {len(cols)} columns.", "",
                  "| Column | Description | Type | Missing | Example |", "|---|---|---|---|---|"]
        for c in cols:
            desc = PER_FILE.get(name, {}).get(c) or COMMON.get(c)
            if not desc:
                undocumented.append(f"{name}:{c}")
                desc = "UNDOCUMENTED"
            s = stats[c]
            typ = "empty" if not s["filled"] else ("number" if s["numeric"] else "text")
            missing = f"{(1 - s['filled'] / n) * 100:.0f}%" if n else "-"
            ex = str(s["example"]).replace("|", "\\|")
            lines.append(f"| `{c}` | {desc} | {typ} | {missing} | {ex} |")
        lines.append("")
    return "\n".join(lines), undocumented


def main() -> None:
    text, undocumented = build()
    target = datasets_dir() / "DATA_DICTIONARY.md"
    target.write_text(text, encoding="utf-8")
    print(f"{target}: written")
    if undocumented:
        print("Undocumented columns:", ", ".join(undocumented))
        sys.exit(1)


if __name__ == "__main__":
    main()
