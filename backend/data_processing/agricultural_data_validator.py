"""Schemas and row checks for the eight Punjab CSVs.

Every file is checked for: required columns, a unique primary key, column types, numeric ranges and units,
valid district and crop names, date formats and date order, coordinates inside Punjab, and provenance
(source name + URL or a stated reason). Errors make a row invalid; warnings are reported but keep the row.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from data_processing.district_mapping import is_district

# Punjab bounding box with a ~10 km margin
LAT_RANGE = (29.4, 32.6)
LON_RANGE = (73.8, 77.0)
STATE_WIDE = {"All Punjab districts"}

KNOWN_CROPS = {
    # statistics (DES / UPAg names)
    "Rice", "Wheat", "Maize", "Barley", "Bajra", "Jowar", "Small Millets", "Tur (Arhar)", "Moong", "Urad", "Gram",
    "Lentil (Masoor)", "Peas & Beans (Pulses)", "Other Pulses", "Other Rabi pulses", "Moth", "Rapeseed & Mustard",
    "Groundnut", "Sesamum", "Sunflower", "Other Oilseeds", "Cotton (lint)", "Sugarcane", "Guar Seed", "Soybean", "Linseed",
    # PAU calendar / water requirement names
    "Gram (chickpea)", "Lentil", "Field pea", "Toria", "Raya (Indian mustard)", "Gobhi sarson", "African sarson", "Taramira",
    "Potato", "Berseem (fodder)", "Oats (fodder)", "Paddy", "Basmati rice", "Maize (baby corn)", "Maize (fodder)",
    "Bajra (fodder)", "Sorghum (fodder)", "Cotton", "Cotton (desi)", "Moong (summer)", "Mash (urd)", "Mash (summer)",
    "Arhar (pigeonpea)", "Sesame", "Guar", "Guar (fodder)",
    # app crop labels (satellite thresholds / predictions)
    "Mustard", "Other Crop",
}
UNLABELLED = re.compile(r"^Unlabelled crop cycle \((Kharif|Rabi|Zaid)\)$")

Issue = Tuple[str, str]   # (level, message): level is "error" or "warning"


@dataclass
class Schema:
    file: str
    primary_key: str
    columns: Sequence[str]
    types: Dict[str, str] = field(default_factory=dict)        # float | int | date | mmdd | bool | year
    ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    not_null: Sequence[str] = ()
    natural_key: Sequence[str] = ()
    district_column: Optional[str] = "district"
    crop_column: Optional[str] = None
    year_column: Optional[str] = None
    allowed: Dict[str, set] = field(default_factory=dict)
    row_checks: List[Callable[[Dict[str, str]], List[Issue]]] = field(default_factory=list)
    provenance: Tuple[str, str] = ("source_name", "source_url")
    target_records: int = 10_000


def _f(row, key) -> Optional[float]:
    try:
        return float(row.get(key) or "")
    except ValueError:
        return None


def _order(row, keys: Sequence[str], label: str, tol: float = 0.0) -> List[Issue]:
    vals = [(k, _f(row, k)) for k in keys]
    vals = [(k, v) for k, v in vals if v is not None]
    for (k1, v1), (k2, v2) in zip(vals, vals[1:]):
        if v1 > v2 + tol:
            return [("error", f"{label}: {k1} ({v1:g}) > {k2} ({v2:g})")]
    return []


def _date_order(row, keys: Sequence[str]) -> List[Issue]:
    vals = [(k, row.get(k)) for k in keys if row.get(k)]
    for (k1, v1), (k2, v2) in zip(vals, vals[1:]):
        if v1 > v2:
            return [("error", f"date order: {k1} {v1} after {k2} {v2}")]
    return []


def _not_future(key: str):
    def check(row):
        v = row.get(key)
        return [("error", f"{key} {v} is in the future")] if v and v > date.today().isoformat() else []
    return check


def _weather_checks(row) -> List[Issue]:
    out = _order(row, ["temperature_min_c", "temperature_mean_c", "temperature_max_c"], "temperature", tol=0.5)
    if row.get("record_period") == "current_year" and row.get("observation_date", "")[:4] != str(date.today().year):
        out.append(("error", "record_period current_year on a date outside the current year"))
    return out


def _soil_checks(row) -> List[Issue]:
    out = []
    parts = [_f(row, k) for k in ("sand_percentage", "silt_percentage", "clay_percentage")]
    if None not in parts and abs(sum(parts) - 100) > 1.0:
        out.append(("error", f"sand + silt + clay = {sum(parts):.1f}, not 100"))
    fc, wp = _f(row, "field_capacity"), _f(row, "permanent_wilting_point")
    if fc is not None and wp is not None and fc <= wp:
        out.append(("error", "field capacity not above wilting point"))
    return out


def _stats_checks(row) -> List[Issue]:
    out = []
    area, prod, yld = _f(row, "cultivated_area_hectares"), _f(row, "production_tonnes"), _f(row, "yield_kg_per_hectare")
    if area and prod is not None and yld:
        implied = prod * 1000 / area
        if abs(implied - yld) / yld > 0.15 and abs(implied - yld) > 50:
            out.append(("warning", f"published yield {yld:g} kg/ha differs from production/area {implied:.0f} kg/ha (rounding in the source)"))
    pct, total = _f(row, "crop_area_percentage"), _f(row, "total_cultivated_area_hectares")
    if area is not None and total and pct is not None and abs(area / total * 100 - pct) > 0.01:
        out.append(("error", "crop_area_percentage inconsistent with area / total"))
    return out


def _threshold_checks(row) -> List[Issue]:
    out = _order(row, ["days_after_sowing_min", "days_after_sowing_max"], "days after sowing")
    for idx in ("ndvi", "evi", "ndmi", "ndwi", "bsi"):
        out += _order(row, [f"{idx}_min", f"{idx}_mean", f"{idx}_max"], idx.upper(), tol=1e-6)
    return out


def _prediction_checks(row) -> List[Issue]:
    out = []
    shares = [_f(row, k) for k in ("dense_canopy_percentage", "sparse_canopy_percentage", "bare_soil_percentage", "water_percentage", "other_percentage")]
    if all(s is not None for s in shares) and abs(sum(shares) - 100) > 0.6:
        out.append(("error", f"canopy class shares sum to {sum(shares):.1f}, not 100"))
    green, dense, sparse = _f(row, "canopy_cover_percentage"), _f(row, "dense_canopy_percentage"), _f(row, "sparse_canopy_percentage")
    if None not in (green, dense, sparse) and abs(green - dense - sparse) > 0.15:
        out.append(("error", "canopy_cover_percentage is not dense + sparse"))
    if row.get("observation_date") and row.get("processing_date") and row["observation_date"] > row["processing_date"]:
        out.append(("error", "image acquisition date after the processing date"))
    return out


def _calendar_checks(row) -> List[Issue]:
    out = _order(row, ["maturity_min_days", "maturity_max_days"], "maturity days")
    out += _order(row, ["growth_stage_start_das", "growth_stage_end_das"], "stage days")
    for a, b in (("vegetative_start_days", "vegetative_end_days"), ("flowering_start_days", "flowering_end_days"),
                 ("grain_filling_start_days", "grain_filling_end_days"), ("emergence_min_days", "emergence_max_days")):
        out += _order(row, [a, b], a.rsplit("_", 2)[0])
    return out


def _water_checks(row) -> List[Issue]:
    out = _order(row, ["days_after_sowing_min", "days_after_sowing_max"], "days after sowing")
    kc, et0, etc = _f(row, "crop_coefficient_kc"), _f(row, "reference_evapotranspiration_mm_day"), _f(row, "crop_evapotranspiration_mm_day")
    if None not in (kc, et0, etc) and abs(kc * et0 - etc) > 0.02:
        out.append(("error", "crop ET is not Kc x ET0"))
    if _f(row, "net_irrigation_requirement_mm") is not None and _f(row, "water_requirement_mm") is not None:
        if _f(row, "net_irrigation_requirement_mm") > _f(row, "water_requirement_mm") + 0.1:
            out.append(("error", "net irrigation requirement above crop water requirement"))
    return out


def _ground_truth_checks(row) -> List[Issue]:
    out = _date_order(row, ["sowing_date", "emergence_date", "vegetative_date", "flowering_date", "maturity_date", "harvest_date"])
    if row.get("farmer_confirmed") == "true" and not row.get("observation_method"):
        out.append(("error", "farmer confirmation without an observation method"))
    return out


SCHEMAS: Dict[str, Schema] = {}


def _add(schema: Schema) -> None:
    SCHEMAS[schema.file] = schema


_add(Schema(
    file="punjab_crop_growth_calendar.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "district_code", "crop_name", "crop_scientific_name", "crop_variety", "season",
             "sowing_start_date", "sowing_end_date", "sowing_method", "emergence_min_days", "emergence_max_days",
             "vegetative_start_days", "vegetative_end_days", "flowering_start_days", "flowering_end_days",
             "grain_filling_start_days", "grain_filling_end_days", "maturity_min_days", "maturity_max_days",
             "expected_harvest_start", "expected_harvest_end", "growth_stage_name", "growth_stage_start_das",
             "growth_stage_end_das", "temperature_requirement_c", "rainfall_requirement_mm", "source_name", "source_url",
             "reference_year", "data_type", "confidence_level", "last_updated"],
    types={k: "int" for k in ("emergence_min_days", "emergence_max_days", "vegetative_start_days", "vegetative_end_days",
                              "flowering_start_days", "flowering_end_days", "grain_filling_start_days", "grain_filling_end_days",
                              "growth_stage_start_das", "growth_stage_end_das")}
          | {"maturity_min_days": "float", "maturity_max_days": "float", "sowing_start_date": "mmdd", "sowing_end_date": "mmdd",
             "expected_harvest_start": "mmdd", "expected_harvest_end": "mmdd", "last_updated": "date"},
    ranges={"maturity_min_days": (20, 400), "maturity_max_days": (20, 400), "growth_stage_start_das": (0, 400), "growth_stage_end_das": (0, 400)},
    not_null=("record_id", "crop_name", "season", "growth_stage_name", "source_name", "source_url", "data_type", "confidence_level"),
    natural_key=("crop_name", "crop_variety", "season", "sowing_start_date", "sowing_end_date", "sowing_window_label", "geographic_scope", "growth_stage_name"),
    crop_column="crop_name", year_column="reference_year",
    allowed={"season": {"Kharif", "Rabi", "Zaid", "Annual", "Summer", "Spring", "Autumn"}, "confidence_level": {"High", "Medium", "Low"}},
    row_checks=[_calendar_checks], target_records=10_000,
))
_add(Schema(
    file="punjab_district_crop_statistics.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "district_code", "agricultural_year", "financial_year", "crop_name",
             "crop_scientific_name", "season", "cultivated_area_hectares", "harvested_area_hectares", "production_tonnes",
             "yield_kg_per_hectare", "total_cultivated_area_hectares", "crop_area_percentage", "irrigation_area_hectares",
             "irrigated_area_percentage", "rainfed_area_hectares", "source_name", "source_url", "publication_year", "data_type",
             "geographic_boundary_version", "last_updated"],
    types={"cultivated_area_hectares": "float", "production_tonnes": "float", "yield_kg_per_hectare": "float",
           "total_cultivated_area_hectares": "float", "crop_area_percentage": "float", "agricultural_year": "year", "last_updated": "date"},
    ranges={"cultivated_area_hectares": (0, 600_000), "production_tonnes": (0, 3_000_000), "yield_kg_per_hectare": (0, 120_000),
            "crop_area_percentage": (0, 100)},
    not_null=("record_id", "district", "agricultural_year", "crop_name", "season", "source_name", "source_url", "geographic_boundary_version"),
    natural_key=("district", "agricultural_year", "season", "crop_name"),
    crop_column="crop_name", year_column="agricultural_year",
    allowed={"season": {"Kharif", "Rabi", "Summer", "Whole Year", "Autumn", "Winter"}, "data_type": {"official_statistics"}},
    row_checks=[_stats_checks],
))
_add(Schema(
    file="crop_satellite_thresholds.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "crop_name", "crop_variety", "season", "growth_stage", "days_after_sowing_min",
             "days_after_sowing_max", "ndvi_min", "ndvi_max", "ndvi_mean", "evi_min", "evi_max", "evi_mean", "ndmi_min",
             "ndmi_max", "ndmi_mean", "ndwi_min", "ndwi_max", "ndwi_mean", "bsi_min", "bsi_max", "bsi_mean",
             "observation_count", "satellite_source", "spatial_resolution_m", "observation_period", "source_name",
             "source_url", "data_type", "confidence_level", "last_updated"],
    types={**{f"{i}_{s}": "float" for i in ("ndvi", "evi", "ndmi", "ndwi", "bsi") for s in ("min", "max", "mean")},
           "days_after_sowing_min": "int", "days_after_sowing_max": "int", "observation_count": "int", "spatial_resolution_m": "int",
           "last_updated": "date"},
    ranges={**{f"{i}_{s}": (-1.0, 1.0) for i in ("ndvi", "ndmi", "ndwi", "bsi") for s in ("min", "max", "mean")},
            **{f"evi_{s}": (-1.0, 2.5) for s in ("min", "max", "mean")}, "observation_count": (1, 10_000),
            "days_after_sowing_min": (-60, 400), "days_after_sowing_max": (-60, 400)},
    not_null=("record_id", "district", "crop_name", "season", "growth_stage", "ndvi_mean", "observation_count", "source_name"),
    natural_key=("plot_id", "cycle_id", "growth_stage"),
    crop_column="crop_name", year_column="observation_period",
    allowed={"confidence_level": {"High", "Medium", "Low"}},
    row_checks=[_threshold_checks],
))
_add(Schema(
    file="crop_water_requirements.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "crop_name", "crop_variety", "season", "growth_stage", "days_after_sowing_min",
             "days_after_sowing_max", "crop_coefficient_kc", "reference_evapotranspiration_mm_day",
             "crop_evapotranspiration_mm_day", "water_requirement_mm", "irrigation_interval_days", "irrigation_depth_mm",
             "rainfall_requirement_mm", "soil_type", "soil_water_holding_capacity", "root_depth_cm", "temperature_min_c",
             "temperature_max_c", "source_name", "source_url", "reference_year", "data_type", "confidence_level", "last_updated"],
    types={k: "float" for k in ("crop_coefficient_kc", "reference_evapotranspiration_mm_day", "crop_evapotranspiration_mm_day",
                                "water_requirement_mm", "irrigation_interval_days", "irrigation_depth_mm", "soil_water_holding_capacity",
                                "root_depth_cm", "temperature_min_c", "temperature_max_c")}
          | {"days_after_sowing_min": "int", "days_after_sowing_max": "int", "last_updated": "date"},
    ranges={"crop_coefficient_kc": (0.1, 1.4), "reference_evapotranspiration_mm_day": (0, 15), "crop_evapotranspiration_mm_day": (0, 15),
            "water_requirement_mm": (0, 2000), "irrigation_depth_mm": (0, 300), "irrigation_interval_days": (0, 365),
            "root_depth_cm": (10, 200), "temperature_min_c": (-5, 40), "temperature_max_c": (0, 50)},
    not_null=("record_id", "district", "crop_name", "growth_stage", "crop_coefficient_kc", "reference_evapotranspiration_mm_day", "source_name"),
    natural_key=("district", "crop_name", "crop_variety", "season", "sowing_date_used", "growth_stage", "soil_type"),
    crop_column="crop_name", year_column="climate_years",
    allowed={"data_type": {"calculated"}, "confidence_level": {"High", "Medium", "Low"}},
    row_checks=[_water_checks],
))
_add(Schema(
    file="soil_properties.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "district_code", "soil_mapping_unit", "soil_type", "soil_texture",
             "sand_percentage", "silt_percentage", "clay_percentage", "soil_ph", "electrical_conductivity",
             "organic_carbon_percentage", "available_nitrogen", "available_phosphorus", "available_potassium", "bulk_density",
             "field_capacity", "permanent_wilting_point", "available_water_capacity", "infiltration_rate", "drainage_class",
             "soil_depth_cm", "latitude", "longitude", "geographical_source", "source_name", "source_url", "reference_year",
             "data_type", "confidence_level", "last_updated"],
    types={k: "float" for k in ("sand_percentage", "silt_percentage", "clay_percentage", "soil_ph", "organic_carbon_percentage",
                                "bulk_density", "field_capacity", "permanent_wilting_point", "available_water_capacity",
                                "infiltration_rate", "latitude", "longitude")} | {"last_updated": "date"},
    ranges={"sand_percentage": (0, 100), "silt_percentage": (0, 100), "clay_percentage": (0, 100), "soil_ph": (3, 11),
            "organic_carbon_percentage": (0, 15), "bulk_density": (0.5, 2.2), "field_capacity": (0.02, 0.7),
            "permanent_wilting_point": (0.01, 0.5), "available_water_capacity": (0, 400), "infiltration_rate": (0, 500),
            "latitude": LAT_RANGE, "longitude": LON_RANGE},
    not_null=("record_id", "district", "latitude", "longitude", "sand_percentage", "clay_percentage", "source_name", "source_url"),
    natural_key=("latitude", "longitude"),
    year_column="reference_year",
    allowed={"data_type": {"digital_soil_map"}, "confidence_level": {"High", "Medium", "Low"}},
    row_checks=[_soil_checks],
))
_add(Schema(
    file="weather_observations.csv", primary_key="record_id",
    columns=["record_id", "state", "district", "observation_date", "latitude", "longitude", "temperature_min_c",
             "temperature_max_c", "temperature_mean_c", "relative_humidity_percentage", "rainfall_mm", "wind_speed_kmh",
             "solar_radiation_mj_m2", "evapotranspiration_mm", "reference_et_mm", "cloud_cover_percentage", "weather_condition",
             "data_provider", "source_url", "data_type", "last_updated"],
    types={k: "float" for k in ("latitude", "longitude", "temperature_min_c", "temperature_max_c", "temperature_mean_c",
                                "relative_humidity_percentage", "rainfall_mm", "wind_speed_kmh", "solar_radiation_mj_m2",
                                "reference_et_mm", "cloud_cover_percentage")} | {"observation_date": "date", "last_updated": "date"},
    ranges={"temperature_min_c": (-10, 40), "temperature_max_c": (-5, 52), "temperature_mean_c": (-8, 45),
            "relative_humidity_percentage": (0, 100), "rainfall_mm": (0, 500), "wind_speed_kmh": (0, 150),
            "solar_radiation_mj_m2": (0, 40), "reference_et_mm": (0, 15), "cloud_cover_percentage": (0, 100),
            "latitude": LAT_RANGE, "longitude": LON_RANGE},
    not_null=("record_id", "district", "observation_date", "data_provider", "data_type"),
    natural_key=("district", "observation_date", "data_provider"),
    year_column="observation_date",
    allowed={"data_type": {"reanalysis"}, "record_period": {"historical", "current_year"}},
    row_checks=[_weather_checks, _not_future("observation_date")],
    provenance=("data_provider", "source_url"),
))
_add(Schema(
    file="crop_ground_truth.csv", primary_key="record_id",
    columns=["record_id", "field_id", "state", "district", "village", "latitude", "longitude", "field_area_hectares", "crop_name",
             "crop_variety", "season", "sowing_date", "emergence_date", "vegetative_date", "flowering_date", "maturity_date",
             "harvest_date", "soil_type", "irrigation_method", "observation_date", "observed_growth_stage", "observation_method",
             "farmer_confirmed", "verification_status", "source_name", "source_url", "data_type", "last_updated"],
    types={"latitude": "float", "longitude": "float", "field_area_hectares": "float", "sowing_date": "date", "harvest_date": "date",
           "observation_date": "date", "farmer_confirmed": "bool", "last_updated": "date"},
    ranges={"latitude": LAT_RANGE, "longitude": LON_RANGE, "field_area_hectares": (0, 500)},
    not_null=("record_id", "field_id", "district", "observation_method", "verification_status", "source_name", "data_type"),
    natural_key=("field_id", "observation_date"),
    crop_column=None, year_column="observation_date",
    allowed={"data_type": {"farmer_reported", "field_survey"}},
    row_checks=[_ground_truth_checks, _not_future("observation_date")],
))
_add(Schema(
    file="crop_prediction_history.csv", primary_key="prediction_id",
    columns=["prediction_id", "field_id", "state", "district", "latitude", "longitude", "observation_date", "satellite_name",
             "crop_season", "predicted_crop", "previous_crop", "expected_crop", "detected_growth_stage", "expected_growth_stage",
             "ndvi_value", "evi_value", "ndmi_value", "ndwi_value", "bsi_value", "canopy_cover_percentage",
             "dense_canopy_percentage", "sparse_canopy_percentage", "bare_soil_percentage", "water_percentage",
             "valid_pixel_count", "cloud_cover_percentage", "crop_confidence_score", "growth_stage_confidence_score",
             "prediction_method", "model_version", "validation_status", "source_image_id", "last_updated"],
    types={k: "float" for k in ("latitude", "longitude", "ndvi_value", "evi_value", "ndmi_value", "ndwi_value", "bsi_value",
                                "canopy_cover_percentage", "dense_canopy_percentage", "sparse_canopy_percentage",
                                "bare_soil_percentage", "water_percentage", "cloud_cover_percentage", "crop_confidence_score")}
          | {"observation_date": "date", "valid_pixel_count": "int", "last_updated": "date"},
    ranges={"latitude": LAT_RANGE, "longitude": LON_RANGE, "ndvi_value": (-1, 1), "ndmi_value": (-1, 1), "ndwi_value": (-1, 1),
            "bsi_value": (-1, 1), "evi_value": (-1, 2.5), "canopy_cover_percentage": (0, 100), "dense_canopy_percentage": (0, 100),
            "sparse_canopy_percentage": (0, 100), "bare_soil_percentage": (0, 100), "water_percentage": (0, 100),
            "cloud_cover_percentage": (0, 100), "crop_confidence_score": (0, 1), "valid_pixel_count": (0, 100_000)},
    not_null=("prediction_id", "field_id", "district", "observation_date", "satellite_name", "prediction_method", "model_version", "source_image_id"),
    natural_key=("field_id", "observation_date"),
    crop_column="predicted_crop", year_column="observation_date",
    row_checks=[_prediction_checks, _not_future("observation_date")],
    provenance=("source_name", "source_url"),
))


def check_value(kind: str, value: str) -> bool:
    try:
        if kind == "float":
            float(value)
        elif kind == "int":
            if float(value) != int(float(value)):
                return False
        elif kind == "date":
            date.fromisoformat(value)
        elif kind == "mmdd":
            m, d = value.split("-")
            date(2024, int(m), int(d))
        elif kind == "bool":
            return value in ("true", "false")
        elif kind == "year":
            return bool(re.fullmatch(r"\d{4}-\d{2}", value)) and int(value[5:]) == (int(value[:4]) + 1) % 100
        return True
    except (ValueError, TypeError):
        return False


def validate_row(schema: Schema, row: Dict[str, str]) -> List[Issue]:
    issues: List[Issue] = []
    for col in schema.not_null:
        if not (row.get(col) or "").strip():
            issues.append(("error", f"{col} is empty"))
    for col, kind in schema.types.items():
        v = (row.get(col) or "").strip()
        if v and not check_value(kind, v):
            issues.append(("error", f"{col}={v!r} is not a valid {kind}"))
    for col, (lo, hi) in schema.ranges.items():
        v = _f(row, col)
        if v is not None and not lo <= v <= hi:
            issues.append(("error", f"{col}={v:g} outside {lo:g}..{hi:g}"))
    if schema.district_column:
        d = row.get(schema.district_column, "")
        if d and d not in STATE_WIDE and not is_district(d):
            issues.append(("error", f"unknown district {d!r}"))
    if schema.crop_column:
        c = row.get(schema.crop_column, "")
        if c and c not in KNOWN_CROPS and not UNLABELLED.match(c):
            issues.append(("error", f"unknown crop {c!r}"))
    for col, values in schema.allowed.items():
        v = row.get(col, "")
        if v and v not in values:
            issues.append(("error", f"{col}={v!r} not one of {sorted(values)}"))
    name_col, url_col = schema.provenance
    if not (row.get(name_col) or "").strip():
        issues.append(("error", f"no provenance ({name_col} empty)"))
    url = (row.get(url_col) or "").strip()
    if url and not all(u.strip().startswith(("http://", "https://")) for u in url.split(" ; ")):
        issues.append(("error", f"{url_col} is not a URL"))
    if not url and row.get("data_type") not in ("farmer_reported",):
        issues.append(("warning", f"{url_col} empty"))
    for check in schema.row_checks:
        issues.extend(check(row))
    return issues
