"""Punjab reference data from backend/data: districts, crops, crop calendar, crop statistics, soil, weather history.

Every answer names its source and data type (official_statistics, published_recommendation, digital_soil_map,
reanalysis, calculated). Values missing in a source stay null.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional

from data_processing.district_mapping import DISTRICTS, canonical_district, district_points, is_district

from .datasets import DatasetUnavailable, json_file, num, rows

STATS = "punjab_district_crop_statistics.csv"
CALENDAR = "punjab_crop_growth_calendar.csv"
SOIL = "soil_properties.csv"
WEATHER = "weather_observations.csv"
WATER = "crop_water_requirements.csv"

# Official statistics crop -> crop names used in the PAU calendar (for sowing windows of the district's main crops)
STAT_TO_CALENDAR = {
    "Rice": ["Paddy", "Basmati rice"], "Wheat": ["Wheat"], "Cotton (lint)": ["Cotton", "Cotton (desi)"],
    "Maize": ["Maize"], "Sugarcane": ["Sugarcane"], "Bajra": ["Bajra"], "Barley": ["Barley"],
    "Rapeseed & Mustard": ["Raya (Indian mustard)", "Gobhi sarson", "African sarson", "Toria", "Taramira"],
    "Gram": ["Gram (chickpea)"], "Moong": ["Moong", "Moong (summer)"], "Urad": ["Mash (urd)", "Mash (summer)"],
    "Tur (Arhar)": ["Arhar (pigeonpea)"], "Lentil (Masoor)": ["Lentil"], "Groundnut": ["Groundnut"],
    "Sesamum": ["Sesame"], "Sunflower": ["Sunflower"], "Guar Seed": ["Guar"], "Peas & Beans (Pulses)": ["Field pea"],
}
# AgriSense crop labels (crop_type.py) -> calendar crop names
APP_TO_CALENDAR = {"Paddy": ["Paddy", "Basmati rice"], "Wheat": ["Wheat"], "Cotton": ["Cotton", "Cotton (desi)"],
                   "Maize": ["Maize"], "Sugarcane": ["Sugarcane"]}

STATS_SOURCE = {"name": "DES Area, Production & Yield (APY) statistics; UPAg (DA&FW)", "data_type": "official_statistics",
                "label": "District statistics", "url": "https://data.desagri.gov.in/website/crops-apy-report-web"}


class UnknownDistrict(ValueError):
    pass


def require_district(name: Optional[str]) -> str:
    if not name or not is_district(name):
        raise UnknownDistrict(f"'{name}' is not one of Punjab's 23 districts.")
    return canonical_district(name)


def _year_start(label: str) -> int:
    return int(label[:4])


def _median(values: Iterable[Optional[float]]) -> Optional[float]:
    vals = [v for v in values if v is not None]
    return round(statistics.median(vals), 3) if vals else None


def _quartiles(values: Iterable[Optional[float]]) -> Optional[Dict[str, float]]:
    vals = sorted(v for v in values if v is not None)
    if len(vals) < 4:
        return None
    q = statistics.quantiles(vals, n=4)
    return {"p25": round(q[0], 3), "median": round(q[1], 3), "p75": round(q[2], 3), "n": len(vals)}


# ----------------------------------------------------------------------------------------------- districts
def districts() -> List[Dict[str, Any]]:
    stats = rows(STATS)
    years: Dict[str, List[int]] = defaultdict(list)
    for r in stats:
        years[r["district"]].append(_year_start(r["agricultural_year"]))
    points = district_points()
    try:
        official = {r["district"]: r for r in rows("punjab_districts.csv")}
    except DatasetUnavailable:
        official = {}
    out = []
    for name, info in DISTRICTS.items():
        ys = years.get(name, [])
        o = official.get(name, {})
        out.append({
            "name": name, "code": info["code"], "formed": info["formed"], "parent_districts": info["parents"],
            "lgd_code": o.get("lgd_district_code") or None, "census_2011_code": o.get("census_2011_district_code") or None,
            "headquarters": o.get("headquarters") or None, "formed_on": o.get("year_formed") or None,
            "formed_from": o.get("formed_from") or None,
            "point": points.get(name),
            "statistics_years": {"first": f"{min(ys)}-{str(min(ys) + 1)[2:]}", "last": f"{max(ys)}-{str(max(ys) + 1)[2:]}"} if ys else None,
            "boundary_note": (f"Formed in {info['formed']} from {', '.join(info['parents'])}; statistics before its first own year are "
                              f"included in the parent district's figures." if info["formed"] and info["formed"] >= 2006 else None),
        })
    return out


# ----------------------------------------------------------------------------------------------- crops
def crops() -> List[Dict[str, Any]]:
    stats = rows(STATS)
    calendar_names = {r["crop_name"] for r in rows(CALENDAR)}
    latest = max(r["agricultural_year"] for r in stats)
    by_crop: Dict[str, Dict[str, Any]] = {}
    for r in stats:
        c = by_crop.setdefault(r["crop_name"], {"name": r["crop_name"], "scientific_name": r["crop_scientific_name"],
                                                "seasons": set(), "years": set(), "state_area_latest_ha": 0.0, "districts_latest": 0})
        c["seasons"].add(r["season"])
        c["years"].add(r["agricultural_year"])
        if r["agricultural_year"] == latest and num(r["cultivated_area_hectares"]) is not None:
            c["state_area_latest_ha"] += num(r["cultivated_area_hectares"])
            c["districts_latest"] += 1
    out = []
    for c in by_crop.values():
        cal = [n for n in STAT_TO_CALENDAR.get(c["name"], []) if n in calendar_names]
        out.append({**c, "seasons": sorted(c["seasons"]), "years": {"first": min(c["years"]), "last": max(c["years"])},
                    "latest_year": latest, "state_area_latest_ha": round(c["state_area_latest_ha"]),
                    "calendar_crops": cal, "source": STATS_SOURCE})
    out.sort(key=lambda c: -c["state_area_latest_ha"])
    covered = {n for c in out for n in c["calendar_crops"]}
    calendar_only = sorted(calendar_names - covered)
    return {"crops": out, "calendar_only_crops": calendar_only,
            "note": "Potato, vegetables, fruits, fodder and the basmati split are not in the district APY statistics; "
                    "their calendars come from PAU recommendations only."}


# ----------------------------------------------------------------------------------------------- calendar
def crop_calendar(crop: Optional[str] = None, season: Optional[str] = None) -> Dict[str, Any]:
    cal = rows(CALENDAR)
    if crop:
        names = set(APP_TO_CALENDAR.get(crop, [])) | set(STAT_TO_CALENDAR.get(crop, [])) | {crop}
        cal = [r for r in cal if r["crop_name"] in names or r["crop_group"] == crop]
    if season:
        cal = [r for r in cal if r["season"].lower() == season.lower()]
    windows: Dict[tuple, Dict[str, Any]] = {}
    for r in cal:
        key = (r["crop_name"], r["crop_variety"], r["season"], r["sowing_start_date"], r["sowing_end_date"], r["sowing_window_label"])
        w = windows.get(key)
        if w is None:
            w = windows[key] = {
                "crop": r["crop_name"], "crop_group": r["crop_group"], "variety": r["crop_variety"] or None,
                "variety_category": r["variety_category"] or None, "season": r["season"],
                "season_as_published": r["season_as_published"] or None,
                "sowing_window": {"start": r["sowing_start_date"] or None, "end": r["sowing_end_date"] or None,
                                  "label": r["sowing_window_label"] or None},
                "maturity_days": {"min": num(r["maturity_min_days"]), "max": num(r["maturity_max_days"])},
                "expected_harvest": {"start": r["expected_harvest_start"] or None, "end": r["expected_harvest_end"] or None},
                "days_reference": r["days_reference"] or None, "sowing_method": r["sowing_method"] or None,
                "temperature_requirement": r["temperature_requirement_c"] or None,
                "stages": [], "source": {"name": r["source_name"], "url": r["source_url"], "year": r["reference_year"],
                                          "page": r["source_page"] or None, "data_type": r["data_type"]},
                "confidence": r["confidence_level"], "notes": r["notes"] or None,
            }
        w["stages"].append({"name": r["growth_stage_name"], "start_das": num(r["growth_stage_start_das"]),
                            "end_das": num(r["growth_stage_end_das"]), "basis": r["stage_basis"]})
    out = sorted(windows.values(), key=lambda w: (w["crop"], w["sowing_window"]["start"] or "", w["variety"] or ""))
    return {"crop": crop, "season": season, "count": len(out), "windows": out,
            "label": "PAU recommendation", "data_type": "published_recommendation",
            "note": "PAU recommendations are state-wide; dates are month-day. Stage days marked 'FAO-56 proportions' are scaled "
                    "from FAO-56 Table 11, not published by PAU."}


def sowing_windows(calendar_crops: List[str]) -> List[Dict[str, Any]]:
    """Earliest-to-latest recommended sowing per calendar crop (all its varieties), with maturity and harvest ranges."""
    by_crop: Dict[tuple, Dict[str, Any]] = {}
    for r in rows(CALENDAR):
        if r["crop_name"] not in calendar_crops or not r["sowing_start_date"]:
            continue
        key = (r["crop_name"], r["season"])
        c = by_crop.setdefault(key, {"crop": r["crop_name"], "season": r["season"], "starts": [], "ends": [], "mat": [],
                                     "harvest_starts": [], "harvest_ends": [], "varieties": set(), "source": r["source_name"],
                                     "url": r["source_url"]})
        c["starts"].append(r["sowing_start_date"])
        c["ends"].append(r["sowing_end_date"] or r["sowing_start_date"])
        for k in ("maturity_min_days", "maturity_max_days"):
            if num(r[k]) is not None:
                c["mat"].append(num(r[k]))
        if r["expected_harvest_start"]:
            c["harvest_starts"].append(r["expected_harvest_start"])
            c["harvest_ends"].append(r["expected_harvest_end"] or r["expected_harvest_start"])
        if r["crop_variety"]:
            c["varieties"].add(r["crop_variety"])

    def season_order(mmdd: str, season: str) -> str:
        # Rabi windows run across the new year: Oct-Dec sort before Jan-Mar
        return ("0" if season == "Rabi" and mmdd >= "07-01" else "1") + mmdd if season == "Rabi" else mmdd

    out = []
    for (crop, season), c in by_crop.items():
        starts = sorted(c["starts"], key=lambda m: season_order(m, season))
        ends = sorted(c["ends"], key=lambda m: season_order(m, season))
        hs = sorted(c["harvest_starts"], key=lambda m: season_order(m, "Rabi" if season == "Rabi" else season))
        he = sorted(c["harvest_ends"], key=lambda m: season_order(m, "Rabi" if season == "Rabi" else season))
        out.append({"crop": crop, "season": season, "sowing_from": starts[0], "sowing_to": ends[-1],
                    "maturity_days": {"min": min(c["mat"]), "max": max(c["mat"])} if c["mat"] else None,
                    "harvest_from": hs[0] if hs else None, "harvest_to": he[-1] if he else None,
                    "varieties": len(c["varieties"]), "label": "PAU recommendation",
                    "source": {"name": c["source"], "url": c["url"]}})
    return sorted(out, key=lambda w: (w["season"], w["crop"]))


def rows_for_calendar_estimate(season: Optional[str]) -> List[Dict[str, Any]]:
    """Sowing windows used to estimate a crop without district statistics (Zaid / spring / summer crops)."""
    names = sorted({r["crop_name"] for r in rows(CALENDAR)
                    if season is None or r["season"] in (("Spring", "Summer", "Zaid") if season == "Zaid" else (season,))})
    wins = sowing_windows(names)
    if season == "Zaid":
        wins = [w for w in wins if w["season"] in ("Spring", "Summer", "Zaid")]
    return wins


# ----------------------------------------------------------------------------------------------- statistics
def crop_statistics(district: Optional[str] = None, crop: Optional[str] = None, season: Optional[str] = None,
                    from_year: Optional[int] = None) -> Dict[str, Any]:
    recs = rows(STATS)
    if district:
        d = require_district(district)
        recs = [r for r in recs if r["district"] == d]
    if crop:
        recs = [r for r in recs if r["crop_name"].lower() == crop.lower()]
    if season:
        recs = [r for r in recs if r["season"].lower() == season.lower()]
    if from_year:
        recs = [r for r in recs if _year_start(r["agricultural_year"]) >= from_year]
    out = [{
        "district": r["district"], "agricultural_year": r["agricultural_year"], "season": r["season"], "crop": r["crop_name"],
        "area_ha": num(r["cultivated_area_hectares"]), "production_tonnes": num(r["production_tonnes"]),
        "yield_kg_per_ha": num(r["yield_kg_per_hectare"]), "share_of_district_area_pct": num(r["crop_area_percentage"]),
        "boundary": r["geographic_boundary_version"], "production_note": r["production_unit_note"] or None,
        "source": r["publication_year"],
    } for r in recs]
    return {"count": len(out), "records": out, "source": STATS_SOURCE,
            "note": "Figures are as published for each year's district boundaries; a parent district's figures before a split "
                    "include the later new district. Missing values are not filled."}


def _season_shares(recs: List[Dict[str, str]], season: str, years: List[str]) -> Dict[str, Any]:
    area: Dict[str, List[float]] = defaultdict(list)
    totals = []
    for y in years:
        yr = [r for r in recs if r["agricultural_year"] == y and r["season"] == season and num(r["cultivated_area_hectares"]) is not None]
        total = sum(num(r["cultivated_area_hectares"]) for r in yr)
        if total <= 0:
            continue
        totals.append(total)
        for r in yr:
            area[r["crop_name"]].append(num(r["cultivated_area_hectares"]))
    if not totals:
        return {"season": season, "crops": [], "reported_area_ha": None}
    mean_total = statistics.fmean(totals)
    latest = years[-1]
    crops_out = []
    for crop, vals in area.items():
        mean_area = sum(vals) / len(totals)
        last = next((r for r in recs if r["agricultural_year"] == latest and r["season"] == season and r["crop_name"] == crop), None)
        crops_out.append({
            "crop": crop, "share_pct": round(mean_area / mean_total * 100, 1), "mean_area_ha": round(mean_area),
            "latest_year": latest if last else None,
            "latest_area_ha": num(last["cultivated_area_hectares"]) if last else None,
            "latest_production_tonnes": num(last["production_tonnes"]) if last else None,
            "latest_yield_kg_per_ha": num(last["yield_kg_per_hectare"]) if last else None,
        })
    crops_out.sort(key=lambda c: -c["share_pct"])
    return {"season": season, "years": years, "reported_area_ha": round(mean_total), "crops": crops_out}


def _season_series(recs: List[Dict[str, str]], season: str, top: List[str], since: int) -> List[Dict[str, Any]]:
    series = []
    years = sorted({r["agricultural_year"] for r in recs if _year_start(r["agricultural_year"]) >= since})
    for y in years:
        row: Dict[str, Any] = {"year": y}
        for crop in top:
            r = next((r for r in recs if r["agricultural_year"] == y and r["season"] == season and r["crop_name"] == crop), None)
            row[crop] = num(r["cultivated_area_hectares"]) if r else None
        series.append(row)
    return series


# ----------------------------------------------------------------------------------------------- soil
def soil_summary(district: str) -> Dict[str, Any]:
    d = require_district(district)
    pts = [r for r in rows(SOIL) if r["district"] == d]
    note = None
    if not pts and d == "Malerkotla":
        note = "Malerkotla has no polygon in the 2021 boundary set; its soil points are counted under Sangrur."
    groups: Dict[str, int] = defaultdict(int)
    textures: Dict[str, int] = defaultdict(int)
    for r in pts:
        groups[r["soil_type"]] += 1
        textures[r["soil_texture"]] += 1
    n = len(pts)
    return {
        "district": d, "points": n, "note": note,
        "texture_groups": [{"group": g, "points": c, "share_pct": round(c / n * 100, 1)} for g, c in sorted(groups.items(), key=lambda kv: -kv[1])] if n else [],
        "texture_classes": [{"class": t, "points": c, "share_pct": round(c / n * 100, 1)} for t, c in sorted(textures.items(), key=lambda kv: -kv[1])] if n else [],
        "properties": {
            "sand_pct": _quartiles(num(r["sand_percentage"]) for r in pts),
            "clay_pct": _quartiles(num(r["clay_percentage"]) for r in pts),
            "organic_carbon_pct": _quartiles(num(r["organic_carbon_percentage"]) for r in pts),
            "ph": _quartiles(num(r["soil_ph"]) for r in pts),
            "bulk_density_g_cm3": _quartiles(num(r["bulk_density"]) for r in pts),
            "available_water_mm_per_m": _quartiles(num(r["available_water_capacity"]) for r in pts),
            "ksat_mm_per_h": _quartiles(num(r["infiltration_rate"]) for r in pts),
        },
        "depths": "Texture, pH, organic carbon and bulk density: 0-30 cm; available water: 0-100 cm",
        "label": "Soil map estimate", "data_type": "digital_soil_map",
        "source": {"name": "SoilGrids 2.0 (ISRIC, 250 m) on a 0.02 degree grid; water retention by Saxton & Rawls (2006)",
                   "url": "https://gee-community-catalog.org/projects/isric/"},
        "limitations": "A 250 m global soil map, smoothed: not a soil test. Its organic carbon looks higher than typical Punjab "
                       "soil-test values. Use a soil test (PAU / Soil Health Card) for fertiliser decisions.",
    }


def soil_at(lat: float, lon: float, max_km: float = 3.0) -> Optional[Dict[str, Any]]:
    best, best_d = None, None
    for r in rows(SOIL):
        la, lo = num(r["latitude"]), num(r["longitude"])
        if la is None or lo is None or abs(la - lat) > 0.05 or abs(lo - lon) > 0.05:
            continue
        dk = math.hypot((la - lat) * 110.574, (lo - lon) * 111.320 * math.cos(math.radians(lat)))
        if best_d is None or dk < best_d:
            best, best_d = r, dk
    if best is None or best_d > max_km:
        return None
    return {"record_id": best["record_id"], "distance_km": round(best_d, 2), "district": best["district"],
            "texture_group": best["soil_type"], "texture": best["soil_texture"],
            "sand_pct": num(best["sand_percentage"]), "silt_pct": num(best["silt_percentage"]), "clay_pct": num(best["clay_percentage"]),
            "ph": num(best["soil_ph"]), "organic_carbon_pct": num(best["organic_carbon_percentage"]),
            "bulk_density_g_cm3": num(best["bulk_density"]), "field_capacity": num(best["field_capacity"]),
            "wilting_point": num(best["permanent_wilting_point"]), "available_water_mm_per_m": num(best["available_water_capacity"]),
            "ksat_mm_per_h": num(best["infiltration_rate"]), "land_cover_2021": best["land_cover_worldcover_2021"],
            "label": "Soil map estimate", "data_type": best["data_type"], "source": best["source_name"]}


# ----------------------------------------------------------------------------------------------- weather
WEATHER_LABEL = {"label": "Historical (reanalysis)", "data_type": "reanalysis",
                 "source": "NASA POWER daily point data (MERRA-2 meteorology, CERES solar radiation) at the district point; "
                           "ET0 by FAO-56 Penman-Monteith computed by AgriSense",
                 "url": "https://power.larc.nasa.gov/"}


def weather_history(district: str, start: Optional[str] = None, end: Optional[str] = None) -> Dict[str, Any]:
    d = require_district(district)
    recs = [r for r in rows(WEATHER) if r["district"] == d]
    if not recs:
        return {"district": d, "days": [], **WEATHER_LABEL}
    last = max(r["observation_date"] for r in recs)
    end = end or last
    start = start or (date.fromisoformat(end) - timedelta(days=29)).isoformat()
    sel = sorted((r for r in recs if start <= r["observation_date"] <= end), key=lambda r: r["observation_date"])
    days = [{"date": r["observation_date"], "tmin_c": num(r["temperature_min_c"]), "tmax_c": num(r["temperature_max_c"]),
             "tmean_c": num(r["temperature_mean_c"]), "rh_pct": num(r["relative_humidity_percentage"]),
             "rain_mm": num(r["rainfall_mm"]), "wind_kmh": num(r["wind_speed_kmh"]), "solar_mj_m2": num(r["solar_radiation_mj_m2"]),
             "et0_mm": num(r["reference_et_mm"])} for r in sel]
    return {"district": d, "start": start, "end": end, "latest_available": last, "days": days,
            "point": {"lat": num(recs[0]["latitude"]), "lon": num(recs[0]["longitude"]), "basis": recs[0]["point_basis"]},
            **WEATHER_LABEL}


def weather_climatology(district: str) -> Dict[str, Any]:
    """Monthly means over complete calendar years in the dataset."""
    d = require_district(district)
    recs = [r for r in rows(WEATHER) if r["district"] == d]
    by_ym: Dict[tuple, List[Dict[str, str]]] = defaultdict(list)
    for r in recs:
        by_ym[(int(r["observation_date"][:4]), int(r["observation_date"][5:7]))].append(r)
    complete_years = sorted({y for (y, _m) in by_ym if all(len(by_ym.get((y, m), [])) >= 28 for m in range(1, 13))})
    months = []
    for m in range(1, 13):
        groups = [by_ym[(y, m)] for y in complete_years]
        if not groups:
            continue

        def mean_of(key, agg):
            vals = [agg([num(r[key]) for r in g if num(r[key]) is not None]) for g in groups]
            vals = [v for v in vals if v is not None]
            return round(statistics.fmean(vals), 1) if vals else None

        months.append({"month": m,
                       "tmax_c": mean_of("temperature_max_c", lambda v: statistics.fmean(v) if v else None),
                       "tmin_c": mean_of("temperature_min_c", lambda v: statistics.fmean(v) if v else None),
                       "rain_mm": mean_of("rainfall_mm", lambda v: sum(v) if v else None),
                       "et0_mm": mean_of("reference_et_mm", lambda v: sum(v) if v else None)})
    return {"district": d, "years": complete_years, "months": months, **WEATHER_LABEL,
            "note": f"Monthly means of {len(complete_years)} complete years; a ~50 km reanalysis grid, not a station record."}


# ----------------------------------------------------------------------------------------------- overview
def district_overview(district: str) -> Dict[str, Any]:
    d = require_district(district)
    recs = [r for r in rows(STATS) if r["district"] == d]
    years = sorted({r["agricultural_year"] for r in recs}, key=_year_start)
    recent = years[-3:]
    seasons = {}
    for season in ("Kharif", "Rabi"):
        shares = _season_shares(recs, season, recent)
        top = [c["crop"] for c in shares["crops"][:4]]
        shares["series"] = _season_series(recs, season, top, since=_year_start(years[-1]) - 14) if years else []
        shares["series_crops"] = top
        seasons[season] = shares
    main_stat_crops = [c["crop"] for s in seasons.values() for c in s["crops"][:5] if c["share_pct"] >= 1.0]
    cal_crops = sorted({n for c in main_stat_crops for n in STAT_TO_CALENDAR.get(c, [])})
    info = DISTRICTS[d]
    try:
        weather = weather_climatology(d)
    except DatasetUnavailable as exc:
        weather = {"available": False, "reason": str(exc)}
    try:
        soil = soil_summary(d)
    except DatasetUnavailable as exc:
        soil = {"available": False, "reason": str(exc)}
    return {
        "district": d, "code": info["code"], "formed": info["formed"], "parent_districts": info["parents"],
        "statistics_years": {"first": years[0], "last": years[-1]} if years else None,
        "recent_years": recent,
        "seasons": seasons,
        "statistics_source": STATS_SOURCE,
        "sowing_windows": sowing_windows(cal_crops),
        "soil": soil,
        "weather_climatology": weather,
        "notes": [n for n in [
            (f"{d} was formed in {info['formed']} from {', '.join(info['parents'])}; earlier figures are inside the parent district."
             if info["formed"] and info["formed"] >= 2006 else None),
            "Shares are of the area reported in the APY statistics (field crops); potato, vegetables, fruits and fodder are not included.",
        ] if n],
    }


def data_quality() -> Dict[str, Any]:
    report = json_file("data_quality_report.json")
    try:
        evaluation = json_file("model_evaluation_report.json")
    except DatasetUnavailable:
        evaluation = None
    return {"data_quality": report, "model_evaluation": evaluation}
